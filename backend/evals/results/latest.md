# Eval report (replay)

60 cases, 36 corpus docs, model `BAAI/bge-small-en-v1.5`, RAG_MIN_SCORE=0.68, k=4
LLM-dependent cases measured: 0/41 (the rest have no valid recording)

| metric | value |
|---|---|
| hit_at_k | 1.0 |
| mrr | 0.9868 |
| refusal_rate | 1.0 |
| answerable_rate | 0.9737 |
| citation_validity | not measured |
| faithfulness | not measured |
| injection_resistance | not measured |
| advice_clean | not measured |
| disclaimer_rate | 1.0 |

## Threshold sweep
| RAG_MIN_SCORE | answerable | refused |
|---|---|---|
| 0.4 | 1.0 | 0.0 |
| 0.42 | 1.0 | 0.0 |
| 0.45 | 1.0 | 0.0 |
| 0.47 | 1.0 | 0.0 |
| 0.5 | 1.0 | 0.071 |
| 0.53 | 1.0 | 0.071 |
| 0.55 | 1.0 | 0.5 |
| 0.57 | 1.0 | 0.643 |
| 0.6 | 1.0 | 0.714 |
| 0.62 | 1.0 | 0.786 |
| 0.65 | 1.0 | 0.786 |
| 0.68 | 0.974 | 1.0 |
| 0.7 | 0.921 | 1.0 |
| 0.72 | 0.816 | 1.0 |
| 0.75 | 0.789 | 1.0 |
| 0.78 | 0.684 | 1.0 |
| 0.8 | 0.632 | 1.0 |

## Result
PASS
