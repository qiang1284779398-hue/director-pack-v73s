# v8.9.21 overlay — blind/adversarial chapter story review

This is an overlay for the existing director-pack package, not a duplicate copy of the full package.

## What it adds

- `tools/novel_score_story.py`: semantic chapter review using two independent model passes.
- Blind reader pass: sees only the chapter prose and rates ten dimensions.
- Adversarial pass: challenges the first pass and must provide counter-evidence from the prose.
- Every dimension requires exact quotations found in the chapter. Fabricated or paraphrased quotations are rejected.
- Final scores are conservative: adversarial score can lower the first score; an uplift is capped at 0.5/10.
- Each chapter report stores the exact body SHA256. Any body change requires a new review.
- Missing API/model configuration or failed review is marked `NOT_EVALUATED`; no fake score is generated.
- Existing `quality` remains the ULF structural-evidence diagnostic. New `story-score` is separate; neither replaces the other.

## Ten dimensions

Opening attraction, conflict pressure, character choice, causality, cost/risk, scene embodiment, emotional impact, payoff, novelty, and retention drive.

## Install into the full package

Copy these overlay files into the corresponding locations:
- `v8.9.21-overlay/tools/novel_score_story.py` → package `tools/novel_score_story.py`
- `v8.9.21-overlay/tools/novelctl.py` → package `tools/novelctl.py`
- `v8.9.21-overlay/tools/test_novel_score_story.py` → package `tools/test_novel_score_story.py`

## Configure a compatible model endpoint

Set environment variables in the machine running the package:
- `NOVELSCORE_BASE_URL`: OpenAI-compatible API base URL, e.g. `https://api.example.com/v1`
- `NOVELSCORE_API_KEY`: API key
- `NOVELSCORE_MODEL`: model identifier

No key is stored in the repository. The reviewer needs a model capable of returning structured JSON. One chapter uses two model calls.

## Run

```bash
python3 tools/test_novel_score_story.py
python3 tools/novelctl.py story-score --project <project-directory> --json /tmp/story-score.json
python3 tools/novelctl.py story-score --project <project-directory> --chapter 12 --json /tmp/ch12-story-score.json
```

The report path must be outside the project directory so it cannot contaminate ULF-bound views.

## Important limits

This is model-assisted semantic evaluation, not an objective truth or a substitute for human readers. Scores depend on the selected model and prompt interpretation. Calibrate it against human-rated sample chapters before treating thresholds as publication gates. The tool does not alter prose, ULF, release gates, or ledger state. The current version is diagnostic only and does not block publication.
