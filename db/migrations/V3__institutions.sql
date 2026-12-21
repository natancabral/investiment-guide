-- Bancos, corretoras, apps e gestoras com as taxas lidas das páginas oficiais (job fees).
CREATE TABLE institutions (
    slug        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('banco', 'corretora', 'gestora', 'plataforma')),
    site        TEXT NOT NULL,
    fees_url    TEXT,                         -- página oficial de tarifas (curada ou achada pela IA)
    origin      TEXT NOT NULL DEFAULT 'curada' CHECK (origin IN ('curada', 'sugerida')),
    active      BOOLEAN NOT NULL DEFAULT true,
    last_error  TEXT,
    checked_at  TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE institution_fees (
    id            BIGSERIAL PRIMARY KEY,
    institution   TEXT NOT NULL REFERENCES institutions (slug) ON DELETE CASCADE,
    product       TEXT NOT NULL,              -- ex.: ações, Tesouro Direto, CDB, fundos
    fee_type      TEXT NOT NULL,              -- corretagem | custodia | administracao | performance | ...
    value_text    TEXT NOT NULL,              -- como a página diz: "Isento", "0,20% a.a.", "R$ 4,50 por ordem"
    is_free       BOOLEAN NOT NULL DEFAULT false,
    pending_text  TEXT,                       -- leitura nova diferente da atual, aguardando revisão
    pending_free  BOOLEAN,
    source_url    TEXT NOT NULL,
    checked_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (institution, product, fee_type)
);

CREATE TABLE institution_suggestions (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    kind        TEXT NOT NULL,
    site        TEXT NOT NULL,
    fees_url    TEXT,
    reason      TEXT NOT NULL,
    sources     JSONB NOT NULL DEFAULT '[]',
    status      TEXT NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'aprovada', 'rejeitada')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
