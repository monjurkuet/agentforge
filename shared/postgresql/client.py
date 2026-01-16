import asyncio
import json
import os
from datetime import datetime
from typing import Dict, Any, Optional, List
import asyncpg
import uuid

class PostgreSQLClient:
    def __init__(self):
        self.conn_str = os.getenv("DATABASE_URL", "postgresql://agentzero:password@localhost:5432/autonomous_planner")
        self._conn = None

    async def connect(self):
        if self._conn is None or self._conn.is_closed():
            self._conn = await asyncpg.connect(self.conn_str)
        return self._conn

    async def close(self):
        if self._conn and not self._conn.is_closed():
            await self._conn.close()
            self._conn = None

    async def fetch(self, query: str, *args) -> List[Dict[str, Any]]:
        conn = await self.connect()
        rows = await conn.fetch(query, *args)
        return [dict(row) for row in rows]

    async def fetchrow(self, query: str, *args) -> Optional[Dict[str, Any]]:
        conn = await self.connect()
        row = await conn.fetchrow(query, *args)
        return dict(row) if row else None

    async def execute(self, query: str, *args) -> str:
        conn = await self.connect()
        return await conn.execute(query, *args)

# Global client instance
_pg_client: Optional[PostgreSQLClient] = None

async def get_pg_client() -> PostgreSQLClient:
    global _pg_client
    if _pg_client is None:
        _pg_client = PostgreSQLClient()
    return _pg_client

async def ensure_pg_connection():
    client = await get_pg_client()
    await client.connect()

