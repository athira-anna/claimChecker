"""Unit tests for deterministic claim extraction and verification."""

import unittest
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from claim_checker import (
    OVERLAP_THRESHOLD,
    VERDICT_PARTIAL,
    VERDICT_CONTRADICTED,
    VERDICT_OFF_TOPIC,
    VERDICT_SUPPORTED,
    VERDICT_UNSUPPORTED,
    extract_claims,
    verify_claims,
)
from cli import render_html
from examples_report import build_report


class ClaimExtractionTests(unittest.TestCase):
    def test_extracts_sentences_and_bullets(self) -> None:
        self.assertEqual(
            extract_claims("- Returns take 30 days.\n* Refunds take 5 days."),
            ["Returns take 30 days.", "Refunds take 5 days."],
        )

    def test_keeps_compound_statement_as_original_claim(self) -> None:
        claim = "Returns take 30 days, and refunds take 5 days."
        self.assertEqual(extract_claims(claim), [claim])

    def test_ignores_empty_answer(self) -> None:
        self.assertEqual(extract_claims(" \n "), [])


class VerificationTests(unittest.TestCase):
    def test_supported_with_synonym_and_evidence(self) -> None:
        result = verify_claims(
            "Products can be returned within 30 days of purchase.",
            "Customers may return products within 30 days of purchase.",
        )["claims"][0]
        self.assertEqual(result["verdict"], VERDICT_SUPPORTED)
        self.assertEqual(result["evidence"], "Products can be returned within 30 days of purchase.")
        self.assertTrue(result["explanation"])

    def test_partial_compound_claim(self) -> None:
        result = verify_claims(
            "Returns take 30 days. Shipping costs $5.",
            "Returns take 30 days and shipping is always free.",
        )["claims"][0]
        self.assertEqual(result["verdict"], VERDICT_PARTIAL)
        self.assertEqual(result["evidence"], "Returns take 30 days. Shipping costs $5.")

    def test_unsupported_claim_has_no_evidence_when_no_overlap(self) -> None:
        result = verify_claims("Returns take 30 days.", "Our store sells blue bicycles.")["claims"][0]
        self.assertEqual(result["verdict"], VERDICT_OFF_TOPIC)
        self.assertIsNone(result["evidence"])
        self.assertIn("off topic", result["explanation"])

    def test_numeric_mismatch_blocks_support(self) -> None:
        result = verify_claims("Refunds take 5 business days.", "Refunds take 10 business days.")["claims"][0]
        self.assertEqual(result["verdict"], VERDICT_CONTRADICTED)
        self.assertIn("numeric detail", result["explanation"])
        self.assertEqual(result["evidence"], "Refunds take 5 business days.")

    def test_negation_mismatch_blocks_support(self) -> None:
        result = verify_claims("Items cannot be returned.", "Items can be returned.")["claims"][0]
        self.assertEqual(result["verdict"], VERDICT_CONTRADICTED)
        self.assertIn("negation", result["explanation"])

    def test_direct_opposite_wording_is_contradicted(self) -> None:
        result = verify_claims("Shipping costs $5.", "Shipping is free.")["claims"][0]
        self.assertEqual(result["verdict"], VERDICT_CONTRADICTED)

    def test_claim_with_topic_overlap_but_no_support_is_not_supported(self) -> None:
        result = verify_claims("Returns take 30 days.", "Returns are available in stores.")["claims"][0]
        self.assertEqual(result["verdict"], VERDICT_UNSUPPORTED)

    def test_low_overlap_does_not_report_unrelated_negation_mismatch(self) -> None:
        result = verify_claims(
            "Returns take 30 days.",
            "Customers may keep every item and receive a full refund without returning it.",
        )["claims"][0]
        self.assertEqual(result["verdict"], VERDICT_UNSUPPORTED)
        self.assertIn("No reference sentence meets", result["explanation"])

    def test_empty_reference_and_answer(self) -> None:
        self.assertEqual(verify_claims("", ""), {"claims": [], "omissions": []})
        result = verify_claims("", "Returns take 30 days.")["claims"][0]
        self.assertEqual(result["verdict"], VERDICT_UNSUPPORTED)
        self.assertIsNone(result["evidence"])

    def test_flags_explicitly_required_fact_omitted_from_answer(self) -> None:
        result = verify_claims(
            "Customers must provide proof of purchase for returns. Returns are accepted within 30 days.",
            "Returns are accepted within 30 days.",
        )
        self.assertEqual(len(result["omissions"]), 1)
        self.assertIn("must provide proof", result["omissions"][0]["fact"])

    def test_does_not_flag_required_fact_stated_in_answer(self) -> None:
        result = verify_claims(
            "Customers must provide proof of purchase for returns.",
            "Customers must provide proof of purchase for returns.",
        )
        self.assertEqual(result["omissions"], [])

    def test_html_reports_omissions_and_known_limitations(self) -> None:
        html = render_html(
            {"claims": [], "omissions": [{"fact": "Customers must provide a receipt.", "evidence": "Customers must provide a receipt.", "explanation": "Missing."}]},
            "policy.txt",
            "answer.txt",
        )
        self.assertIn("Required facts left out", html)
        self.assertIn("Where this checker can get it wrong", html)
        self.assertIn("must provide a receipt", html)

    def test_output_fields_and_documented_threshold(self) -> None:
        result = verify_claims("", "Shipping is free.")["claims"][0]
        self.assertEqual(set(result), {"claim", "verdict", "evidence", "explanation"})
        self.assertGreater(OVERLAP_THRESHOLD, 0)

    def test_cli_reports_unreadable_file(self) -> None:
        project = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as directory:
            answer = Path(directory) / "answer.txt"
            answer.write_text("Returns take 30 days.", encoding="utf-8")
            missing = Path(directory) / "missing.txt"
            result = subprocess.run(
                [sys.executable, str(project / "cli.py"), str(missing), str(answer)],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot read input file", result.stderr)

    def test_html_report_escapes_claim_and_evidence(self) -> None:
        html = render_html(
            {"claims": [{
                "claim": "<script>alert(1)</script>",
                "verdict": "NOT_SUPPORTED",
                "evidence": "<img src=x>",
                "explanation": "No <evidence>.",
            }]},
            "policy.txt",
            "answer.txt",
        )
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&lt;img src=x&gt;", html)
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_supported_evidence_links_to_reference_sentence(self) -> None:
        reference = "Products can be returned within 30 days of purchase."
        html = render_html(
            {"claims": [{
                "claim": "Customers may return products within 30 days.",
                "verdict": "SUPPORTED",
                "evidence": reference,
                "explanation": "The reference supports this claim.",
            }], "omissions": []},
            "policy.txt",
            "answer.txt",
            reference,
        )
        self.assertIn('href="#reference-sentence-1"', html)
        self.assertIn('id="reference-sentence-1"', html)
        self.assertIn("Reference document: policy.txt", html)

    def test_combined_examples_report_has_scenario_specific_links(self) -> None:
        project = Path(__file__).resolve().parents[1]
        html = build_report(project / "examples")
        self.assertIn("24 scenarios", html)
        self.assertIn('id="scenario-1-reference-sentence-1"', html)
        self.assertIn('href="#scenario-1-reference-sentence-1"', html)

    def test_cli_writes_default_html_report(self) -> None:
        project = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as directory:
            reference = Path(directory) / "reference.txt"
            answer = Path(directory) / "answer.txt"
            reference.write_text("Returns take 30 days.", encoding="utf-8")
            answer.write_text("Returns take 30 days.", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(project / "cli.py"), str(reference), str(answer)],
                cwd=directory,
                capture_output=True,
                text=True,
                check=False,
            )
            report = Path(directory) / "report.html"
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(report.exists())
            content = report.read_text(encoding="utf-8")
        self.assertIn("<!doctype html>", content)
        self.assertIn("SUPPORTED", content)


if __name__ == "__main__":
    unittest.main()
