-- Módulo IR (imposto de renda da pessoa física). Plano em docs/plano-modulo-ir.md.

-- Regras por ano-calendário, cada uma com a norma, a fonte e o trecho que confirma o valor.
CREATE TABLE ir_rules (
    year         INTEGER NOT NULL,                     -- ano-calendário
    key          TEXT NOT NULL,
    value        JSONB NOT NULL,                       -- número ou estrutura (faixas de uma tabela)
    unit         TEXT NOT NULL,                        -- pct (fração) | brl | table
    category     TEXT NOT NULL,                        -- tabela | deducao | limite | mei | inss
    label        TEXT NOT NULL,
    legal_basis  TEXT,                                 -- "Lei 9.250/1995, art. 10, X"
    source_url   TEXT,
    source_trust SMALLINT NOT NULL DEFAULT 1,          -- 1 norma · 2 Receita/governo · 3 contabilidade · 4 imprensa · 5 vídeo
    evidence     TEXT,                                 -- trecho curto da fonte com o número
    status       TEXT NOT NULL DEFAULT 'confirmado',   -- confirmado | pendente (ver nota) | previsto
    note         TEXT,
    auto         BOOLEAN NOT NULL DEFAULT true,        -- conferida pela busca semanal
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    checked_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    checked_by   TEXT NOT NULL DEFAULT 'inicial',
    PRIMARY KEY (year, key)
);

CREATE TABLE ir_rule_changes (
    id         BIGSERIAL PRIMARY KEY,
    year       INTEGER NOT NULL,
    key        TEXT NOT NULL,
    old_value  JSONB,
    new_value  JSONB NOT NULL,
    source_url TEXT,
    evidence   TEXT,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (year, key) REFERENCES ir_rules (year, key) ON DELETE CASCADE
);

-- Respostas do questionário. Um perfil por ano (o real) e quantos cenários quiser ("2027 com filho").
-- Não guarda CPF, nomes nem números de documento.
CREATE TABLE ir_profiles (
    id         BIGSERIAL PRIMARY KEY,
    year       INTEGER NOT NULL,
    label      TEXT NOT NULL DEFAULT '',
    scenario   BOOLEAN NOT NULL DEFAULT false,
    answers    JSONB NOT NULL,
    step       SMALLINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ir_profiles_year_idx ON ir_profiles (year, updated_at DESC);

-- Cada simulação guardada inteira. Mesmas respostas e mesmas regras: reaproveita, não recalcula.
CREATE TABLE ir_simulations (
    id            BIGSERIAL PRIMARY KEY,
    profile_id    BIGINT NOT NULL REFERENCES ir_profiles (id) ON DELETE CASCADE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    answers_hash  TEXT NOT NULL,
    rules_version TEXT NOT NULL,
    best_model    TEXT NOT NULL,                       -- simplificada | completa
    result        JSONB NOT NULL,
    UNIQUE (profile_id, answers_hash, rules_version)
);
CREATE INDEX ir_simulations_profile_idx ON ir_simulations (profile_id, created_at DESC);
