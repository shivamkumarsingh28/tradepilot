from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Product(BaseModel):
    sku: str
    name: str
    unit: str
    unit_price: Decimal
    min_price: Optional[Decimal] = None  # price floor: discounts can never go below this
    min_order_qty: Decimal = Decimal("1")
    stock_qty: Optional[Decimal] = None
    lead_time_days: int = 1
    aliases: list[str] = Field(default_factory=list)


class QuoteStatus(str, Enum):
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    SENT = "SENT"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    SUPERSEDED = "SUPERSEDED"


class QuoteLine(BaseModel):
    sku: str
    name: str
    unit: str
    qty: Decimal
    list_unit_price: Decimal
    discount_pct: Decimal
    unit_price: Decimal  # after discount
    line_net: Decimal
    warnings: list[str] = Field(default_factory=list)


class Quote(BaseModel):
    id: str
    status: QuoteStatus
    currency: str = "AED"
    lines: list[QuoteLine] = Field(default_factory=list)
    discount_requested_pct: Optional[Decimal] = None
    discount_applied_pct: Decimal = Decimal("0")
    subtotal_net: Decimal = Decimal("0.00")
    vat_rate: Decimal = Decimal("0.05")
    vat_amount: Decimal = Decimal("0.00")
    total: Decimal = Decimal("0.00")
    notes: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)  # clarifying questions for the buyer
    revision_of: Optional[str] = None  # previous quote id when this is a renegotiated revision
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ExtractedItem(BaseModel):
    model_config = {"extra": "forbid"}

    raw_text: str
    qty: Optional[Decimal] = None
    unit: Optional[str] = None


class ExtractedInquiry(BaseModel):
    model_config = {"extra": "forbid"}

    intent: str = "new_request"
    items: list[ExtractedItem] = Field(default_factory=list, max_length=20)
    discount_request_pct: Optional[Decimal] = None
    delivery_note: Optional[str] = None
    accepts: bool = False


class ConversationState(str, Enum):
    NEW = "NEW"
    AWAITING_CLARIFICATION = "AWAITING_CLARIFICATION"
    AWAITING_OWNER = "AWAITING_OWNER"
    QUOTE_SENT = "QUOTE_SENT"
    ORDER_OPEN = "ORDER_OPEN"
    CLOSED = "CLOSED"
    HANDOVER = "HANDOVER"


class Conversation(BaseModel):
    id: str
    state: ConversationState = ConversationState.NEW
    quote_id: Optional[str] = None
    clarify_rounds: int = 0
    pending_items: list[ExtractedItem] = Field(default_factory=list)
    handover_reason: Optional[str] = None
