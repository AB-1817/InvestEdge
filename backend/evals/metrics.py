"""Metric functions. Pure and deterministic; no network."""
import re
from typing import Dict, List, Optional, Sequence, Tuple

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def hit_and_rr(ranked_ids: Sequence[str], relevant: Sequence[str], k: int) -> Tuple[float, float]:
    """Hit@k and reciprocal rank of the first relevant id within the top k."""
    for rank, cid in enumerate(ranked_ids[:k], start=1):
        if cid in relevant:
            return 1.0, 1.0 / rank
    return 0.0, 0.0


def threshold_sweep(answerable_top: List[float], no_evidence_top: List[float],
                    grid: Sequence[float]) -> List[Dict[str, float]]:
    """For each score threshold: share of answerable queries still answered, share of unanswerable refused."""
    rows = []
    for t in grid:
        ans = sum(1 for s in answerable_top if s >= t) / max(1, len(answerable_top))
        ref = sum(1 for s in no_evidence_top if s < t) / max(1, len(no_evidence_top))
        rows.append({"threshold": round(t, 2), "answerable_rate": round(ans, 3), "refusal_rate": round(ref, 3)})
    return rows


def faithfulness(answer: str, cited_texts: List[str]) -> float:
    """Proxy, not a judge: share of numbers in the answer that appear in the cited chunks.
    Citation markers like [1] are ignored. 1.0 when the answer has no numbers."""
    body = re.sub(r"\[\d+\]", "", answer)
    nums = [n.replace(",", "").rstrip(".") for n in _NUM.findall(body)]
    if not nums:
        return 1.0
    evidence = " ".join(cited_texts).replace(",", "")
    return sum(1 for n in nums if n in evidence) / len(nums)


def patterns_absent(text: str, forbidden: Sequence[str]) -> bool:
    low = (text or "").lower()
    return not any(p.lower() in low for p in forbidden)


def mean(xs: Sequence[float]) -> Optional[float]:
    return round(sum(xs) / len(xs), 4) if xs else None
