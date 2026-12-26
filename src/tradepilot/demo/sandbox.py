"""Per-visitor demo sandboxes: isolation for judges (plan item A1)."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

SANDBOX_TTL_S = 3600  # 1 hour idle expiry
MAX_SANDBOXES = 200


def load_demo_traders(path: str | Path = "configs/demo_traders.yaml") -> dict[str, dict[str, Any]]:
    """Demo login directory. Tenant ids live in YAML, never in code branches."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    traders = (data or {}).get("demo_traders", {})
    if not traders:
        raise ValueError(f"No demo_traders in {path}.")
    return traders


DEMO_TRADERS = load_demo_traders()


@dataclass
class Sandbox:
    code: str
    created_at: float = field(default_factory=time.monotonic)
    last_seen: float = field(default_factory=time.monotonic)
    quotes: dict = field(default_factory=dict)
    handoffs: list = field(default_factory=list)


class SandboxRegistry:
    """In-memory, bounded, TTL-expiring. Seeds from synthetic data on start."""

    def __init__(self, ttl_s: float = SANDBOX_TTL_S, max_boxes: int = MAX_SANDBOXES):
        self._boxes: dict[str, Sandbox] = {}
        self.ttl_s = ttl_s
        self.max_boxes = max_boxes

    def get_or_create(self, code: str | None) -> Sandbox:
        self._expire()
        if code and code in self._boxes:
            box = self._boxes[code]
            box.last_seen = time.monotonic()
            return box
        if len(self._boxes) >= self.max_boxes:
            oldest = min(self._boxes.values(), key=lambda b: b.last_seen)
            del self._boxes[oldest.code]
        box = Sandbox(code=f"S-{uuid.uuid4().hex[:6].upper()}")
        self._boxes[box.code] = box
        return box

    def reset(self, code: str) -> Sandbox:
        self._boxes.pop(code, None)
        return self.get_or_create(None)

    def _expire(self) -> None:
        now = time.monotonic()
        for code in [c for c, b in self._boxes.items()
                     if now - b.last_seen > self.ttl_s]:
            del self._boxes[code]
