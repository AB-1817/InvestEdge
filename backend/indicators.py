"""Technical indicators (pure pandas/numpy)."""
from typing import Any

import numpy as np
import pandas as pd


def _ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False).mean()

def _rsi(series: pd.Series, length: int = 14) -> pd.Series:
    delta = series.diff()
    gain  = delta.clip(lower=0)
    loss  = -delta.clip(upper=0)
    avg_gain = gain.ewm(com=length - 1, adjust=False).mean()
    avg_loss = loss.ewm(com=length - 1, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi: pd.Series = 100 - (100 / (1 + rs))
    return rsi

def _macd(series: pd.Series, fast: Any=12, slow: Any=26, signal: Any=9) -> Any:
    ema_fast   = _ema(series, fast)
    ema_slow   = _ema(series, slow)
    macd_line  = ema_fast - ema_slow
    sig_line   = _ema(macd_line, signal)
    histogram  = macd_line - sig_line
    return macd_line, sig_line, histogram

def _bbands(series: pd.Series, length: Any=20, std: Any=2) -> Any:
    mid   = series.rolling(length).mean()
    sigma = series.rolling(length).std()
    return mid + std * sigma, mid, mid - std * sigma   # upper, mid, lower

def _atr(high: pd.Series, low: pd.Series, close: pd.Series, length: Any=14) -> pd.Series:
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low  - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(com=length - 1, adjust=False).mean()
