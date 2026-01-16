import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class DatabaseConfig:
    host: str = os.getenv("DB_HOST", "localhost")
    port: int = int(os.getenv("DB_PORT", "5432"))
    database: str = os.getenv("DB_NAME", "autonomous_planner")
    user: str = os.getenv("DB_USER", "agentzero")
    password: str = os.getenv("DB_PASSWORD", "")  # agentzero doesn't require password

    @property
    def url(self) -> str:
        if self.password:
            return (
                f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"
            )
        return f"postgresql://{self.user}@{self.host}:{self.port}/{self.database}"

    @property
    def psycopg2_kwargs(self) -> dict:
        return {
            "host": self.host,
            "port": self.port,
            "database": self.database,
            "user": self.user,
            "password": self.password,
        }


@dataclass
class AppConfig:
    api_url: str = os.getenv("API_URL", "http://localhost:8317/v1")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    db: DatabaseConfig = field(default_factory=DatabaseConfig)


# Global config instance
config = AppConfig()
