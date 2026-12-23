"""Calibration utilities for the earnings setup score.

TODO: The setup_score returned by /api/earnings/predict is an uncalibrated
heuristic. Do not label it a probability until it has been validated here:

1. Build a dataset of (score_at_t, realized_outcome) from historical earnings
   events, using only information available before each announcement.
2. Map scores to probabilities (isotonic or Platt) fitted on a training window.
3. Evaluate out of sample with brier_score() and reliability_bins().
4. Publish the numbers alongside the score; only then rename it.
"""
from typing import List, Sequence, Tuple


def brier_score(predicted: Sequence[float], outcomes: Sequence[int]) -> float:
    if len(predicted) != len(outcomes) or not predicted:
        raise ValueError("predicted and outcomes must be equal-length and non-empty")
    return sum((p - o) ** 2 for p, o in zip(predicted, outcomes, strict=True)) / len(predicted)


def reliability_bins(
    predicted: Sequence[float], outcomes: Sequence[int], n_bins: int = 10
) -> List[Tuple[float, float, int]]:
    """Return (mean predicted, observed frequency, count) per non-empty bin."""
    if len(predicted) != len(outcomes):
        raise ValueError("predicted and outcomes must be equal-length")
    bins: List[List[Tuple[float, int]]] = [[] for _ in range(n_bins)]
    for p, o in zip(predicted, outcomes, strict=True):
        bins[min(int(p * n_bins), n_bins - 1)].append((p, o))
    return [
        (sum(p for p, _ in b) / len(b), sum(o for _, o in b) / len(b), len(b))
        for b in bins
        if b
    ]
