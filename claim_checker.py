"""Deterministic, lexical claim checking for short policy documents.

The checker is a transparent heuristic: token overlap is evidence of wording
similarity, not proof that two sentences mean the same thing.
"""

from __future__ import annotations

import re
from typing import Any

VERDICT_SUPPORTED = "SUPPORTED"
VERDICT_PARTIAL = "PARTIALLY_SUPPORTED"
VERDICT_UNSUPPORTED = "NOT_SUPPORTED"
VERDICT_CONTRADICTED = "CONTRADICTED"
VERDICT_OFF_TOPIC = "OFF_TOPIC"
OVERLAP_THRESHOLD = 0.70

# A deliberately small, fixed vocabulary for common policy paraphrases.
_SYNONYM_GROUPS = (
    {"return", "refund", "reimburse"},
    {"ship", "deliver"},
    {"purchase", "order", "buy"},
    {"cancel", "cancellation"},
    {"business", "working"},
)
_SYNONYMS = {word: group for group in _SYNONYM_GROUPS for word in group}
_STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "can", "could", "may", "might", "must", "should", "will", "would",
    "do", "does", "did", "has", "have", "had", "of", "to", "for", "from",
    "in", "on", "at", "by", "with", "within", "after", "before", "during",
    "it", "its", "they", "them", "their", "this", "that", "these", "those",
    "and", "or", "but", "as", "if", "than", "then", "we", "you", "your",
}
_NEGATIONS = {"not", "no", "never", "without", "cannot", "can't", "won't"}
_REQUIRED_RE = re.compile(r"\b(?:must|shall|need to|needs to|required to|are required|is required|have to|has to)\b", re.IGNORECASE)
_OPPOSITE_GROUPS = (
    {"free", "cost", "paid"},
    {"allowed", "prohibited", "forbidden", "banned"},
    {"eligible", "ineligible"},
    {"refundable", "nonrefundable"},
)
_TOKEN_RE = re.compile(r"\b[\w]+(?:'[\w]+)?\b", re.UNICODE)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_CLAUSE_RE = re.compile(r"\s*(?:;|,?\s+(?:and|but|whereas)\s+)\s*", re.IGNORECASE)


def _tokens(text: str) -> list[str]:
    """Return lowercase word tokens, normalizing simple English inflections."""
    result = []
    for raw in _TOKEN_RE.findall(text.lower()):
        token = raw.replace("’", "'")
        if token.endswith("ies") and len(token) > 4:
            token = token[:-3] + "y"
        elif token.endswith("ing") and len(token) > 5:
            token = token[:-3]
        elif token.endswith("ed") and len(token) > 4:
            token = token[:-2]
        elif token.endswith("s") and len(token) > 3 and not token.endswith("ss"):
            token = token[:-1]
        result.append(token)
    return result


def _content_tokens(text: str) -> set[str]:
    return {token for token in _tokens(text) if token not in _STOP_WORDS and token not in _NEGATIONS and not token.isdigit()}


def _canonical(token: str) -> str:
    return min(_SYNONYMS.get(token, {token}))


def _negation_signature(text: str) -> bool:
    tokens = set(_tokens(text))
    return bool(tokens & _NEGATIONS)


def _numbers(text: str) -> set[str]:
    """Capture numeric quantities, including common number words."""
    number_words = {
        "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
        "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
        "ten": "10", "eleven": "11", "twelve": "12", "thirty": "30",
    }
    found = set(re.findall(r"\b\d+(?:\.\d+)?\b", text.lower()))
    found.update(number_words[token] for token in _tokens(text) if token in number_words)
    return found


def extract_claims(answer: str) -> list[str]:
    """Extract sentence- or bullet-level claims from an answer.

    Empty lines and punctuation-only fragments are ignored. Compound clauses
    are retained as one original claim and analyzed separately at verification.
    """
    claims: list[str] = []
    for line in answer.splitlines() or [answer]:
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", line).strip()
        for segment in _SENTENCE_RE.split(line):
            claim = segment.strip(" \t\r\n-•")
            if _content_tokens(claim) or _numbers(claim):
                claims.append(claim)
    return claims


def _clauses(claim: str) -> list[str]:
    clauses = [part.strip(" ,;.") for part in _CLAUSE_RE.split(claim) if part.strip(" ,;.")]
    return clauses or [claim]


def _compare(claim: str, evidence: str) -> tuple[float, str | None]:
    """Return content-token recall and a possible explicit contradiction."""
    claim_tokens = {_canonical(token) for token in _content_tokens(claim)}
    evidence_tokens = {_canonical(token) for token in _content_tokens(evidence)}
    overlap = len(claim_tokens & evidence_tokens) / len(claim_tokens) if claim_tokens else 0.0
    if overlap >= OVERLAP_THRESHOLD:
        if _numbers(claim) and _numbers(claim) != _numbers(evidence):
            return overlap, "The claim contradicts the numeric detail in the reference."
        if _negation_signature(claim) != _negation_signature(evidence):
            return overlap, "The claim contradicts the reference's negation or polarity."
    raw_claim = set(_tokens(claim))
    raw_evidence = set(_tokens(evidence))
    if overlap >= 0.25 and any(
        len(group & raw_claim) and len(group & raw_evidence)
        and group & raw_claim != group & raw_evidence
        for group in _OPPOSITE_GROUPS
    ):
        return overlap, "The claim uses a term that directly conflicts with the reference."
    return overlap, None


def _required_facts(reference: str) -> list[str]:
    """Select reference sentences that use explicit mandatory wording."""
    return [sentence.strip() for sentence in _SENTENCE_RE.split(reference)
            if sentence.strip() and _REQUIRED_RE.search(sentence)]


def _find_omissions(reference_sentences: list[str], answer_claims: list[str]) -> list[dict[str, str]]:
    """Report explicitly mandatory reference sentences not stated in the answer."""
    omissions = []
    for fact in _required_facts(" ".join(reference_sentences)):
        best_score = 0.0
        covered = False
        for claim in answer_claims:
            for clause in _clauses(claim):
                score, mismatch = _compare(fact, clause)
                best_score = max(best_score, score)
                if score >= OVERLAP_THRESHOLD and mismatch is None and _REQUIRED_RE.search(clause):
                    covered = True
        if not covered:
            if best_score >= OVERLAP_THRESHOLD:
                explanation = "The answer mentions similar details but does not clearly preserve the requirement."
            else:
                explanation = "This reference statement is explicitly mandatory but was not found in the answer."
            omissions.append({"fact": fact, "evidence": fact, "explanation": explanation})
    return omissions


def verify_claims(reference: str, answer: str) -> dict[str, list[dict[str, Any]]]:
    """Return claim verdicts and explicitly worded mandatory facts omitted by the answer."""
    reference_sentences = [
        part.strip() for part in _SENTENCE_RE.split(reference) if part.strip()
    ]
    results: list[dict[str, Any]] = []

    answer_claims = extract_claims(answer)
    for claim in answer_claims:
        clause_results: list[tuple[str, str | None, float, str | None]] = []
        for clause in _clauses(claim):
            comparisons = [(candidate, *_compare(clause, candidate)) for candidate in reference_sentences]
            support_matches = [item for item in comparisons if item[1] >= OVERLAP_THRESHOLD and item[2] is None]
            contradiction_matches = [item for item in comparisons if item[2] is not None]
            if support_matches:
                best = max(support_matches, key=lambda item: item[1])
                clause_results.append((VERDICT_SUPPORTED, best[0], best[1], None))
            elif contradiction_matches:
                best = max(contradiction_matches, key=lambda item: item[1])
                clause_results.append((VERDICT_CONTRADICTED, best[0], best[1], best[2]))
            elif not comparisons:
                clause_results.append((False, None, 0.0, None))
            else:
                best = max(comparisons, key=lambda item: item[1])
                status = VERDICT_UNSUPPORTED if best[1] > 0 else VERDICT_OFF_TOPIC
                clause_results.append((status, best[0] if best[1] > 0 else None, best[1], None))

        supported_clauses = [item for item in clause_results if item[0] == VERDICT_SUPPORTED]
        contradicted_clauses = [item for item in clause_results if item[0] == VERDICT_CONTRADICTED]
        topical_clauses = [item for item in clause_results if item[0] != VERDICT_OFF_TOPIC]
        if len(supported_clauses) == len(clause_results):
            verdict = VERDICT_SUPPORTED
        elif contradicted_clauses and supported_clauses:
            verdict = VERDICT_PARTIAL
        elif contradicted_clauses:
            verdict = VERDICT_CONTRADICTED
        elif supported_clauses:
            verdict = VERDICT_PARTIAL
        elif not topical_clauses:
            verdict = VERDICT_OFF_TOPIC
        else:
            verdict = VERDICT_UNSUPPORTED

        evidence_source = (supported_clauses + contradicted_clauses
                           if supported_clauses and contradicted_clauses
                           else supported_clauses or contradicted_clauses or clause_results)
        evidence_sentences = list(dict.fromkeys(item[1] for item in evidence_source if item[1]))
        evidence = " ".join(evidence_sentences) if evidence_sentences else None
        if verdict == VERDICT_SUPPORTED:
            explanation = f"All {len(clause_results)} claim clause(s) meet the {OVERLAP_THRESHOLD:.0%} content-word overlap threshold, with matching numbers and negation."
        elif verdict == VERDICT_PARTIAL:
            if contradicted_clauses:
                explanation = f"{len(supported_clauses)} claim clause(s) are supported; {len(contradicted_clauses)} clause(s) directly contradict the reference."
            else:
                explanation = f"{len(supported_clauses)} of {len(clause_results)} claim clauses meet the {OVERLAP_THRESHOLD:.0%} overlap threshold; the remaining detail is not fully supported."
        elif verdict == VERDICT_CONTRADICTED:
            explanation = contradicted_clauses[0][3] or "At least one claim clause conflicts with the reference."
        elif verdict == VERDICT_OFF_TOPIC:
            explanation = "The claim has no meaningful content-word overlap with the reference, so it appears off topic."
        else:
            if not reference_sentences:
                explanation = "The reference is empty and provides no evidence for this claim."
            else:
                explanation = f"No reference sentence meets the {OVERLAP_THRESHOLD:.0%} content-word overlap threshold; this means unsupported by this reference, not necessarily false."
        results.append({"claim": claim, "verdict": verdict, "evidence": evidence, "explanation": explanation})

    return {"claims": results, "omissions": _find_omissions(reference_sentences, answer_claims)}
