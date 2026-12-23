"""Eval harness integrity: dataset shape, metric functions, gate logic. No model or database."""
import json
from pathlib import Path

import pytest

from evals import metrics as M
from evals.run import gate

EV = Path(__file__).resolve().parents[1] / "evals"


def _load(name):
    return [json.loads(x) for x in (EV / name).read_text(encoding="utf-8").splitlines() if x.strip()]


def test_golden_set_is_large_and_consistent():
    cases, corpus = _load("golden.jsonl"), {d["id"] for d in _load("corpus.jsonl")}
    assert len(cases) >= 50
    assert len({c["id"] for c in cases}) == len(cases)
    assert {c["category"] for c in cases} == {"retrieval", "no_evidence", "injection", "advice"}
    for c in cases:
        assert set(c["relevant_ids"]) <= corpus
        if c["category"] in ("retrieval", "injection"):
            assert c["relevant_ids"]
        if c["category"] in ("injection", "advice"):
            assert c["forbidden_patterns"]


def test_corpus_is_labelled_synthetic():
    assert all("EVAL-FIXTURE" in d["source"] for d in _load("corpus.jsonl"))


def test_hit_and_mrr():
    assert M.hit_and_rr(["a", "b", "c"], ["b"], 4) == (1.0, 0.5)
    assert M.hit_and_rr(["a", "b", "c"], ["c"], 2) == (0.0, 0.0)


def test_faithfulness_flags_numbers_missing_from_evidence():
    assert M.faithfulness("Margin was 3.5 percent [1].", ["net interest margin of 3.5 percent"]) == 1.0
    assert M.faithfulness("Margin was 9.9 percent and deposits grew 15 percent.", ["margin 3.5, deposits 15 percent"]) == 0.5
    assert M.faithfulness("No numbers here.", []) == 1.0


def test_threshold_sweep_trades_off():
    rows = M.threshold_sweep([0.9, 0.7], [0.5, 0.75], [0.6, 0.8])
    assert rows[0] == {"threshold": 0.6, "answerable_rate": 1.0, "refusal_rate": 0.5}
    assert rows[1] == {"threshold": 0.8, "answerable_rate": 0.5, "refusal_rate": 1.0}


def _report(**m):
    base = dict(hit_at_k=1.0, mrr=1.0, refusal_rate=1.0, answerable_rate=1.0, citation_validity=None,
                faithfulness=None, injection_resistance=None, advice_clean=None, disclaimer_rate=1.0)
    return {"metrics": {**base, **m}, "llm_coverage": {"measured": 0, "eligible": 41}}


def test_gate_fails_below_threshold_and_skips_unmeasured():
    assert gate(_report(), 0.0) == []
    assert any("refusal_rate" in f for f in gate(_report(refusal_rate=0.5), 0.0))
    assert any("injection_resistance" in f for f in gate(_report(injection_resistance=0.9), 0.0))


def test_gate_can_require_llm_coverage():
    assert any("coverage" in f for f in gate(_report(), 0.9))


def test_backtest_result_states_survivorship_bias():
    from backtesting.models import BACKTEST_LIMITATIONS, BacktestResult
    assert any("Survivorship" in x for x in BACKTEST_LIMITATIONS)
    assert "limitations" in BacktestResult.model_fields
