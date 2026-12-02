# NovelScore Pure 3.1.0

Standalone, deterministic Python diagnostics for observable narrative signals.

- No LLM, model weights, API key, network access, or cloud inference.
- No mandatory third-party dependencies; optional packages are documented in the bundled README.
- Reports separate signal dimensions, evidence locations, warnings, penalties, and confidence/coverage.
- The total is a heuristic diagnostic index, not a human aesthetic judgement or a guarantee of reader enjoyment.

## Download

The validated release ZIP is committed here as `NovelScore_Pure_v3.1.0.zip` after the GitHub Actions verification job completes.

## Main fixes in 3.1.0

- Chinese fallback tokenization now uses overlapping character n-grams instead of treating a whole uninterrupted Chinese sentence as one token.
- Novelty is based on local n-gram distribution and repetition, not a misleading raw unique-token ratio.
- Atmospheric openings and scene-setting can register without fight/action keywords.
- Prose diagnostics no longer assume a fixed ideal dialogue percentage.
- Short samples generate a low-confidence warning instead of an unconditional score deduction.
- Evidence coverage is reported separately and no longer secretly boosts the total.
- Added penalties and tests for unsupported keyword clusters.

## Run

Extract the ZIP, enter `novelscore_v3`, then run:

```bash
python novelscore.py input.txt
python -m unittest discover -s tests -v
```

The built-in tests use controlled synthetic fixtures to test scoring failure modes. They are regression tests, not a calibrated ranking of published authors or books.
