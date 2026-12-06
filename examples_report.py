"""Build one HTML report containing every example scenario."""

from __future__ import annotations

import argparse
from collections import Counter
from html import escape
from pathlib import Path
import re

from claim_checker import verify_claims
from cli import render_html


def build_report(examples_dir: Path) -> str:
    """Render all example pairs into one self-contained HTML document."""
    scenarios = [
        folder for folder in sorted(examples_dir.iterdir())
        if folder.is_dir() and (folder / "reference.txt").is_file() and (folder / "answer.txt").is_file()
    ]
    if not scenarios:
        raise ValueError(f"No example scenarios found in {examples_dir}")

    styles = ""
    sections = []
    index_links = []
    totals: Counter[str] = Counter()
    claim_count = 0
    for number, folder in enumerate(scenarios, 1):
        reference_path = folder / "reference.txt"
        answer_path = folder / "answer.txt"
        reference = reference_path.read_text(encoding="utf-8")
        answer = answer_path.read_text(encoding="utf-8")
        report = verify_claims(reference, answer)
        claim_count += len(report["claims"])
        totals.update(claim["verdict"] for claim in report["claims"])

        rendered = render_html(
            report,
            f"{folder.name}/reference.txt",
            f"{folder.name}/answer.txt",
            reference,
        )
        if not styles:
            styles = re.search(r"<style>.*?</style>", rendered, re.DOTALL).group(0)
        body = re.search(r"<body>(.*)</body>", rendered, re.DOTALL).group(1)
        body = body.replace("reference-sentence-", f"scenario-{number}-reference-sentence-")
        body = body.replace('id="reference-document"', f'id="scenario-{number}-reference-document"')
        scenario_id = f"scenario-{number}"
        index_links.append(f'<li><a href="#{scenario_id}">{escape(folder.name)}</a></li>')
        sections.append(f'<section id="{scenario_id}" class="scenario">{body}</section>')

    summary = " · ".join(
        f"{totals[label]} {label.replace('_', ' ').lower()}"
        for label in ("SUPPORTED", "PARTIALLY_SUPPORTED", "CONTRADICTED", "NOT_SUPPORTED", "OFF_TOPIC")
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>All example claim-check reports</title>
  {styles}
  <style>.scenario {{ border-top: 3px solid #cbd5e1; margin-top: 36px; padding-top: 20px; }} nav {{ background: white; border: 1px solid #dce2ea; border-radius: 12px; padding: 20px 24px; }}</style>
</head>
<body>
  <header>
    <h1>All example claim-check reports</h1>
    <p class="summary">{len(scenarios)} scenarios · {claim_count} claims</p>
    <p class="summary">{escape(summary)}</p>
  </header>
  <nav><h2>Scenarios</h2><ol>{''.join(index_links)}</ol></nav>
  {''.join(sections)}
</body>
</html>
"""


def main() -> int:
    """Write the combined example report to an HTML file."""
    parser = argparse.ArgumentParser(description="Generate one HTML report for all example scenarios.")
    parser.add_argument("--examples-dir", type=Path, default=Path("examples"), help="scenario folder (default: examples)")
    parser.add_argument("-o", "--output", type=Path, default=Path("all_examples_report.html"), help="output HTML path")
    args = parser.parse_args()
    try:
        html = build_report(args.examples_dir)
        args.output.write_text(html, encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(f"Combined report written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
