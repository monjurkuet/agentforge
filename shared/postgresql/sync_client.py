import logging
import psycopg2
from psycopg2.pool import ThreadedConnectionPool
from psycopg2.extras import RealDictCursor
from typing import Dict, Any, Optional, List
from shared.config import config
import time

logger = logging.getLogger(__name__)


class SyncPostgreSQLClient:
    _instance = None
    _pool = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(SyncPostgreSQLClient, cls).__new__(cls)
        return cls._instance

    def _get_pool(self):
        if self._pool is None:
            try:
                self._pool = ThreadedConnectionPool(
                    minconn=1, maxconn=10, **config.db.psycopg2_kwargs
                )
                logger.info("Successfully established sync PostgreSQL connection pool")
            except Exception as e:
                logger.error(f"Failed to create sync PostgreSQL connection pool: {e}")
                raise
        return self._pool

    def execute(self, query: str, params: Optional[tuple] = None) -> List[Dict[str, Any]]:
        pool = self._get_pool()
        conn = pool.getconn()
        print(f"🔍 [SQL] Executing: {query}")
        if params:
            print(f"📦 [SQL] Params: {params}")
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(query, params)
                if query.strip().upper().startswith("SELECT"):
                    return [dict(row) for row in cur.fetchall()]
                conn.commit()
                return []
        except Exception as e:
            conn.rollback()
            logger.error(f"Database query failed: {e}")
            raise
        finally:
            pool.putconn(conn)


# Global sync client instance
_sync_pg_client = SyncPostgreSQLClient()


def get_sync_pg_client() -> SyncPostgreSQLClient:
    return _sync_pg_client
