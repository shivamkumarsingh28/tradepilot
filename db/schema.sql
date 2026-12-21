-- TradePilot schema (PostgreSQL 16). Target schema; the prototype uses an in-memory store.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE tenants (            -- one row per trading business (the paying customer)
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name          TEXT NOT NULL,
  trn           TEXT,             -- UAE Tax Registration Number
  currency      CHAR(3) NOT NULL DEFAULT 'AED',
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE discount_policies (  -- hard limits, enforced in code
  tenant_id            UUID PRIMARY KEY REFERENCES tenants(id),
  max_discount_pct     NUMERIC(5,2) NOT NULL DEFAULT 8.00,
  escalate_above_pct   NUMERIC(5,2) NOT NULL DEFAULT 15.00
);

CREATE TABLE products (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id      UUID NOT NULL REFERENCES tenants(id),
  sku            TEXT NOT NULL,
  name           TEXT NOT NULL,
  unit           TEXT NOT NULL,
  unit_price     NUMERIC(12,2) NOT NULL,
  min_price      NUMERIC(12,2),             -- price floor
  min_order_qty  NUMERIC(12,2) NOT NULL DEFAULT 1,
  stock_qty      NUMERIC(12,2),
  lead_time_days INT NOT NULL DEFAULT 1,
  aliases        TEXT[] NOT NULL DEFAULT '{}',
  UNIQUE (tenant_id, sku)
);

CREATE TABLE price_sheets (       -- uploaded price lists (versioned, verified before use)
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    UUID NOT NULL REFERENCES tenants(id),
  source_name  TEXT NOT NULL,
  uploaded_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  verified_by  TEXT,
  verified_at  TIMESTAMPTZ
);

CREATE TABLE buyers (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     UUID NOT NULL REFERENCES tenants(id),
  company_name  TEXT,
  contact_token TEXT NOT NULL,              -- masked reference; real contact lives in contact_vault
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE contact_vault (      -- encrypted at rest; never sent to a model
  buyer_id      UUID PRIMARY KEY REFERENCES buyers(id),
  phone_enc     BYTEA,
  email_enc     BYTEA
);

CREATE TABLE inquiries (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     UUID NOT NULL REFERENCES tenants(id),
  buyer_id      UUID REFERENCES buyers(id),
  channel       TEXT NOT NULL CHECK (channel IN ('whatsapp','telegram','email','web')),
  status        TEXT NOT NULL DEFAULT 'NEW',
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE messages (           -- conversation log: purged after 30 days
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  inquiry_id    UUID NOT NULL REFERENCES inquiries(id) ON DELETE CASCADE,
  direction     TEXT NOT NULL CHECK (direction IN ('in','out')),
  masked_body   TEXT NOT NULL,              -- PII already masked
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX messages_created_idx ON messages (created_at);

CREATE TABLE quotes (
  id                    TEXT PRIMARY KEY,
  inquiry_id            UUID NOT NULL REFERENCES inquiries(id),
  status                TEXT NOT NULL CHECK (status IN ('NEEDS_CLARIFICATION','PENDING_APPROVAL','APPROVED','SENT','REJECTED')),
  currency              CHAR(3) NOT NULL DEFAULT 'AED',
  discount_requested_pct NUMERIC(5,2),
  discount_applied_pct  NUMERIC(5,2) NOT NULL DEFAULT 0,
  subtotal_net          NUMERIC(14,2) NOT NULL DEFAULT 0,
  vat_rate              NUMERIC(4,3) NOT NULL DEFAULT 0.050,
  vat_amount            NUMERIC(14,2) NOT NULL DEFAULT 0,
  total                 NUMERIC(14,2) NOT NULL DEFAULT 0,
  created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE quote_lines (
  id                BIGSERIAL PRIMARY KEY,
  quote_id          TEXT NOT NULL REFERENCES quotes(id) ON DELETE CASCADE,
  sku               TEXT NOT NULL,
  qty               NUMERIC(12,2) NOT NULL,
  list_unit_price   NUMERIC(12,2) NOT NULL,
  discount_pct      NUMERIC(5,2) NOT NULL,
  unit_price        NUMERIC(12,2) NOT NULL,
  line_net          NUMERIC(14,2) NOT NULL
);

CREATE TABLE approvals (          -- one-click owner approval trail
  id          BIGSERIAL PRIMARY KEY,
  quote_id    TEXT NOT NULL REFERENCES quotes(id),
  decision    TEXT NOT NULL CHECK (decision IN ('APPROVED','REJECTED','EDITED')),
  decided_by  TEXT NOT NULL,
  decided_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  note        TEXT
);

CREATE TABLE follow_ups (
  id          BIGSERIAL PRIMARY KEY,
  quote_id    TEXT NOT NULL REFERENCES quotes(id),
  due_at      TIMESTAMPTZ NOT NULL,
  status      TEXT NOT NULL DEFAULT 'SCHEDULED'
);

CREATE TABLE audit_log (          -- append-only; who/what/when for every agent action
  id          BIGSERIAL PRIMARY KEY,
  tenant_id   UUID,
  actor       TEXT NOT NULL,                -- 'agent:extractor', 'owner:...'
  action      TEXT NOT NULL,
  ref_id      TEXT,
  detail      JSONB,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Retention job (run daily): DELETE FROM messages WHERE created_at < now() - interval '30 days';
