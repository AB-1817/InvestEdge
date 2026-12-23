"""Market data layer. Use get_market_data() everywhere; never import a vendor SDK elsewhere."""
import logging
from typing import Optional

from config import get_settings

from .base import (DataUnavailable, FundamentalsResult, HistoryResult, MarketDataProvider,  # noqa: F401
                   Quote, SymbolNotFound)
from .cache import build_cache
from .instruments import master  # noqa: F401
from .providers_angel import AngelProvider
from .providers_stubs import GrowwProvider, KiteProvider, TrueDataProvider
from .providers_upstox import UpstoxProvider
from .providers_yfinance import YFinanceProvider
from .service import MarketDataService

logger = logging.getLogger("investedge.data")
_service: Optional[MarketDataService] = None


def build_service() -> MarketDataService:
    s = get_settings()
    providers = [
        UpstoxProvider(s.upstox_access_token),
        AngelProvider(s.angel_api_key, s.angel_client_code, s.angel_pin, s.angel_totp_secret),
        GrowwProvider(), KiteProvider(), TrueDataProvider(),
    ]
    if s.allow_yfinance and not s.is_production:
        providers.append(YFinanceProvider())
    elif s.allow_yfinance and s.is_production:
        logger.warning("ALLOW_YFINANCE is ignored in production.")
    return MarketDataService(providers, build_cache(s.redis_url))


def get_market_data() -> MarketDataService:
    global _service
    if _service is None:
        _service = build_service()
    return _service


def set_market_data(service: Optional[MarketDataService]) -> None:
    """Test hook / reconfiguration."""
    global _service
    _service = service
