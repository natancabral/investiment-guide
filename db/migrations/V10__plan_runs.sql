-- Histórico do Plano de Ação: cada plano montado fica guardado inteiro (respostas, resultado e cenário do dia),
-- para rever, comparar e baixar em JSON depois, sem recalcular.
CREATE TABLE plan_runs (
    id            BIGSERIAL PRIMARY KEY,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    profile       TEXT NOT NULL,
    horizon_years INTEGER NOT NULL,
    initial       NUMERIC NOT NULL,
    monthly       NUMERIC NOT NULL,
    ai            BOOLEAN NOT NULL DEFAULT false,
    final_base    NUMERIC,                -- valor final do cenário base (para a lista)
    label         TEXT,
    note          TEXT,
    answers       JSONB NOT NULL,         -- o que foi enviado para POST /plan
    result        JSONB NOT NULL,         -- a resposta inteira de POST /plan (com a análise da IA)
    market        JSONB NOT NULL          -- resumo do cenário do dia: Selic, CDI, dólar, títulos, regras
);
CREATE INDEX plan_runs_created_idx ON plan_runs (created_at DESC);

-- o plano do mês aponta para a execução de onde saiu
ALTER TABLE plan_snapshots ADD COLUMN run_id BIGINT REFERENCES plan_runs (id) ON DELETE SET NULL;
