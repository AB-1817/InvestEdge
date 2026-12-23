"""Optional/unimplemented vendors. They are listed so ops can see them, but never serve data."""
from .base import HistoryResult, MarketDataProvider, NotSupported, Quote


class _Stub(MarketDataProvider):
    def configured(self) -> bool:
        return False

    def quote(self, symbol: str) -> Quote:
        raise NotSupported(f"{self.name} adapter is not implemented")

    def history(self, symbol: str, period: str) -> HistoryResult:
        raise NotSupported(f"{self.name} adapter is not implemented")


class GrowwProvider(_Stub):
    name = "groww"


class KiteProvider(_Stub):
    name = "kite"


class TrueDataProvider(_Stub):
    """Intended licensed vendor feed for redistribution; contract and adapter pending."""
    name = "truedata"
