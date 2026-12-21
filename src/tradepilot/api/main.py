from __future__ import annotations

from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException

from ..agents.pipeline import approve, handle_inquiry, reject, render_quote_text
from ..channels.telegram import parse_update
from ..config import get_settings
from ..domain.catalog import load_catalog
from ..domain.models import Conversation, ConversationState, Quote, QuoteStatus
from ..domain.policy import DiscountPolicy
from ..observability import get_metrics, new_request_id
from ..services.chat import handle_chat

app = FastAPI(title="TradePilot API", version="0.1.0")
settings = get_settings()
CATALOG = load_catalog(settings.catalog_path)
POLICY = DiscountPolicy(max_discount_pct=settings.max_discount_pct)
QUOTES: dict[str, Quote] = {}  # prototype store; Postgres schema is in db/schema.sql
CONVERSATIONS: dict[str, Conversation] = {}


def owner_auth(x_api_key: str = Header(default="")) -> None:
    if settings.owner_api_key and x_api_key != settings.owner_api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/inquiries")
def create_inquiry(payload: dict) -> Quote:
    """Legacy demo endpoint. New clients use POST /v1/chat."""
    text = payload.get("text", "")
    if not text.strip():
        raise HTTPException(status_code=422, detail="text is required")
    quote = handle_inquiry(text, CATALOG, POLICY)
    QUOTES[quote.id] = quote
    return quote


@app.post("/v1/chat")
def chat(payload: dict) -> dict:
    """Buyer message in -> guarded outcome out (blueprint Section 18)."""
    text = payload.get("text", "")
    external_id = str(payload.get("external_id") or "anon")
    if not text.strip():
        raise HTTPException(status_code=422, detail="text is required")
    conversation = CONVERSATIONS.get(external_id)
    if conversation is None:
        conversation = Conversation(id=f"C-{external_id}", state=ConversationState.NEW)
        CONVERSATIONS[external_id] = conversation
    result = handle_chat(
        text, CATALOG, POLICY, conversation,
        price_in_per_mtok=settings.llm_price_in_per_mtok,
        price_out_per_mtok=settings.llm_price_out_per_mtok,
        request_id=new_request_id(),
    )
    if result.quote is not None:
        QUOTES[result.quote.id] = result.quote
    return {
        "conversation_id": result.conversation_id,
        "outcome": result.outcome,
        "needs_owner": result.needs_owner,
        "quote_id": result.quote.id if result.quote else None,
        "replies": result.replies,
        "confidence": str(result.confidence),
    }


@app.post("/v1/webhooks/telegram")
def telegram_webhook_v1(update: dict) -> dict:
    return telegram_webhook(update)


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


@app.get("/v1/metrics", dependencies=[Depends(owner_auth)])
def metrics() -> dict:
    """Tenant-wise runtime metrics (blueprint Section 14). Owner auth required."""
    from ..observability import METRICS_BY_TENANT

    return {tenant: get_metrics(tenant).summary() for tenant in sorted(METRICS_BY_TENANT)}


@app.post("/quotes/{quote_id}/reject", dependencies=[Depends(owner_auth)])
def reject_quote(quote_id: str) -> Quote:
    quote = QUOTES.get(quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    return reject(quote)
