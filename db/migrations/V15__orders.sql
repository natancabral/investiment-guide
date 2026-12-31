-- Ordens montadas pelo app (Planejar → Ordens). Nenhuma sai sem a pessoa confirmar na tela; o agendador nunca envia.
-- Dinheiro em unidades mínimas da moeda (centavos), BIGINT. Quantidade é NUMERIC (cripto tem fração).
-- Chaves e tokens das conexões ficam no cofre do sistema (vault, nome "broker:<id>"), nunca aqui.

-- Ponte MetaTrader 5 (ações e FIIs da B3) e Interactive Brokers (exterior). Cripto usa exchange_accounts (V14).
CREATE TABLE broker_connections (
    id           BIGSERIAL PRIMARY KEY,
    kind         TEXT NOT NULL CHECK (kind IN ('mt5', 'ibkr')),
    label        TEXT NOT NULL,
    settings     JSONB NOT NULL DEFAULT '{}',  -- mt5: {url}; ibkr: {host, port, client_id, account}
    last_check   JSONB,                        -- o que a última conferência encontrou (conta, saldo, demo/real)
    verified_at  TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE orders (
    id                 BIGSERIAL PRIMARY KEY,
    route              TEXT NOT NULL CHECK (route IN ('cripto', 'mt5', 'ibkr', 'manual')),
    account_id         BIGINT,                 -- cripto: exchange_accounts.id; mt5/ibkr: broker_connections.id
    mode               TEXT NOT NULL DEFAULT 'simulacao' CHECK (mode IN ('simulacao', 'real')),
    symbol             TEXT NOT NULL,          -- PETR4, BTC/BRL, VT, ou o nome do título (renda fixa)
    asset_class        TEXT NOT NULL,          -- classe do Plano de Ação (acoes, fiis, exterior, cripto, ipca...)
    side               TEXT NOT NULL DEFAULT 'compra' CHECK (side IN ('compra', 'venda')),
    currency           TEXT NOT NULL DEFAULT 'BRL' CHECK (currency IN ('BRL', 'USD')),
    amount_minor       BIGINT CHECK (amount_minor > 0),       -- valor da ordem; rascunho do exterior pode vir sem
    quantity           NUMERIC CHECK (quantity > 0),
    limit_price_minor  BIGINT CHECK (limit_price_minor > 0),
    planned_minor      BIGINT,                 -- quanto o plano do mês pedia, em centavos de R$
    status             TEXT NOT NULL DEFAULT 'rascunho'
                       CHECK (status IN ('rascunho', 'enviando', 'enviada', 'parcial', 'executada', 'cancelada',
                                         'rejeitada', 'erro')),
    client_order_id    TEXT UNIQUE,            -- ig-o-<id>: acha a ordem na corretora se a rede cair no envio
    broker_ref         TEXT,
    filled_qty         NUMERIC,
    avg_price_minor    BIGINT,
    fee_minor          BIGINT,
    note               TEXT,
    message            TEXT,
    snapshot_id        BIGINT REFERENCES plan_snapshots (id) ON DELETE SET NULL,
    ledger_id          BIGINT REFERENCES ledger (id) ON DELETE SET NULL,
    recorded           BOOLEAN NOT NULL DEFAULT false,  -- execução real já lançada em compras/livro
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    confirmed_at       TIMESTAMPTZ,
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status = 'rascunho' OR amount_minor IS NOT NULL)
);
CREATE INDEX orders_status_idx ON orders (status, created_at DESC);
CREATE INDEX orders_snapshot_idx ON orders (snapshot_id);

-- Histórico de cada ordem, só cresce: criada, editada, bloqueada, confirmada, enviada, executada, aporte pedido...
CREATE TABLE order_events (
    id        BIGSERIAL PRIMARY KEY,
    order_id  BIGINT NOT NULL REFERENCES orders (id),
    at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    kind      TEXT NOT NULL,
    detail    JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX order_events_order_idx ON order_events (order_id, at);

-- Conexões do Open Finance (Pluggy), só leitura: cada item é um banco ou corretora autorizado pela pessoa.
CREATE TABLE openfinance_items (
    item_id       TEXT PRIMARY KEY,
    label         TEXT NOT NULL,
    connector     TEXT,
    status        TEXT,
    last_sync_at  TIMESTAMPTZ,
    last_error    TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
