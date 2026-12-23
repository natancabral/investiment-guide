-- Livro de movimentações da carteira: a posição só muda por uma linha daqui (compra, venda ou evento).
-- Preço médio, resultado e patrimônio ao longo do tempo saem da soma das linhas. Ideia e regras adaptadas
-- do Carteirada (MIT), reescritas para o Postgres.
CREATE TABLE ledger (
    id           BIGSERIAL PRIMARY KEY,
    date         DATE NOT NULL,                -- data do negócio (pregão), não da liquidação
    symbol       TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('compra', 'venda', 'bonificacao', 'desdobramento', 'grupamento',
                                               'incorporacao_entrada', 'incorporacao_saida')),
    quantity     NUMERIC NOT NULL CHECK (quantity > 0),  -- desdobramento/grupamento: o fator ("1 virou N")
    price        NUMERIC NOT NULL DEFAULT 0 CHECK (price >= 0),
    fees         NUMERIC NOT NULL DEFAULT 0 CHECK (fees >= 0),
    asset_class  TEXT NOT NULL,                -- chave da alocação-alvo (acoes_brasil, fiis, exterior...)
    broker       TEXT,
    source       TEXT NOT NULL DEFAULT 'manual', -- manual | b3_negociacao | b3_movimentacao | yahoo
    origin       TEXT,                         -- de onde veio a linha, em português, para conferir
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ledger_symbol_date_idx ON ledger (symbol, date);

-- Proventos que caíram na conta, pelo extrato de Movimentação da B3.
CREATE TABLE ledger_income (
    id          BIGSERIAL PRIMARY KEY,
    date        DATE NOT NULL,
    symbol      TEXT NOT NULL,
    kind        TEXT NOT NULL,                 -- dividendo | jcp | rendimento
    quantity    NUMERIC,
    unit_value  NUMERIC,
    value       NUMERIC NOT NULL,
    broker      TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (date, symbol, kind, value, broker)
);
CREATE INDEX ledger_income_date_idx ON ledger_income (date DESC);
