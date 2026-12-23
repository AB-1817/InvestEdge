from collections import defaultdict
from typing import List, Dict

# Rule-based event tone; labels from sources are mapped, never shown as advice.
_EVENT_TONE = {"BUY": "positive", "STRONG BUY": "positive", "WATCH": "watch"}


def score_and_rank(opportunities: List[Dict]) -> List[Dict]:
    """
    Group events by symbol, sum rule-based activity scores (uncalibrated), classify into buckets,
    return one enriched entry per (symbol, title) pair — sorted by total score.
    """
    symbol_meta: Dict[str, Dict] = defaultdict(lambda: {
        "total_score": 0,
        "signal_count": 0,
        "sources": set(),
    })

    for opp in opportunities:
        sym = opp["symbol"]
        symbol_meta[sym]["total_score"] += opp.get("score", 0)
        symbol_meta[sym]["signal_count"] += 1
        symbol_meta[sym]["sources"].add(opp.get("source", ""))

    enriched = []
    for opp in opportunities:
        sym = opp["symbol"]
        meta = symbol_meta[sym]
        total = meta["total_score"]

        if total >= 80:
            bucket, bucket_color = "VERY HOT", "#dc2626"
        elif total >= 60:
            bucket, bucket_color = "HOT", "#ea580c"
        elif total >= 40:
            bucket, bucket_color = "WARM", "#d97706"
        else:
            bucket, bucket_color = "COLD", "#9ca3af"

        clean = {k: v for k, v in opp.items() if k not in ("confidence", "signal")}
        enriched.append({
            **clean,
            "event_tone": _EVENT_TONE.get(str(opp.get("signal", "")).upper(), "neutral"),
            "total_score": total,
            "bucket": bucket,
            "bucket_color": bucket_color,
            "symbol_signal_count": meta["signal_count"],
            "symbol_sources": list(meta["sources"]),
        })

    # Deduplicate by (symbol, title)
    seen = set()
    unique = []
    for opp in enriched:
        key = f"{opp['symbol']}|{opp['title']}"
        if key not in seen:
            seen.add(key)
            unique.append(opp)

    unique.sort(key=lambda x: (x["total_score"],), reverse=True)
    return unique
