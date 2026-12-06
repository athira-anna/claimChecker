"""Command-line interface for the claim checker."""

from __future__ import annotations

import argparse
from html import escape
from pathlib import Path
import re

from claim_checker import verify_claims


def render_html(report: dict, reference_name: str, answer_name: str, reference_text: str = "") -> str:
    """Render a checker result as a self-contained, escaped HTML report."""
    claims = report["claims"]
    reference_sentences = [
        sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+|\n+", reference_text) if sentence.strip()
    ]
    reference_ids: dict[str, str] = {}
    reference_rows = []
    for index, sentence in enumerate(reference_sentences, 1):
        anchor = f"reference-sentence-{index}"
        reference_ids.setdefault(sentence, anchor)
        reference_rows.append(f'<li id="{anchor}">{escape(sentence)}</li>')

    def evidence_html(value: str | None) -> str:
        if not value:
            return "No matching evidence found."
        parts = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", value) if part.strip()]
        rendered = []
        for part in parts:
            target = reference_ids.get(part)
            content = escape(part)
            rendered.append(f'<a href="#{target}">{content}</a>' if target else content)
        return "<br>".join(rendered)

    rows = []
    for item in claims:
        verdict = escape(item["verdict"])
        evidence = evidence_html(item["evidence"])
        rows.append(
            "<article class=\"claim\">"
            f"<div class=\"claim-heading\"><h2>{escape(item['claim'])}</h2>"
            f"<span class=\"verdict {verdict.lower()}\">{verdict.replace('_', ' ')}</span></div>"
            f"<p>{escape(item['explanation'])}</p>"
            f"<blockquote><strong>Reference evidence</strong><br>{evidence}</blockquote>"
            "</article>"
        )
    if not rows:
        rows.append("<p class=\"empty\">No claims were found in the answer.</p>")

    omissions = report.get("omissions", [])
    omission_rows = "".join(
        "<article class=\"claim omission\">"
        f"<h2>{escape(item['fact'])}</h2>"
        f"<p>{escape(item['explanation'])}</p>"
        f"<blockquote><strong>Required reference fact</strong><br>{evidence_html(item['evidence'])}</blockquote>"
        "</article>"
        for item in omissions
    ) or "<p class=\"empty\">No explicitly mandatory facts appear to be missing.</p>"
    counts = {verdict: sum(item["verdict"] == verdict for item in claims) for verdict in (
        "SUPPORTED", "PARTIALLY_SUPPORTED", "CONTRADICTED", "NOT_SUPPORTED", "OFF_TOPIC"
    )}
    summary = " · ".join(f"{count} {label.replace('_', ' ').lower()}" for label, count in counts.items())
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Claim verification report</title>
  <style>
    :root {{ color-scheme: light; font: 16px/1.5 system-ui, sans-serif; color: #18212f; background: #f3f5f8; }}
    body {{ max-width: 900px; margin: 0 auto; padding: 32px 20px; }}
    header, .claim {{ background: white; border: 1px solid #dce2ea; border-radius: 12px; padding: 20px 24px; margin-bottom: 16px; }}
    h1 {{ margin: 0 0 8px; font-size: 1.7rem; }} h2 {{ margin: 0; font-size: 1.1rem; overflow-wrap: anywhere; }}
    .meta, .summary {{ color: #526174; margin: 4px 0; }} .claim-heading {{ display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; }}
    .verdict {{ flex: none; font-weight: 700; font-size: .82rem; padding: 4px 9px; border-radius: 999px; }}
    .supported {{ color: #17603a; background: #e5f5eb; }} .partially_supported {{ color: #805400; background: #fff2cf; }} .not_supported, .contradicted {{ color: #9a2d2d; background: #fde8e8; }} .off_topic {{ color: #475569; background: #e9eef5; }}
    blockquote {{ margin: 16px 0 0; padding: 12px 16px; background: #f5f7fa; border-left: 3px solid #8a9bb0; white-space: pre-wrap; overflow-wrap: anywhere; }}
    a {{ color: #1257a6; }} #reference-document li {{ padding: 6px 8px; scroll-margin-top: 20px; }}
    #reference-document li:target {{ background: #fff2cf; border-radius: 5px; }}
    .empty {{ color: #526174; }} .note {{ border-left: 4px solid #d9a441; padding: 12px 16px; background: #fff8e8; border-radius: 6px; }}
  </style>
</head>
<body>
  <header>
    <h1>Claim verification report</h1>
    <p class="meta">Reference: {escape(reference_name)}<br>Answer: {escape(answer_name)}</p>
    <p class="summary">{len(claims)} claims · {escape(summary)}</p>
  </header>
  {''.join(rows)}
  <section>
    <h2>Required facts left out</h2>
    {omission_rows}
  </section>
  <section class="note">
    <strong>Where this checker can get it wrong</strong>
    <p>It relies on sentence splitting, hand-picked synonyms, and word overlap. It can miss paraphrases or mistake shared words for shared meaning; review the evidence before relying on a verdict. Only statements with explicit mandatory wording are checked for omissions.</p>
  </section>
  <section id="reference-document" class="claim">
    <h2>Reference document: {escape(reference_name)}</h2>
    <ol>{''.join(reference_rows) if reference_rows else '<li class="empty">No reference text provided.</li>'}</ol>
  </section>
</body>
</html>
"""


def main() -> int:
    """Read text files and write an HTML claim report."""
    parser = argparse.ArgumentParser(description="Create an HTML claim report from a reference and answer text file.")
    parser.add_argument("reference", type=Path, help="path to the reference document")
    parser.add_argument("answer", type=Path, help="path to the generated answer")
    parser.add_argument("-o", "--output", type=Path, default=Path("report.html"), help="HTML output path (default: report.html)")
    args = parser.parse_args()

    try:
        reference = args.reference.read_text(encoding="utf-8")
        answer = args.answer.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        parser.exit(2, f"error: cannot read input file: {exc}\n")

    report = render_html(verify_claims(reference, answer), args.reference.name, args.answer.name, reference)
    try:
        args.output.write_text(report, encoding="utf-8")
    except OSError as exc:
        parser.exit(2, f"error: cannot write report: {exc}\n")
    print(f"HTML report written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
