-- Plano do mês salvo, compras feitas e alertas de preço-teto (Plano de Ação).
CREATE TABLE plan_snapshots (
    id          BIGSERIAL PRIMARY KEY,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    answers     JSONB NOT NULL,
    allocation  JSONB NOT NULL,   -- [{asset_class, weight}] sem a reserva
    monthly     JSONB NOT NULL    -- lista de compras do aporte mensal [{asset_class, name, amount, ...}]
);

CREATE TABLE purchases (
    id           BIGSERIAL PRIMARY KEY,
    date         DATE NOT NULL,
    symbol       TEXT NOT NULL,                  -- ticker, ou o nome do título do Tesouro
    asset_class  TEXT NOT NULL,
    quantity     NUMERIC NOT NULL CHECK (quantity > 0),
    price        NUMERIC NOT NULL CHECK (price >= 0),
    fees         NUMERIC NOT NULL DEFAULT 0,
    note         TEXT,
    source       TEXT NOT NULL DEFAULT 'manual', -- manual | b3
    snapshot_id  BIGINT REFERENCES plan_snapshots (id) ON DELETE SET NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX purchases_date_idx ON purchases (date DESC);
-- reimportar a mesma nota da B3 não duplica
CREATE UNIQUE INDEX purchases_b3_uniq ON purchases (date, symbol, quantity, price) WHERE source = 'b3';

CREATE TABLE price_alerts (
    id             BIGSERIAL PRIMARY KEY,
    symbol         TEXT NOT NULL,             -- ticker do FII ou nome do título (ex.: "Tesouro IPCA+ 2035")
    kind           TEXT NOT NULL,             -- fii | ipca | pre
    rule           TEXT NOT NULL,             -- bazin | pvp_max | premium_min | real_rate_min | rate_min
    threshold      NUMERIC,                   -- bazin: rendimento mínimo (0.06); pvp_max: 1.0; taxas em fração
    active         BOOLEAN NOT NULL DEFAULT true,
    last_state     BOOLEAN,                   -- critério atendido na última conferência
    last_value     NUMERIC,
    last_checked_at TIMESTAMPTZ,
    last_fired_at  TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (symbol, rule)
);

CREATE TABLE alert_events (
    id        BIGSERIAL PRIMARY KEY,
    alert_id  BIGINT NOT NULL REFERENCES price_alerts (id) ON DELETE CASCADE,
    fired_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    message   TEXT NOT NULL,
    seen      BOOLEAN NOT NULL DEFAULT false
);
CREATE INDEX alert_events_unseen_idx ON alert_events (seen, fired_at DESC);
