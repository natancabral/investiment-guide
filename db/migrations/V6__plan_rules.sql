-- Regras, impostos e custos usados pelo Plano de Ação. Conferidos toda semana (fontes oficiais, notícias e RSS).
CREATE TABLE plan_rules (
    key         TEXT PRIMARY KEY,
    value       NUMERIC NOT NULL,
    unit        TEXT NOT NULL,                 -- pct (fração: 0.15 = 15%) | brl (reais)
    category    TEXT NOT NULL,                 -- imposto | custo | hipotese
    label       TEXT NOT NULL,
    auto        BOOLEAN NOT NULL DEFAULT true, -- false: hipótese do projeto, não é buscada fora
    source_url  TEXT,
    evidence    TEXT,                          -- trecho da fonte que confirma o valor
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),  -- quando o valor mudou pela última vez
    checked_at  TIMESTAMPTZ NOT NULL DEFAULT now(),  -- última conferência
    checked_by  TEXT NOT NULL DEFAULT 'inicial'      -- inicial | claude-web | ia-noticias
);

CREATE TABLE plan_rule_changes (
    id          BIGSERIAL PRIMARY KEY,
    key         TEXT NOT NULL REFERENCES plan_rules (key) ON DELETE CASCADE,
    old_value   NUMERIC NOT NULL,
    new_value   NUMERIC NOT NULL,
    source_url  TEXT,
    evidence    TEXT,
    changed_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
