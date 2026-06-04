"""Centralized settings loaded from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class MySQLSettings:
    host: str
    port: int
    user: str
    password: str
    database: str

    @property
    def url(self) -> str:
        return (
            f"mysql+pymysql://{self.user}:{self.password}"
            f"@{self.host}:{self.port}/{self.database}?charset=utf8mb4"
        )


@dataclass(frozen=True)
class LLMSettings:
    provider: str           # "openai" | "anthropic" | "ollama"
    model: str
    temperature: float
    openai_api_key: str
    anthropic_api_key: str
    ollama_base_url: str


@dataclass(frozen=True)
class Settings:
    mysql: MySQLSettings
    llm: LLMSettings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    mysql = MySQLSettings(
        host=os.getenv("MYSQL_HOST", "mysql"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "csagent"),
        password=os.getenv("MYSQL_PASSWORD", "csagentpass"),
        database=os.getenv("MYSQL_DATABASE", "cs_agent"),
    )
    llm = LLMSettings(
        provider=os.getenv("LLM_PROVIDER", "ollama").lower(),
        model=os.getenv("LLM_MODEL", "llama3.1"),
        temperature=float(os.getenv("LLM_TEMPERATURE", "0")),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://ollama:11434"),
    )
    return Settings(mysql=mysql, llm=llm)
