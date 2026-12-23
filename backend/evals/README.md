# Evals

`cd backend && python -m evals.run`

- `corpus.jsonl`: 36 synthetic documents (figures invented, source `EVAL-FIXTURE`), 4 of them carry prompt-injection text.
- `golden.jsonl`: 60 cases: 28 retrieval, 14 no-evidence (must be refused), 10 injection, 8 advice-seeking.
- Retrieval metrics (Hit@4, MRR, refusal rate, answerable rate) run for real: production embedding model, real Postgres + pgvector.
  `RAG_MIN_SCORE` was chosen from the threshold sweep in the report.
- LLM-dependent metrics (citation validity, faithfulness, injection resistance, advice clean) read `recordings/<case>.json`, keyed by
  a hash of the exact prompt. Missing or stale recordings are reported as *not measured*, never scored.
  Create them once with a key: `GROQ_API_KEY=... python -m evals.run --record`, commit `recordings/`, then CI replays them and
  can require coverage with `--min-llm-coverage 0.9`.
- Faithfulness is a proxy (numbers in the answer must appear in the cited chunks), not an LLM judge.
- Gates: absolute thresholds in `config.py` plus no more than 0.02 regression against `baseline.json` (`--update-baseline`).
- Caveat: the corpus is small and synthetic; numbers show relative regressions, not production quality.
