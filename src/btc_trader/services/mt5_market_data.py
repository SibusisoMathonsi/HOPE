from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from importlib import import_module
from threading import Lock
from typing import Any, TypeVar

from btc_trader.domain.candles import Candle

T = TypeVar("T")


class MT5ConnectionError(RuntimeError):
    pass


class MT5MarketDataService:
    def __init__(self) -> None:
        self._lock = Lock()

    def list_bitcoin_symbols(self) -> list[str]:
        def list_symbols(mt5: Any) -> list[str]:
            symbols = mt5.symbols_get(group="*BTC*")
            if symbols is None:
                raise MT5ConnectionError(
                    f"MT5 could not list symbols: {mt5.last_error()}"
                )
            return sorted(
                symbol.name
                for symbol in symbols
                if symbol.name.upper().startswith("BTCUSD")
            )

        return self._with_connection(list_symbols)

    def fetch_candles(self, symbol: str, interval: str, count: int) -> list[Candle]:
        if not symbol.upper().startswith("BTCUSD"):
            raise ValueError("MT5 symbol must be a BTC/USD market")
        if interval not in {"1m", "5m", "15m", "1h", "4h", "1d"}:
            raise ValueError("interval is not supported")
        if not 1 <= count <= 10000:
            raise ValueError("candle count must be between 1 and 10000")

        def fetch(mt5: Any) -> list[Candle]:
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                raise MT5ConnectionError(f"MT5 symbol '{symbol}' was not found")
            if not symbol_info.visible and not mt5.symbol_select(symbol, True):
                raise MT5ConnectionError(
                    f"MT5 could not select '{symbol}': {mt5.last_error()}"
                )

            timeframe = {
                "1m": mt5.TIMEFRAME_M1,
                "5m": mt5.TIMEFRAME_M5,
                "15m": mt5.TIMEFRAME_M15,
                "1h": mt5.TIMEFRAME_H1,
                "4h": mt5.TIMEFRAME_H4,
                "1d": mt5.TIMEFRAME_D1,
            }[interval]
            rates = mt5.copy_rates_from_pos(symbol, timeframe, 1, count)
            if rates is None:
                raise MT5ConnectionError(
                    f"MT5 could not fetch {symbol} candles: {mt5.last_error()}"
                )
            if len(rates) == 0:
                raise MT5ConnectionError(
                    f"MT5 returned no closed candles for '{symbol}'"
                )

            candles = [
                Candle(
                    symbol="BTC-USD",
                    interval=interval,
                    open_time=datetime.fromtimestamp(int(rate["time"]), UTC),
                    open=Decimal(str(rate["open"])),
                    high=Decimal(str(rate["high"])),
                    low=Decimal(str(rate["low"])),
                    close=Decimal(str(rate["close"])),
                    volume=Decimal(str(rate["real_volume"] or rate["tick_volume"])),
                )
                for rate in rates
            ]
            return sorted(candles, key=lambda candle: candle.open_time)

        return self._with_connection(fetch)

    def account_snapshot(self, symbol: str) -> dict[str, object]:
        if not symbol.upper().startswith("BTCUSD"):
            raise ValueError("MT5 account positions must use a BTC/USD market")

        def read_snapshot(mt5: Any) -> dict[str, object]:
            account = mt5.account_info()
            if account is None:
                raise MT5ConnectionError(
                    f"MT5 could not read account information: {mt5.last_error()}"
                )
            positions = mt5.positions_get(symbol=symbol)
            if positions is None:
                raise MT5ConnectionError(
                    f"MT5 could not read {symbol} positions: {mt5.last_error()}"
                )

            position_types = {
                mt5.POSITION_TYPE_BUY: "buy",
                mt5.POSITION_TYPE_SELL: "sell",
            }
            return {
                "currency": str(account.currency),
                "balance": _decimal_text(account.balance, "balance"),
                "equity": _decimal_text(account.equity, "equity"),
                "profit": _decimal_text(account.profit, "profit"),
                "margin": _decimal_text(account.margin, "margin"),
                "free_margin": _decimal_text(account.margin_free, "free margin"),
                "margin_level": (
                    _decimal_text(account.margin_level, "margin level")
                    if account.margin_level is not None
                    else None
                ),
                "positions": [
                    {
                        "symbol": str(position.symbol),
                        "side": position_types.get(position.type, "unknown"),
                        "volume": _decimal_text(position.volume, "position volume"),
                        "entry_price": _decimal_text(
                            position.price_open, "position entry price"
                        ),
                        "current_price": _decimal_text(
                            position.price_current, "position current price"
                        ),
                        "profit": _decimal_text(position.profit, "position profit"),
                    }
                    for position in positions
                ],
                "last_updated_at": datetime.now(UTC).isoformat(),
            }

        return self._with_connection(read_snapshot)

    def _with_connection(self, operation: Callable[[Any], T]) -> T:
        try:
            mt5 = import_module("MetaTrader5")
        except ModuleNotFoundError as exc:
            message = (
                "MT5 support is not installed. Install the optional 'mt5' extra."
                if exc.name == "MetaTrader5"
                else f"MT5 integration is missing a required module: {exc.name}"
            )
            raise MT5ConnectionError(message) from exc
        except ImportError as exc:
            raise MT5ConnectionError(
                "MT5 integration could not load. Reinstall the optional 'mt5' extra."
            ) from exc

        with self._lock:
            if not mt5.initialize():
                raise MT5ConnectionError(
                    "Could not connect to the running MT5 terminal. "
                    f"MT5 reported: {mt5.last_error()}"
                )
            try:
                return operation(mt5)
            finally:
                mt5.shutdown()


def _decimal_text(value: object, field_name: str) -> str:
    try:
        number = Decimal(str(value))
    except (ArithmeticError, ValueError) as exc:
        raise MT5ConnectionError(f"MT5 returned invalid account {field_name}") from exc
    if not number.is_finite():
        raise MT5ConnectionError(f"MT5 returned invalid account {field_name}")
    return format(number.normalize(), "f")
