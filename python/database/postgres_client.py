"""PostgreSQL database client for HOPE Trading System"""
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool
import logging

from python.config import settings
from .models import Base

logger = logging.getLogger(__name__)


class PostgresClient:
    """PostgreSQL connection and query management"""

    def __init__(self):
        self.engine = create_engine(
            settings.postgres.dsn,
            poolclass=NullPool,  # No connection pooling for now
            echo=settings.debug
        )
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

    def init_db(self):
        """Initialize database tables"""
        try:
            Base.metadata.create_all(bind=self.engine)
            logger.info("Database tables created successfully")
        except Exception as e:
            logger.error(f"Failed to create database tables: {e}")
            raise

    def get_session(self) -> Session:
        """Get a database session"""
        return self.SessionLocal()

    def health_check(self) -> bool:
        """Check database connectivity"""
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("PostgreSQL health check: OK")
            return True
        except Exception as e:
            logger.error(f"PostgreSQL health check failed: {e}")
            return False

    def close(self):
        """Close database connection"""
        self.engine.dispose()
        logger.info("PostgreSQL connection closed")


# Global client instance
_postgres_client = None


def get_postgres_client() -> PostgresClient:
    """Get or create global PostgreSQL client"""
    global _postgres_client
    if _postgres_client is None:
        _postgres_client = PostgresClient()
    return _postgres_client
