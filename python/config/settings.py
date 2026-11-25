"""Configuration management for HOPE Trading System

WARNING: Never hardcode credentials in this file!
Use environment variables or .env files for all secrets.
"""
from pydantic_settings import BaseSettings
import os


class PostgresSettings(BaseSettings):
    """PostgreSQL connection settings"""
    host: str = os.getenv("POSTGRES_HOST", "localhost")
    port: int = int(os.getenv("POSTGRES_PORT", "5432"))
    user: str = os.getenv("POSTGRES_USER", "trader")
    password: str = os.getenv("POSTGRES_PASSWORD", "")  # Required from env
    database: str = os.getenv("POSTGRES_DATABASE", "hope_trading")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_prefix = "POSTGRES_"

    def __init__(self, **data):
        super().__init__(**data)
        if not self.password:
            raise ValueError(
                "PostgreSQL password required. Set POSTGRES_PASSWORD environment variable."
            )

    @property
    def dsn(self) -> str:
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"


class Neo4jSettings(BaseSettings):
    """Neo4j connection settings"""
    host: str = os.getenv("NEO4J_HOST", "localhost")
    port: int = int(os.getenv("NEO4J_PORT", "7687"))
    user: str = os.getenv("NEO4J_USER", "neo4j")
    password: str = os.getenv("NEO4J_PASSWORD", "")  # Required from env
    database: str = os.getenv("NEO4J_DATABASE", "neo4j")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_prefix = "NEO4J_"

    def __init__(self, **data):
        super().__init__(**data)
        if not self.password:
            raise ValueError(
                "Neo4j password required. Set NEO4J_PASSWORD environment variable."
            )

    @property
    def uri(self) -> str:
        return f"bolt://{self.host}:{self.port}"


class RedisSettings(BaseSettings):
    """Redis connection settings"""
    host: str = os.getenv("REDIS_HOST", "localhost")
    port: int = int(os.getenv("REDIS_PORT", "6379"))
    password: str = os.getenv("REDIS_PASSWORD", "")  # Optional, can be empty
    db: int = int(os.getenv("REDIS_DB", "0"))

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_prefix = "REDIS_"

    @property
    def dsn(self) -> str:
        if self.password:
            return f"redis://:{self.password}@{self.host}:{self.port}/{self.db}"
        return f"redis://{self.host}:{self.port}/{self.db}"


class NatsSettings(BaseSettings):
    """NATS message bus settings"""
    host: str = os.getenv("NATS_HOST", "localhost")
    port: int = int(os.getenv("NATS_PORT", "4222"))
    user: str = os.getenv("NATS_USER", "trader")
    password: str = os.getenv("NATS_PASSWORD", "")  # Optional, can be empty

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_prefix = "NATS_"

    @property
    def url(self) -> str:
        if self.password:
            return f"nats://{self.user}:{self.password}@{self.host}:{self.port}"
        return f"nats://{self.host}:{self.port}"


class ExecutionSettings(BaseSettings):
    """Rust execution daemon settings"""
    grpc_host: str = os.getenv("EXECUTION_GRPC_HOST", "localhost")
    grpc_port: int = int(os.getenv("EXECUTION_GRPC_PORT", "50051"))
    max_retries: int = int(os.getenv("EXECUTION_MAX_RETRIES", "3"))
    timeout_ms: int = int(os.getenv("EXECUTION_TIMEOUT_MS", "5000"))

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_prefix = "EXECUTION_"


class TradingLimits(BaseSettings):
    """Hard-coded trading limits (enforced globally)"""
    max_position_usdt: float = float(os.getenv("TRADING_MAX_POSITION_USDT", "100000"))
    max_leverage: float = float(os.getenv("TRADING_MAX_LEVERAGE", "1.0"))
    max_drawdown_percent: float = float(os.getenv("TRADING_MAX_DRAWDOWN_PERCENT", "15.0"))
    order_timeout_ms: int = int(os.getenv("TRADING_ORDER_TIMEOUT_MS", "500"))
    
    # Demo mode settings - ACTIVE (not paper trading)
    demo_mode: bool = os.getenv("TRADING_DEMO_MODE", "true").lower() == "true"
    demo_account: str = os.getenv("TRADING_DEMO_ACCOUNT", "MT5")  # MT5 (primary), COINBASE_SANDBOX (fallback), LIVE (never use in demo)
    demo_broker: str = os.getenv("TRADING_DEMO_BROKER", "MT5")  # MT5 for Forex/CFDs, COINBASE for crypto
    demo_initial_btc: float = float(os.getenv("TRADING_DEMO_INITIAL_BTC", "10.0"))
    demo_initial_usd: float = float(os.getenv("TRADING_DEMO_INITIAL_USD", "100000.0"))
    
    # MT5 Demo account settings
    mt5_login: int = int(os.getenv("MT5_LOGIN", "1000000"))
    mt5_password: str = os.getenv("MT5_PASSWORD", "demo")
    mt5_server: str = os.getenv("MT5_SERVER", "DEMO")
    mt5_leverage: int = int(os.getenv("MT5_LEVERAGE", "100"))
    mt5_enabled: bool = os.getenv("MT5_ENABLED", "true").lower() == "true"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_prefix = "TRADING_"


class AppSettings(BaseSettings):
    """Main application settings"""
    debug: bool = os.getenv("DEBUG", "False").lower() == "true"
    environment: str = os.getenv("ENVIRONMENT", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    # Service settings
    postgres: PostgresSettings = PostgresSettings()
    neo4j: Neo4jSettings = Neo4jSettings()
    redis: RedisSettings = RedisSettings()
    nats: NatsSettings = NatsSettings()
    execution: ExecutionSettings = ExecutionSettings()
    trading_limits: TradingLimits = TradingLimits()

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
    nats: NatsSettings = NatsSettings()
    execution: ExecutionSettings = ExecutionSettings()
    trading_limits: TradingLimits = TradingLimits()

    # API settings
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_workers: int = 4

    # LLM settings
    openai_api_key: str = ""
    openai_model: str = "gpt-4-turbo-preview"

    class Config:
        env_file = ".env"
        env_nested_delimiter = "__"


# Global settings instance
settings = AppSettings()
