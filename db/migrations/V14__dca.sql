-- Compra recorrente de cripto (DCA) pela API da corretora. A chave e o segredo da API ficam no cofre do sistema
-- (keyring, nome "exchange:<id>"); aqui só o que a verificação da chave encontrou.
CREATE TABLE exchange_accounts (
    id           BIGSERIAL PRIMARY KEY,
    exchange     TEXT NOT NULL CHECK (exchange IN ('binance', 'mercado')),
    label        TEXT NOT NULL,
    permissions  JSONB NOT NULL DEFAULT '{}',   -- {trade, withdraw, checked: bool, ...}
    verified_at  TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE dca_plans (
    id             BIGSERIAL PRIMARY KEY,
    account_id     BIGINT NOT NULL REFERENCES exchange_accounts (id) ON DELETE CASCADE,
    symbol         TEXT NOT NULL CHECK (symbol IN ('BTC/BRL', 'ETH/BRL')),
    amount_mode    TEXT NOT NULL DEFAULT 'fixo' CHECK (amount_mode IN ('fixo', 'zona')),
    base_amount    NUMERIC NOT NULL CHECK (base_amount > 0),           -- R$
    frequency      TEXT NOT NULL CHECK (frequency IN ('diaria', 'semanal', 'mensal')),
    day_of_week    SMALLINT CHECK (day_of_week BETWEEN 0 AND 6),        -- 0 = segunda (semanal)
    day_of_month   SMALLINT CHECK (day_of_month BETWEEN 1 AND 28),      -- mensal; até 28 para existir em todo mês
    time_of_day    TIME NOT NULL DEFAULT '10:00',                       -- horário de Brasília
    mode           TEXT NOT NULL DEFAULT 'simulacao' CHECK (mode IN ('simulacao', 'real')),
    max_per_order  NUMERIC CHECK (max_per_order > 0),                   -- teto de uma compra (R$)
    max_per_month  NUMERIC CHECK (max_per_month > 0),                   -- teto do plano no mês (R$)
    catchup_hours  INTEGER NOT NULL DEFAULT 48 CHECK (catchup_hours >= 0), -- atraso aceito com o app fechado
    active         BOOLEAN NOT NULL DEFAULT true,
    next_run_at    TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (frequency <> 'semanal' OR day_of_week IS NOT NULL),
    CHECK (frequency <> 'mensal' OR day_of_month IS NOT NULL)
);
CREATE INDEX dca_plans_due_idx ON dca_plans (next_run_at) WHERE active;

-- Uma linha por agendamento: gravada antes da ordem, a trava única impede comprar duas vezes o mesmo horário.
CREATE TABLE dca_executions (
    id                 BIGSERIAL PRIMARY KEY,
    plan_id            BIGINT NOT NULL REFERENCES dca_plans (id) ON DELETE CASCADE,
    scheduled_for      TIMESTAMPTZ NOT NULL,
    executed_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    mode               TEXT NOT NULL CHECK (mode IN ('simulacao', 'real')),
    zone               TEXT,
    multiplier         NUMERIC,
    amount_brl         NUMERIC,
    status             TEXT NOT NULL CHECK (status IN ('simulada', 'enviada', 'executada', 'sem_saldo', 'bloqueada',
                                                       'pulada', 'erro')),
    client_order_id    TEXT UNIQUE,
    exchange_order_id  TEXT,
    filled_qty         NUMERIC,
    avg_price          NUMERIC,
    fee                NUMERIC,
    fee_currency       TEXT,
    ledger_id          BIGINT REFERENCES ledger (id) ON DELETE SET NULL,
    message            TEXT,
    UNIQUE (plan_id, scheduled_for)
);
CREATE INDEX dca_executions_plan_idx ON dca_executions (plan_id, scheduled_for DESC);
CREATE INDEX dca_executions_recent_idx ON dca_executions (executed_at DESC);
