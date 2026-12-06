# Grounded or Not

A small, deterministic checker that compares claims in an AI-generated answer with a reference policy document. It uses only Python's standard library; no network access, paid API, or model is involved.

## Run

Requires Python 3.10 or later. From this directory, check two UTF-8 text files with:

```sh
python3 cli.py path/to/reference.txt path/to/answer.txt
```

The command creates `report.html` in the current directory. Open it in a browser to view each claim, verdict, explanation, matching reference evidence, and any explicitly required facts the answer appears to omit. Evidence links jump to the matching sentence in the embedded reference document. Choose a different destination with `-o`:

```sh
python3 cli.py reference.txt answer.txt --output results/check.html
```

Empty answers produce a report saying no claims were found. Missing or unreadable inputs and unwritable output paths produce a concise error on stderr and a nonzero exit status.

Run the automated tests with:

```sh
python -m unittest discover -s tests -v
```

Runnable examples are under `examples/`: A-L give two examples for each verdict/omission case. M-X add more paraphrase, number, negation, weak-overlap, and omission cases. Each scenario folder contains a `reference.txt` and `answer.txt` and can be run with the CLI. For example:

```sh
python3 cli.py examples/scenario_a_supported/reference.txt examples/scenario_a_supported/answer.txt
```

To generate one HTML report for every scenario:

```sh
mkdir -p reports
for scenario in examples/scenario_*; do
  name="${scenario##*/}"
  python3 cli.py "$scenario/reference.txt" "$scenario/answer.txt" --output "reports/$name.html"
done
```

To put every scenario in a single report instead, run:

```sh
python3 examples_report.py
```

This creates `all_examples_report.html` with a scenario index, combined verdict counts, and scenario-specific links to each reference sentence. Use `--output path/to/report.html` to choose another file.

## Architecture and algorithm

`claim_checker.py` extracts sentence- and bullet-level statements and checks their clauses. It treats `and`, `but`, `whereas`, and semicolons as clause boundaries; this simple rule can split coordinated phrases that are not full claims. `cli.py` handles file input and writes an escaped, self-contained HTML report. `tests/` covers extraction, verdicts, evidence, empty input, HTML escaping, and numeric and negation mismatches.

The checker normalizes words, removes a fixed set of common function words, applies a small hand-written synonym map, and scores each clause by the fraction of its distinct content words present in a reference sentence. A score of **70% or higher** supports a clause. Explicit numeric, negation, or small-list opposite-word mismatches can yield `CONTRADICTED`. A claim with no content-word overlap is `OFF_TOPIC`; a related claim without enough evidence is `NOT_SUPPORTED`. Mixed claims can be `PARTIALLY_SUPPORTED`. The report also checks for omitted facts in reference sentences with clear mandatory wording such as “must,” “shall,” or “required”; it does not infer which ordinary facts are important. Evidence and a short explanation accompany each result.

This approach was chosen because the assignment prioritizes deterministic, explainable results that can run without external services. `NOT_SUPPORTED` means the reference did not provide enough evidence under this heuristic; it does not establish that a claim is false.

## Limitations and next improvement

Sentence and clause splitting, inflection handling, synonym matching, and the overlap threshold are simple heuristics. Lexical overlap can miss genuine paraphrases or match words that express different meanings; the hand-built vocabulary only covers a few common policy terms. Omission detection only recognizes explicit requirement phrases, so it can miss important facts described without them. The report calls out these failure modes so verdicts can be reviewed against the evidence. A next improvement would be a larger, reviewed set of policy-specific fixtures and rules for common comparisons and qualifiers, while keeping the behavior deterministic.
