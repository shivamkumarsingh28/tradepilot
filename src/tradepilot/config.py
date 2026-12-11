"""Runtime settings read from environment variables.

Note: owner approval is NOT configurable. Every quote requires it by design.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Settings:
    max_discount_pct: Decimal = Decimal(os.getenv("MAX_DISCOUNT_PCT", "8"))
    retention_days: int = int(os.getenv("RETENTION_DAYS", "30"))
    catalog_path: str = os.getenv("CATALOG_PATH", "data/sample/catalog.csv")
    owner_api_key: str = os.getenv("OWNER_API_KEY", "")
    llm_provider: str = os.getenv("LLM_PROVIDER", "mock")
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")


def get_settings() -> Settings:
    return Settings()
