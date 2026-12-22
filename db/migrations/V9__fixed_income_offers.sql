-- Ofertas de renda fixa bancária (CDB, RDB, LCI, LCA) publicadas pelos participantes do Open Finance Brasil
-- (API aberta opendata-investments/bank-fixed-incomes). Cada coleta substitui as linhas da mesma fonte.
CREATE TABLE fixed_income_offers (
    id               BIGSERIAL PRIMARY KEY,
    source_url       TEXT NOT NULL,
    distributor      TEXT NOT NULL,             -- marca de quem vende (participant.brand)
    distributor_cnpj TEXT,
    issuer           TEXT NOT NULL,             -- banco que emite o título (é ele que conta no FGC)
    issuer_cnpj      TEXT,
    product          TEXT NOT NULL,             -- CDB | RDB | LCI | LCA | ...
    indexer          TEXT NOT NULL,             -- CDI | PRE | IPCA | SELIC
    rate_min         NUMERIC NOT NULL,          -- CDI/SELIC: fração do índice (1.02 = 102%); PRE: taxa ao ano; IPCA: taxa acima
    rate_max         NUMERIC NOT NULL,
    rate_typical     NUMERIC NOT NULL,          -- média das faixas ponderada pela parte das operações
    minimum_amount   NUMERIC,
    redemption       TEXT,                      -- DIARIA | DIARIA_PRAZO_CARENCIA | DATA_VENCIMENTO
    term_bucket      TEXT,                      -- 1_360 | 361_1080 | 1081+ (dias até o vencimento)
    grace_bucket     TEXT,
    collected_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX fixed_income_offers_source_idx ON fixed_income_offers (source_url);
CREATE INDEX fixed_income_offers_kind_idx ON fixed_income_offers (product, indexer);
