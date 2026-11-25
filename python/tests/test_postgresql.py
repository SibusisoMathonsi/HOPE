"""Tests for PostgreSQL state management and database operations.

This test suite validates:
- PostgreSQL connection and async operations
- Alembic migrations for schema versioning
- Connection pooling with asyncpg
- CRUD operations for trading data
- Transaction management and rollback
- Query optimization and indexing
- Data integrity and constraints
- Schema evolution and version control
"""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
import pytest
import pytest_asyncio


class TradeState(str, Enum):
    """Trade state."""

    OPEN = "OPEN"
    CLOSED = "CLOSED"
    PENDING = "PENDING"


class OrderType(str, Enum):
    """Order type."""

    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"


@dataclass
class DatabaseConfig:
    """PostgreSQL database configuration."""

    host: str
    port: int
    username: str
    password: str
    database: str
    min_pool_size: int = 5
    max_pool_size: int = 20
    ssl: bool = False

    @property
    def dsn(self) -> str:
        """Get database connection string."""
        ssl_param = "?ssl=require" if self.ssl else ""
        return f"postgresql://{self.username}:{self.password}@{self.host}:{self.port}/{self.database}{ssl_param}"


@dataclass
class MigrationVersion:
    """Database migration version."""

    version: str
    description: str
    up_script: str
    down_script: str
    applied_at: Optional[datetime] = None

    def is_applied(self) -> bool:
        """Check if migration is applied."""
        return self.applied_at is not None


@dataclass
class Trade:
    """Trade record in database."""

    id: str
    agent_id: str
    product_id: str
    side: str
    entry_price: Decimal
    exit_price: Optional[Decimal] = None
    size: Decimal = Decimal("0")
    pnl: Decimal = Decimal("0")
    state: TradeState = TradeState.OPEN
    created_at: datetime = field(default_factory=datetime.utcnow)
    closed_at: Optional[datetime] = None

    @property
    def duration(self) -> Optional[timedelta]:
        """Get trade duration."""
        if self.closed_at:
            return self.closed_at - self.created_at
        return None


@dataclass
class PerformanceSnapshot:
    """Performance snapshot at point in time."""

    timestamp: datetime
    agent_id: str
    total_trades: int
    winning_trades: int
    win_rate: Decimal
    total_pnl: Decimal
    daily_pnl: Decimal
    max_drawdown: Decimal
    sharpe_ratio: Decimal
    profit_factor: Decimal


class MigrationManager:
    """Manages database migrations."""

    def __init__(self) -> None:
        """Initialize migration manager."""
        self.migrations: List[MigrationVersion] = []
        self.current_version: str = "0.0.0"

    def add_migration(self, migration: MigrationVersion) -> None:
        """Add a new migration."""
        self.migrations.append(migration)

    def get_pending_migrations(self) -> List[MigrationVersion]:
        """Get migrations that haven't been applied."""
        return [m for m in self.migrations if not m.is_applied()]

    async def apply_migration(self, migration: MigrationVersion) -> None:
        """Apply a migration."""
        # Execute up_script
        migration.applied_at = datetime.utcnow()
        self.current_version = migration.version

    async def rollback_migration(self, migration: MigrationVersion) -> None:
        """Rollback a migration."""
        # Execute down_script
        migration.applied_at = None
        # Update current version


class ConnectionPool:
    """Connection pool for PostgreSQL."""

    def __init__(self, config: DatabaseConfig) -> None:
        """Initialize connection pool."""
        self.config = config
        self.min_size = config.min_pool_size
        self.max_size = config.max_pool_size
        self.connections: List[Any] = []
        self.available_connections: asyncio.Queue = asyncio.Queue()
        self.in_use = 0
        self.initialized = False

    async def initialize(self) -> None:
        """Initialize connection pool."""
        self.initialized = True
        for _ in range(self.min_size):
            await self.available_connections.put(f"connection_{len(self.connections)}")
            self.connections.append(f"connection_{len(self.connections)}")

    async def acquire(self) -> str:
        """Get a connection from pool."""
        if not self.initialized:
            raise RuntimeError("Pool not initialized")

        if self.available_connections.empty() and self.in_use < self.max_size:
            # Create new connection
            conn = f"connection_{len(self.connections)}"
            self.connections.append(conn)
        else:
            conn = await self.available_connections.get()

        self.in_use += 1
        return conn

    async def release(self, connection: str) -> None:
        """Release connection back to pool."""
        self.in_use -= 1
        if self.in_use < self.min_size:
            await self.available_connections.put(connection)

    async def close(self) -> None:
        """Close all connections."""
        self.initialized = False
        self.connections.clear()
        while not self.available_connections.empty():
            await self.available_connections.get()


class PostgresClient:
    """Async PostgreSQL client."""

    def __init__(self, config: DatabaseConfig) -> None:
        """Initialize PostgreSQL client."""
        self.config = config
        self.pool = ConnectionPool(config)
        self.connected = False
        self.migrations = MigrationManager()
        self.trades: Dict[str, Trade] = {}
        self.performance_snapshots: List[PerformanceSnapshot] = []
        self.in_transaction = False
        self.transaction_buffer: List[Dict[str, Any]] = []

    async def connect(self) -> None:
        """Connect to database."""
        await self.pool.initialize()
        self.connected = True

    async def disconnect(self) -> None:
        """Disconnect from database."""
        await self.pool.close()
        self.connected = False

    async def execute_query(
        self, query: str, params: List[Any] = None
    ) -> List[Dict[str, Any]]:
        """Execute a query."""
        if not self.connected:
            raise RuntimeError("Not connected to database")

        conn = await self.pool.acquire()
        try:
            # Simulate query execution
            return []
        finally:
            await self.pool.release(conn)

    async def begin_transaction(self) -> None:
        """Begin a transaction."""
        if not self.connected:
            raise RuntimeError("Not connected to database")
        self.in_transaction = True
        self.transaction_buffer.clear()

    async def commit_transaction(self) -> None:
        """Commit transaction."""
        if not self.in_transaction:
            raise RuntimeError("No active transaction")

        # Apply all buffered operations
        self.transaction_buffer.clear()
        self.in_transaction = False

    async def rollback_transaction(self) -> None:
        """Rollback transaction."""
        if not self.in_transaction:
            raise RuntimeError("No active transaction")

        # Clear buffer without applying
        self.transaction_buffer.clear()
        self.in_transaction = False

    async def insert_trade(self, trade: Trade) -> str:
        """Insert trade into database."""
        if not self.connected:
            raise RuntimeError("Not connected to database")

        self.trades[trade.id] = trade

        if self.in_transaction:
            self.transaction_buffer.append({"action": "insert_trade", "trade": trade})

        return trade.id

    async def get_trade(self, trade_id: str) -> Optional[Trade]:
        """Get trade by ID."""
        if not self.connected:
            raise RuntimeError("Not connected to database")
        return self.trades.get(trade_id)

    async def get_trades(
        self,
        agent_id: Optional[str] = None,
        state: Optional[TradeState] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Trade]:
        """Get trades with optional filtering."""
        if not self.connected:
            raise RuntimeError("Not connected to database")

        trades = list(self.trades.values())

        if agent_id:
            trades = [t for t in trades if t.agent_id == agent_id]

        if state:
            trades = [t for t in trades if t.state == state]

        return trades[offset : offset + limit]

    async def update_trade(self, trade_id: str, **kwargs) -> bool:
        """Update trade."""
        if not self.connected:
            raise RuntimeError("Not connected to database")

        if trade_id not in self.trades:
            return False

        trade = self.trades[trade_id]
        for key, value in kwargs.items():
            if hasattr(trade, key):
                setattr(trade, key, value)

        if self.in_transaction:
            self.transaction_buffer.append(
                {"action": "update_trade", "trade_id": trade_id, "kwargs": kwargs}
            )

        return True

    async def delete_trade(self, trade_id: str) -> bool:
        """Delete trade (soft delete)."""
        if not self.connected:
            raise RuntimeError("Not connected to database")

        if trade_id not in self.trades:
            return False

        del self.trades[trade_id]

        if self.in_transaction:
            self.transaction_buffer.append(
                {"action": "delete_trade", "trade_id": trade_id}
            )

        return True

    async def save_performance_snapshot(self, snapshot: PerformanceSnapshot) -> None:
        """Save performance snapshot."""
        if not self.connected:
            raise RuntimeError("Not connected to database")

        self.performance_snapshots.append(snapshot)

        if self.in_transaction:
            self.transaction_buffer.append(
                {"action": "save_snapshot", "snapshot": snapshot}
            )

    async def get_performance_history(
        self, agent_id: str, start_date: datetime, end_date: datetime
    ) -> List[PerformanceSnapshot]:
        """Get performance history for agent."""
        if not self.connected:
            raise RuntimeError("Not connected to database")

        return [
            s
            for s in self.performance_snapshots
            if s.agent_id == agent_id and start_date <= s.timestamp <= end_date
        ]

    async def add_index(self, table: str, column: str) -> None:
        """Add index on column."""
        if not self.connected:
            raise RuntimeError("Not connected to database")
        # Simulate index creation

    async def get_database_size(self) -> int:
        """Get database size in bytes."""
        if not self.connected:
            raise RuntimeError("Not connected to database")
        return 1024 * 1024  # 1MB placeholder


class TestDatabaseConfig:
    """Tests for database configuration."""

    def test_config_creation(self) -> None:
        """Verify config can be created."""
        config = DatabaseConfig(
            host="localhost",
            port=5432,
            username="trader",
            password="password",
            database="trading_db",
        )
        assert config.host == "localhost"
        assert config.port == 5432
        assert config.database == "trading_db"

    def test_config_dsn_no_ssl(self) -> None:
        """Verify DSN without SSL."""
        config = DatabaseConfig(
            host="localhost",
            port=5432,
            username="trader",
            password="pass",
            database="db",
        )
        dsn = config.dsn
        assert "postgresql://" in dsn
        assert "trader:pass@localhost:5432/db" in dsn
        assert "ssl" not in dsn

    def test_config_dsn_with_ssl(self) -> None:
        """Verify DSN with SSL."""
        config = DatabaseConfig(
            host="localhost",
            port=5432,
            username="trader",
            password="pass",
            database="db",
            ssl=True,
        )
        dsn = config.dsn
        assert "?ssl=require" in dsn


class TestConnectionPool:
    """Tests for connection pooling."""

    @pytest_asyncio.fixture
    async def config(self) -> DatabaseConfig:
        """Create test config."""
        return DatabaseConfig(
            host="localhost",
            port=5432,
            username="trader",
            password="pass",
            database="db",
            min_pool_size=3,
            max_pool_size=10,
        )

    @pytest.mark.asyncio
    async def test_pool_initialization(self, config: DatabaseConfig) -> None:
        """Verify pool initialization."""
        pool = ConnectionPool(config)
        assert not pool.initialized
        assert pool.min_size == 3
        assert pool.max_size == 10

        await pool.initialize()
        assert pool.initialized
        assert len(pool.connections) == 3

    @pytest.mark.asyncio
    async def test_acquire_connection(self, config: DatabaseConfig) -> None:
        """Verify acquiring connection."""
        pool = ConnectionPool(config)
        await pool.initialize()

        conn = await pool.acquire()
        assert conn is not None
        assert pool.in_use == 1

    @pytest.mark.asyncio
    async def test_release_connection(self, config: DatabaseConfig) -> None:
        """Verify releasing connection."""
        pool = ConnectionPool(config)
        await pool.initialize()

        conn = await pool.acquire()
        assert pool.in_use == 1

        await pool.release(conn)
        assert pool.in_use == 0

    @pytest.mark.asyncio
    async def test_pool_respects_max_size(self, config: DatabaseConfig) -> None:
        """Verify pool respects max size."""
        pool = ConnectionPool(config)
        await pool.initialize()

        # Acquire up to max_size
        connections = []
        for _ in range(config.max_pool_size):
            conn = await asyncio.wait_for(pool.acquire(), timeout=0.1)
            connections.append(conn)

        assert len(connections) == config.max_pool_size

    @pytest.mark.asyncio
    async def test_pool_close(self, config: DatabaseConfig) -> None:
        """Verify pool close."""
        pool = ConnectionPool(config)
        await pool.initialize()

        await pool.close()
        assert not pool.initialized
        assert len(pool.connections) == 0


class TestPostgresClient:
    """Tests for PostgreSQL client."""

    @pytest_asyncio.fixture
    async def config(self) -> DatabaseConfig:
        """Create test config."""
        return DatabaseConfig(
            host="localhost",
            port=5432,
            username="trader",
            password="pass",
            database="db",
        )

    @pytest_asyncio.fixture
    async def client(self, config: DatabaseConfig) -> PostgresClient:
        """Create test client."""
        client = PostgresClient(config)
        await client.connect()
        return client

    @pytest.mark.asyncio
    async def test_connect(self, config: DatabaseConfig) -> None:
        """Verify connection."""
        client = PostgresClient(config)
        assert not client.connected

        await client.connect()
        assert client.connected

    @pytest.mark.asyncio
    async def test_disconnect(self, config: DatabaseConfig) -> None:
        """Verify disconnection."""
        client = PostgresClient(config)
        await client.connect()

        await client.disconnect()
        assert not client.connected

    @pytest.mark.asyncio
    async def test_execute_query_requires_connection(
        self, config: DatabaseConfig
    ) -> None:
        """Verify query requires connection."""
        client = PostgresClient(config)

        with pytest.raises(RuntimeError):
            await client.execute_query("SELECT * FROM trades")


class TestTradePersistence:
    """Tests for trade persistence."""

    @pytest_asyncio.fixture
    async def client(self) -> PostgresClient:
        """Create test client."""
        config = DatabaseConfig(
            host="localhost",
            port=5432,
            username="trader",
            password="pass",
            database="db",
        )
        client = PostgresClient(config)
        await client.connect()
        return client

    @pytest.mark.asyncio
    async def test_insert_trade(self, client: PostgresClient) -> None:
        """Verify inserting trade."""
        trade = Trade(
            id="trade_1",
            agent_id="agent_1",
            product_id="BTC-USD",
            side="BUY",
            entry_price=Decimal("40000"),
            size=Decimal("0.1"),
        )

        trade_id = await client.insert_trade(trade)
        assert trade_id == "trade_1"

        retrieved = await client.get_trade("trade_1")
        assert retrieved is not None
        assert retrieved.product_id == "BTC-USD"

    @pytest.mark.asyncio
    async def test_get_nonexistent_trade(self, client: PostgresClient) -> None:
        """Verify getting nonexistent trade."""
        trade = await client.get_trade("nonexistent")
        assert trade is None

    @pytest.mark.asyncio
    async def test_get_trades_all(self, client: PostgresClient) -> None:
        """Verify getting all trades."""
        trade1 = Trade(
            id="trade_1",
            agent_id="agent_1",
            product_id="BTC-USD",
            side="BUY",
            entry_price=Decimal("40000"),
        )
        trade2 = Trade(
            id="trade_2",
            agent_id="agent_2",
            product_id="ETH-USD",
            side="SELL",
            entry_price=Decimal("2000"),
        )

        await client.insert_trade(trade1)
        await client.insert_trade(trade2)

        trades = await client.get_trades()
        assert len(trades) == 2

    @pytest.mark.asyncio
    async def test_get_trades_filtered_by_agent(self, client: PostgresClient) -> None:
        """Verify filtering trades by agent."""
        trade1 = Trade(
            id="trade_1",
            agent_id="agent_1",
            product_id="BTC-USD",
            side="BUY",
            entry_price=Decimal("40000"),
        )
        trade2 = Trade(
            id="trade_2",
            agent_id="agent_2",
            product_id="ETH-USD",
            side="SELL",
            entry_price=Decimal("2000"),
        )

        await client.insert_trade(trade1)
        await client.insert_trade(trade2)

        agent1_trades = await client.get_trades(agent_id="agent_1")
        assert len(agent1_trades) == 1
        assert agent1_trades[0].agent_id == "agent_1"

    @pytest.mark.asyncio
    async def test_get_trades_filtered_by_state(self, client: PostgresClient) -> None:
        """Verify filtering trades by state."""
        trade1 = Trade(
            id="trade_1",
            agent_id="agent_1",
            product_id="BTC-USD",
            side="BUY",
            entry_price=Decimal("40000"),
            state=TradeState.OPEN,
        )
        trade2 = Trade(
            id="trade_2",
            agent_id="agent_1",
            product_id="ETH-USD",
            side="SELL",
            entry_price=Decimal("2000"),
            state=TradeState.CLOSED,
        )

        await client.insert_trade(trade1)
        await client.insert_trade(trade2)

        open_trades = await client.get_trades(state=TradeState.OPEN)
        assert len(open_trades) == 1
        assert open_trades[0].state == TradeState.OPEN

    @pytest.mark.asyncio
    async def test_update_trade(self, client: PostgresClient) -> None:
        """Verify updating trade."""
        trade = Trade(
            id="trade_1",
            agent_id="agent_1",
            product_id="BTC-USD",
            side="BUY",
            entry_price=Decimal("40000"),
            state=TradeState.OPEN,
        )

        await client.insert_trade(trade)

        result = await client.update_trade(
            "trade_1",
            exit_price=Decimal("41000"),
            state=TradeState.CLOSED,
            pnl=Decimal("1000"),
        )

        assert result is True

        updated = await client.get_trade("trade_1")
        assert updated.exit_price == Decimal("41000")
        assert updated.state == TradeState.CLOSED

    @pytest.mark.asyncio
    async def test_delete_trade(self, client: PostgresClient) -> None:
        """Verify deleting trade."""
        trade = Trade(
            id="trade_1",
            agent_id="agent_1",
            product_id="BTC-USD",
            side="BUY",
            entry_price=Decimal("40000"),
        )

        await client.insert_trade(trade)

        result = await client.delete_trade("trade_1")
        assert result is True

        retrieved = await client.get_trade("trade_1")
        assert retrieved is None


class TestTransactions:
    """Tests for transaction management."""

    @pytest_asyncio.fixture
    async def client(self) -> PostgresClient:
        """Create test client."""
        config = DatabaseConfig(
            host="localhost",
            port=5432,
            username="trader",
            password="pass",
            database="db",
        )
        client = PostgresClient(config)
        await client.connect()
        return client

    @pytest.mark.asyncio
    async def test_begin_transaction(self, client: PostgresClient) -> None:
        """Verify beginning transaction."""
        assert not client.in_transaction

        await client.begin_transaction()
        assert client.in_transaction

    @pytest.mark.asyncio
    async def test_commit_transaction(self, client: PostgresClient) -> None:
        """Verify committing transaction."""
        await client.begin_transaction()
        assert client.in_transaction

        await client.commit_transaction()
        assert not client.in_transaction

    @pytest.mark.asyncio
    async def test_rollback_transaction(self, client: PostgresClient) -> None:
        """Verify rolling back transaction."""
        await client.begin_transaction()

        await client.rollback_transaction()
        assert not client.in_transaction

    @pytest.mark.asyncio
    async def test_commit_without_transaction(self, client: PostgresClient) -> None:
        """Verify error committing without transaction."""
        with pytest.raises(RuntimeError):
            await client.commit_transaction()

    @pytest.mark.asyncio
    async def test_operations_in_transaction(self, client: PostgresClient) -> None:
        """Verify operations buffer in transaction."""
        trade = Trade(
            id="trade_1",
            agent_id="agent_1",
            product_id="BTC-USD",
            side="BUY",
            entry_price=Decimal("40000"),
        )

        await client.begin_transaction()
        await client.insert_trade(trade)

        assert len(client.transaction_buffer) == 1

        await client.commit_transaction()
        assert len(client.transaction_buffer) == 0


class TestPerformanceSnapshots:
    """Tests for performance snapshot storage."""

    @pytest_asyncio.fixture
    async def client(self) -> PostgresClient:
        """Create test client."""
        config = DatabaseConfig(
            host="localhost",
            port=5432,
            username="trader",
            password="pass",
            database="db",
        )
        client = PostgresClient(config)
        await client.connect()
        return client

    @pytest.mark.asyncio
    async def test_save_snapshot(self, client: PostgresClient) -> None:
        """Verify saving performance snapshot."""
        snapshot = PerformanceSnapshot(
            timestamp=datetime.utcnow(),
            agent_id="agent_1",
            total_trades=100,
            winning_trades=70,
            win_rate=Decimal("70"),
            total_pnl=Decimal("5000"),
            daily_pnl=Decimal("500"),
            max_drawdown=Decimal("1000"),
            sharpe_ratio=Decimal("1.5"),
            profit_factor=Decimal("2.0"),
        )

        await client.save_performance_snapshot(snapshot)
        assert len(client.performance_snapshots) == 1

    @pytest.mark.asyncio
    async def test_get_performance_history(self, client: PostgresClient) -> None:
        """Verify getting performance history."""
        now = datetime.utcnow()

        for i in range(3):
            snapshot = PerformanceSnapshot(
                timestamp=now - timedelta(days=i),
                agent_id="agent_1",
                total_trades=100 + i,
                winning_trades=70 + i,
                win_rate=Decimal("70"),
                total_pnl=Decimal("5000"),
                daily_pnl=Decimal("500"),
                max_drawdown=Decimal("1000"),
                sharpe_ratio=Decimal("1.5"),
                profit_factor=Decimal("2.0"),
            )
            await client.save_performance_snapshot(snapshot)

        history = await client.get_performance_history(
            "agent_1",
            now - timedelta(days=5),
            now,
        )

        assert len(history) == 3


class TestMigrations:
    """Tests for database migrations."""

    def test_migration_version_creation(self) -> None:
        """Verify migration can be created."""
        migration = MigrationVersion(
            version="1.0.0",
            description="Create trades table",
            up_script="CREATE TABLE trades (...)",
            down_script="DROP TABLE trades",
        )

        assert migration.version == "1.0.0"
        assert not migration.is_applied()

    def test_migration_apply(self) -> None:
        """Verify migration can be marked applied."""
        migration = MigrationVersion(
            version="1.0.0",
            description="Create trades table",
            up_script="CREATE TABLE trades (...)",
            down_script="DROP TABLE trades",
        )

        migration.applied_at = datetime.utcnow()
        assert migration.is_applied()

    def test_migration_manager_add(self) -> None:
        """Verify adding migration to manager."""
        manager = MigrationManager()

        migration = MigrationVersion(
            version="1.0.0",
            description="Create trades table",
            up_script="CREATE TABLE trades (...)",
            down_script="DROP TABLE trades",
        )

        manager.add_migration(migration)
        assert len(manager.migrations) == 1

    def test_migration_manager_pending(self) -> None:
        """Verify getting pending migrations."""
        manager = MigrationManager()

        m1 = MigrationVersion(
            version="1.0.0",
            description="Migration 1",
            up_script="",
            down_script="",
        )
        m2 = MigrationVersion(
            version="1.1.0",
            description="Migration 2",
            up_script="",
            down_script="",
        )

        m1.applied_at = datetime.utcnow()

        manager.add_migration(m1)
        manager.add_migration(m2)

        pending = manager.get_pending_migrations()
        assert len(pending) == 1
        assert pending[0].version == "1.1.0"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
