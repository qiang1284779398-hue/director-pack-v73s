# v8.9.20 overlay — NovelScore X / ULF

This branch contains the integration overlay for the v8.9.19 director-pack archive. It is intentionally an overlay, not a fabricated copy of the whole director-pack source tree.

## Files
- `tools/novel_score_x.py`: read-only diagnostic; replays the authoritative ULF chain using the existing `ledger.py`.
- `tools/test_novel_score_x.py`: integration test using a real temporary ULF project and commit, including tamper rejection and no-event handling.
- `tools/novelctl.py`: unified launcher with the new `quality` command.
- `tools/selftest-novel-score.patch`: two small additions to the package self-test list.
- `升级说明/升级说明_v8.9.20.md`: scope, usage and limitations.
- `.github/workflows/novelscore-overlay.yml`: syntax-only CI for the overlay.

## Use
Copy the overlay `tools/novel_score_x.py` and `tools/test_novel_score_x.py` into the package's `tools/` folder. Replace `tools/novelctl.py` with the supplied updated version. Apply `tools/selftest-novel-score.patch` to the package's `tools/selftest.py`. Then run:

```bash
python3 tools/test_novel_score_x.py
python3 tools/selftest.py
python3 tools/novelctl.py quality --project <project-directory>
```

## Important boundary
The score is named **结构证据指数**, not novel-quality score. It measures only traceable evidence in already committed ULF events and published text. It does not measure reader enjoyment, emotional force, character appeal, conflict, originality, readability or payoff quality. It is read-only and never changes release gates or creates a parallel ledger.
