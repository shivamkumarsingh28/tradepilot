"""Typed tenant config loader. YAML + adapters only; no tenant branching in code."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field


class SellerInfo(BaseModel):
    name: str = ""
    trn: str = ""
    address: str = ""


class PolicyConfig(BaseModel):
    max_discount_pct: Decimal = Decimal("8")
    escalate_above_pct: Decimal = Decimal("15")
    owner_review_above_aed: Decimal = Decimal("50000")
    payment_terms_days: int = 30
    quote_valid_days: int = 7


class RulesConfig(BaseModel):
    forbid_delivery_date_promise: bool = False


class DataSourceConfig(BaseModel):
    type: Literal["csv", "json", "csv_semicolon"] = "csv"
    path: str = ""
    delimiter: str = ","
    decimal_comma: bool = False
    field_map: dict[str, str] = Field(default_factory=dict)
    unit_map: dict[str, str] = Field(default_factory=dict)
    alias_separator: str = ";"


class TenantConfig(BaseModel):
    tenant_id: str
    display_name: str = ""
    languages: list[str] = Field(default_factory=lambda: ["en"])
    currency: str = "AED"
    fx_to_aed: Decimal = Decimal("1")
    seller: SellerInfo = Field(default_factory=SellerInfo)
    policies: PolicyConfig = Field(default_factory=PolicyConfig)
    rules: RulesConfig = Field(default_factory=RulesConfig)
    data_source: DataSourceConfig = Field(default_factory=DataSourceConfig)
    api_key_env: str = ""


def _read_yaml(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Tenant config {path} must be a YAML mapping.")
    return data


def load_tenant_config(path: str | Path) -> TenantConfig:
    """Load and validate one tenant YAML file."""
    return TenantConfig.model_validate(_read_yaml(path))


def load_all_tenant_configs(config_dir: str | Path = "configs/tenants") -> dict[str, TenantConfig]:
    """Load every *.yaml/*.yml file in the directory, keyed by tenant_id."""
    directory = Path(config_dir)
    configs: dict[str, TenantConfig] = {}
    for path in sorted([*directory.glob("*.yaml"), *directory.glob("*.yml")]):
        config = load_tenant_config(path)
        if config.tenant_id in configs:
            raise ValueError(f"Duplicate tenant_id {config.tenant_id!r} in {path}.")
        configs[config.tenant_id] = config
    if not configs:
        raise ValueError(f"No tenant configs found in {directory}.")
    return configs
