from __future__ import annotations

from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException

from ..agents.pipeline import approve, handle_inquiry, reject, render_quote_text
from ..channels.telegram import parse_update
from ..config import get_settings
from ..domain.catalog import load_catalog
from ..domain.models import Quote, QuoteStatus
from ..domain.policy import DiscountPolicy

app = FastAPI(title="TradePilot API", version="0.1.0")
settings = get_settings()
CATALOG = load_catalog(settings.catalog_path)
POLICY = DiscountPolicy(max_discount_pct=settings.max_discount_pct)
QUOTES: dict[str, Quote] = {}  # prototype store; Postgres schema is in db/schema.sql


def owner_auth(x_api_key: str = Header(default="")) -> None:
    if settings.owner_api_key and x_api_key != settings.owner_api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/inquiries")
def create_inquiry(payload: dict) -> Quote:
    text = payload.get("text", "")
    if not text.strip():
        raise HTTPException(status_code=422, detail="text is required")
    quote = handle_inquiry(text, CATALOG, POLICY)
    QUOTES[quote.id] = quote
    return quote


@app.post("/webhooks/telegram")
def telegram_webhook(update: dict) -> dict:
    chat_id, text = parse_update(update)
    if not text:
        return {"ok": True}
    quote = handle_inquiry(text, CATALOG, POLICY)
    QUOTES[quote.id] = quote
    return {"ok": True, "quote_id": quote.id, "chat_id": chat_id}


@app.get("/quotes", dependencies=[Depends(owner_auth)])
def list_quotes(status: Optional[QuoteStatus] = None) -> list[Quote]:
    return [q for q in QUOTES.values() if status is None or q.status == status]


@app.post("/quotes/{quote_id}/approve", dependencies=[Depends(owner_auth)])
def approve_quote(quote_id: str) -> dict:
    quote = QUOTES.get(quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    try:
        approve(quote)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return {"quote": quote, "message": render_quote_text(quote)}


@app.post("/quotes/{quote_id}/reject", dependencies=[Depends(owner_auth)])
def reject_quote(quote_id: str) -> Quote:
    quote = QUOTES.get(quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    return reject(quote)
