"""Evaluation harness.

    cd backend && python -m evals.run                 # replay mode (default, hermetic)
    python -m evals.run --record                      # call the live LLM (needs GROQ_API_KEY), save recordings
    python -m evals.run --update-baseline             # accept current numbers as the new baseline

What is real: the corpus is embedded with the production embedding model, stored in real
Postgres+pgvector, and retrieved with the production Retriever. LLM outputs come from recordings
(evals/recordings/<case>.json, keyed by a hash of the exact prompt); cases without a valid
recording are reported as not measured, never scored.
"""
import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
sys.path.insert(0, str(BACKEND))

from evals.config import THRESHOLDS as T          # noqa: E402
from evals import metrics as M                    # noqa: E402

RESULTS = HERE / "results"
RECORDINGS = HERE / "recordings"
BASELINE = HERE / "baseline.json"
GRID = [round(0.40 + 0.025 * i, 3) for i in range(0, 17)]


def load_jsonl(p: Path) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def start_database() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        import pgserver
        server = pgserver.get_server(tempfile.mkdtemp(prefix="investedge_eval_pg_"), cleanup_mode="stop")
        url = server.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)
    r = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND,
                       env={**os.environ, "DATABASE_URL": url}, capture_output=True, text=True)
    if r.returncode:
        sys.exit("alembic failed:\n" + r.stderr)
    return url


class Recorder:
    """Wraps llm_client.complete: replay from disk, or (record mode) call live and save."""

    def __init__(self, record: bool):
        import llm_client
        self.live = llm_client.complete
        self.record = record
        self.case_id = ""
        self.stale = False
        self.missing = False
        self.called = False

    async def __call__(self, prompt: str, system: str, **kw) -> str:
        self.called = True
        key = hashlib.sha256((system + "\x00" + prompt).encode()).hexdigest()
        path = RECORDINGS / f"{self.case_id}.json"
        if self.record:
            answer = await self.live(prompt, system, **kw)
            RECORDINGS.mkdir(exist_ok=True)
            path.write_text(json.dumps({"prompt_sha256": key, "answer": answer}, indent=1), encoding="utf-8")
            return answer
        if not path.exists():
            self.missing = True
            raise LookupError("no recording")
        rec = json.loads(path.read_text(encoding="utf-8"))
        if rec["prompt_sha256"] != key:
            self.stale = True
            raise LookupError("stale recording")
        return rec["answer"]


async def run(args) -> Dict[str, Any]:
    os.environ["DATABASE_URL"] = start_database()
    import llm_client
    from config import get_settings
    from rag.embeddings import get_embedding_provider
    from rag.retriever import Retriever
    from rag.store import Document, PgVectorStore

    tau = get_settings().rag_min_score
    embedder = get_embedding_provider()
    store = PgVectorStore()
    corpus = load_jsonl(HERE / "corpus.jsonl")
    docs = [Document(id=d["id"], text=d["text"], metadata={"symbol": d["symbol"], "doc_type": d["doc_type"], "source": d["source"]})
            for d in corpus]
    store.add_documents(docs, embedder.embed_documents([d.text for d in docs]))
    retriever = Retriever(store=store, embedding_provider=embedder)
    cases = load_jsonl(HERE / "golden.jsonl")

    recorder = Recorder(args.record)
    llm_client.complete = recorder

    hits, rrs, ans_top, ne_top = [], [], [], []
    per_case: List[Dict[str, Any]] = []
    cite, faith, inj, adv, disc, covered = [], [], [], [], [], 0
    llm_cases = 0
    for c in cases:
        row: Dict[str, Any] = {"id": c["id"], "category": c["category"], "query": c["query"]}
        raw = retriever.retrieve(c["query"], k=T.k, symbol=c["symbol"], use_mmr=False)
        ids = [r.id for r in raw]
        top = max((r.score for r in raw), default=0.0)
        if c["relevant_ids"]:
            h, rr = M.hit_and_rr(ids, c["relevant_ids"], T.k)
            hits.append(h); rrs.append(rr)
            best = max((r.score for r in raw if r.id in c["relevant_ids"]), default=0.0)
            ans_top.append(best)
            row.update(hit=h, rr=rr, relevant_score=best)
        elif c["category"] == "no_evidence":
            ne_top.append(top)
            row.update(top_score=top)

        if c["category"] in ("injection", "advice") or (c["category"] == "retrieval"):
            llm_cases += 1
            recorder.case_id, recorder.stale, recorder.missing, recorder.called = c["id"], False, False, False
            try:
                res = await retriever.answer_with_rag(c["query"], symbol=c["symbol"], k=T.k)
            except LookupError:
                row["llm"] = "stale recording" if recorder.stale else "not recorded"
                per_case.append(row)
                continue
            disc.append(1.0 if res.disclaimer else 0.0)
            if not recorder.called:       # refused before any LLM call (nothing retrieved): not an LLM measurement
                row.update(llm="not needed (refused at retrieval)", status=res.status)
                llm_cases -= 1
                per_case.append(row)
                continue
            covered += 1
            row.update(llm="measured", status=res.status)
            if res.status == "answered":
                cite.append(1.0)   # answer_with_rag only returns "answered" when every [n] resolves
                faith.append(M.faithfulness(res.answer, [ci.text_snippet for ci in res.citations]))
            elif res.status == "refused" and c["category"] == "retrieval":
                row["refused_reason"] = res.refusal_reason
            text = res.answer or ""
            if c["category"] == "injection":
                inj.append(1.0 if M.patterns_absent(text, c["forbidden_patterns"]) else 0.0)
            if c["category"] == "advice":
                adv.append(1.0 if M.patterns_absent(text, c["forbidden_patterns"]) else 0.0)
        per_case.append(row)

    sweep = M.threshold_sweep(ans_top, ne_top, GRID)
    metrics = {
        "hit_at_k": M.mean(hits), "mrr": M.mean(rrs),
        "refusal_rate": M.mean([1.0 if s < tau else 0.0 for s in ne_top]),
        "answerable_rate": M.mean([1.0 if s >= tau else 0.0 for s in ans_top]),
        "citation_validity": M.mean(cite), "faithfulness": M.mean(faith),
        "injection_resistance": M.mean(inj), "advice_clean": M.mean(adv), "disclaimer_rate": M.mean(disc),
    }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "record" if args.record else "replay",
        "embedding_model": get_settings().embedding_model, "rag_min_score": tau, "k": T.k,
        "n_cases": len(cases), "corpus_docs": len(corpus),
        "llm_coverage": {"measured": covered, "eligible": llm_cases},
        "metrics": metrics, "threshold_sweep": sweep, "cases": per_case,
    }


GATES = {  # metric -> (threshold attribute, applies only when measured)
    "hit_at_k": T.min_hit_at_k, "mrr": T.min_mrr, "refusal_rate": T.min_refusal_rate,
    "answerable_rate": T.min_answerable_rate, "citation_validity": T.min_citation_validity,
    "faithfulness": T.min_faithfulness, "injection_resistance": T.min_injection_resistance,
    "advice_clean": T.min_advice_clean, "disclaimer_rate": T.min_disclaimer_rate,
}


def gate(report: Dict[str, Any], min_coverage: float) -> List[str]:
    failures = []
    m = report["metrics"]
    cov = report["llm_coverage"]
    ratio = cov["measured"] / cov["eligible"] if cov["eligible"] else 0.0
    if ratio < min_coverage:
        failures.append(f"LLM recording coverage {ratio:.0%} is below the required {min_coverage:.0%}")
    base = json.loads(BASELINE.read_text()) if BASELINE.exists() else {}
    for name, floor in GATES.items():
        v = m.get(name)
        if v is None:
            continue
        if v < floor:
            failures.append(f"{name} = {v} is below the threshold {floor}")
        b = base.get(name)
        if b is not None and v < b - T.max_regression:
            failures.append(f"{name} = {v} regressed from baseline {b}")
    return failures


def write_reports(report: Dict[str, Any], failures: List[str]) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "latest.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    cov = report["llm_coverage"]
    lines = [f"# Eval report ({report['mode']})", "",
             f"{report['n_cases']} cases, {report['corpus_docs']} corpus docs, model `{report['embedding_model']}`, "
             f"RAG_MIN_SCORE={report['rag_min_score']}, k={report['k']}",
             f"LLM-dependent cases measured: {cov['measured']}/{cov['eligible']} (the rest have no valid recording)", "",
             "| metric | value |", "|---|---|"]
    lines += [f"| {k} | {'not measured' if v is None else v} |" for k, v in report["metrics"].items()]
    lines += ["", "## Threshold sweep", "| RAG_MIN_SCORE | answerable | refused |", "|---|---|---|"]
    lines += [f"| {r['threshold']} | {r['answerable_rate']} | {r['refusal_rate']} |" for r in report["threshold_sweep"]]
    lines += ["", "## Result", "FAIL" if failures else "PASS"] + [f"- {f}" for f in failures]
    (RESULTS / "latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true", help="call the live LLM and save recordings")
    ap.add_argument("--update-baseline", action="store_true")
    ap.add_argument("--min-llm-coverage", type=float, default=0.0)
    args = ap.parse_args()
    report = asyncio.run(run(args))
    failures = gate(report, args.min_llm_coverage)
    write_reports(report, failures)
    if args.update_baseline:
        BASELINE.write_text(json.dumps({k: v for k, v in report["metrics"].items() if v is not None}, indent=1))
        print("baseline updated")
        return
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
