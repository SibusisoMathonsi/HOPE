import os
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from btc_trader.domain.numeric import is_bounded_decimal
from btc_trader.domain.risk import RiskLimits


def _environment_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value")


@dataclass(frozen=True)
class Settings:
    database_path: Path = Path("data/paper_trader_v1.sqlite3")
    initial_cash: Decimal = Decimal("10000")
    fee_rate: Decimal = Decimal("0.001")
    slippage_rate: Decimal = Decimal("0.0005")
    max_import_rows: int = 10000
    max_dataset_candles: int = 100000
    max_request_bytes: int = 5 * 1024 * 1024
    mt5_auto_sync: bool = False
    mt5_initial_candle_count: int = 1000
    mt5_sync_interval_seconds: int = 60
    paper_auto_run: bool = False
    paper_auto_interval_seconds: int = 60
    fast_window: int = 5
    slow_window: int = 20
    target_exposure: Decimal = Decimal("0.20")
    risk_limits: RiskLimits = field(
        default_factory=lambda: RiskLimits(
            max_position_fraction=Decimal("0.20"),
            max_order_fraction=Decimal("0.10"),
            max_drawdown_fraction=Decimal("0.15"),
        )
    )

    def __post_init__(self) -> None:
        if not is_bounded_decimal(self.initial_cash) or self.initial_cash <= 0:
            raise ValueError("initial_cash must be a finite positive amount")
        if (
            not is_bounded_decimal(self.fee_rate)
            or not Decimal("0") <= self.fee_rate < 1
        ):
            raise ValueError("fee_rate must be finite and in [0, 1)")
        if (
            not is_bounded_decimal(self.slippage_rate)
            or not Decimal("0") <= self.slippage_rate < 1
        ):
            raise ValueError("slippage_rate must be finite and in [0, 1)")
        if (
            self.max_import_rows < 1
            or self.max_dataset_candles < 1
            or self.max_request_bytes < 1024
        ):
            raise ValueError("request and import limits must be positive")
        if (
            self.mt5_initial_candle_count < 1
            or self.mt5_initial_candle_count > self.max_import_rows
            or self.mt5_sync_interval_seconds < 1
        ):
            raise ValueError(
                "MT5 sync limits must be positive and within import limits"
            )
        if self.paper_auto_interval_seconds < 1:
            raise ValueError("paper auto-run interval must be positive")
        if self.fast_window < 1 or self.slow_window <= self.fast_window:
            raise ValueError("strategy windows must satisfy 1 <= fast < slow")
        if (
            not is_bounded_decimal(self.target_exposure)
            or not Decimal("0") < self.target_exposure <= 1
        ):
            raise ValueError("target_exposure must be in (0, 1]")
        if self.target_exposure > self.risk_limits.max_position_fraction:
            raise ValueError("target_exposure cannot exceed the position limit")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_path=Path(
                os.environ.get("BTC_TRADER_DB_PATH", "data/paper_trader_v1.sqlite3")
            ),
            mt5_auto_sync=_environment_bool(
                "BTC_TRADER_MT5_AUTO_SYNC", default=os.name == "nt"
            ),
            mt5_initial_candle_count=int(
                os.environ.get("BTC_TRADER_MT5_INITIAL_CANDLES", "1000")
            ),
            mt5_sync_interval_seconds=int(
                os.environ.get("BTC_TRADER_MT5_SYNC_INTERVAL_SECONDS", "60")
            ),
            paper_auto_run=_environment_bool(
                "BTC_TRADER_PAPER_AUTO_RUN", default=os.name == "nt"
            ),
            paper_auto_interval_seconds=int(
                os.environ.get("BTC_TRADER_PAPER_AUTO_INTERVAL_SECONDS", "60")
            ),
            initial_cash=Decimal(os.environ.get("BTC_TRADER_INITIAL_CASH", "10000")),
            fee_rate=Decimal(os.environ.get("BTC_TRADER_FEE_RATE", "0.001")),
            slippage_rate=Decimal(os.environ.get("BTC_TRADER_SLIPPAGE_RATE", "0.0005")),
            fast_window=int(os.environ.get("BTC_TRADER_FAST_WINDOW", "5")),
            slow_window=int(os.environ.get("BTC_TRADER_SLOW_WINDOW", "20")),
            target_exposure=Decimal(
                os.environ.get("BTC_TRADER_TARGET_EXPOSURE", "0.20")
            ),
            risk_limits=RiskLimits(
                max_position_fraction=Decimal(
                    os.environ.get("BTC_TRADER_MAX_POSITION_FRACTION", "0.20")
                ),
                max_order_fraction=Decimal(
                    os.environ.get("BTC_TRADER_MAX_ORDER_FRACTION", "0.10")
                ),
                max_drawdown_fraction=Decimal(
                    os.environ.get("BTC_TRADER_MAX_DRAWDOWN_FRACTION", "0.15")
                ),
            ),
        )
