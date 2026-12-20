-- Schema único do Investiment Guide. Dono: Flyway (ver docker-compose.yml).
-- Java grava articles; Python lê, enriquece e grava o restante.

CREATE TABLE sources (
    slug        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('rss', 'youtube', 'html', 'official')),
    url         TEXT NOT NULL,
    feed_url    TEXT,
    category    TEXT NOT NULL,          -- investidor | portal | oficial | cripto
    preferred   BOOLEAN NOT NULL DEFAULT FALSE,
    enabled     BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE articles (
    id            BIGSERIAL PRIMARY KEY,
    source_slug   TEXT NOT NULL REFERENCES sources(slug),
    url           TEXT NOT NULL,
    url_hash      CHAR(64) NOT NULL UNIQUE,
    kind          TEXT NOT NULL DEFAULT 'article' CHECK (kind IN ('article', 'video')),
    title         TEXT NOT NULL,
    summary       TEXT,
    content       TEXT,
    author        TEXT,
    published_at  TIMESTAMPTZ,
    collected_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    status        TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'enriched', 'failed', 'skipped'))
);
CREATE INDEX articles_status_idx ON articles (status);
CREATE INDEX articles_published_idx ON articles (published_at DESC);

CREATE TABLE video_transcripts (
    article_id  BIGINT PRIMARY KEY REFERENCES articles(id) ON DELETE CASCADE,
    language    TEXT,
    origin      TEXT NOT NULL CHECK (origin IN ('captions', 'whisper')),
    text        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE article_analyses (
    article_id       BIGINT PRIMARY KEY REFERENCES articles(id) ON DELETE CASCADE,
    provider         TEXT NOT NULL,
    model            TEXT NOT NULL,
    sentiment        NUMERIC(4, 3),             -- -1 (negativo) a 1 (positivo)
    sentiment_label  TEXT,
    finbert_label    TEXT,
    finbert_score    NUMERIC(4, 3),
    summary          TEXT,
    tickers          TEXT[] NOT NULL DEFAULT '{}',
    thesis           TEXT,
    horizon          TEXT,
    analyzed_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX article_analyses_tickers_idx ON article_analyses USING GIN (tickers);

CREATE TABLE quotes (
    symbol    TEXT NOT NULL,
    interval  TEXT NOT NULL DEFAULT '1d',
    ts        TIMESTAMPTZ NOT NULL,
    open      NUMERIC,
    high      NUMERIC,
    low       NUMERIC,
    close     NUMERIC NOT NULL,
    volume    NUMERIC,
    source    TEXT NOT NULL,
    PRIMARY KEY (symbol, interval, ts)
);

CREATE TABLE fundamentals (
    symbol      TEXT NOT NULL,
    as_of       DATE NOT NULL,
    data        JSONB NOT NULL,                 -- P/L, DY, P/VP, setor ...
    source      TEXT NOT NULL,
    PRIMARY KEY (symbol, as_of)
);

CREATE TABLE macro_series (
    code   TEXT NOT NULL,                       -- selic, cdi, ipca, ipca_12m, usdbrl ...
    date   DATE NOT NULL,
    value  NUMERIC NOT NULL,
    PRIMARY KEY (code, date)
);

CREATE TABLE treasury_rates (
    bond       TEXT NOT NULL,                   -- "Tesouro IPCA+ 2045"
    maturity   DATE NOT NULL,
    date       DATE NOT NULL,
    buy_rate   NUMERIC,
    sell_rate  NUMERIC,
    buy_price  NUMERIC,
    sell_price NUMERIC,
    PRIMARY KEY (bond, maturity, date)
);

CREATE TABLE backtests (
    id          BIGSERIAL PRIMARY KEY,
    rule        TEXT NOT NULL,
    symbol      TEXT NOT NULL,
    params      JSONB NOT NULL DEFAULT '{}',
    stats       JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE signals (
    id           BIGSERIAL PRIMARY KEY,
    symbol       TEXT NOT NULL,
    asset_class  TEXT NOT NULL,                 -- acao | fii | etf | cripto
    zone         TEXT NOT NULL CHECK (zone IN ('barato', 'neutro', 'caro')),
    score        NUMERIC(5, 2) NOT NULL,        -- -100 (caro) a 100 (barato)
    indicators   JSONB NOT NULL,
    explanation  TEXT NOT NULL,
    dca_hint     TEXT,
    backtest_id  BIGINT REFERENCES backtests(id),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX signals_symbol_created_idx ON signals (symbol, created_at DESC);

CREATE TABLE portfolio_positions (
    id           BIGSERIAL PRIMARY KEY,
    import_id    UUID NOT NULL,
    imported_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    product      TEXT NOT NULL,
    symbol       TEXT,
    asset_class  TEXT NOT NULL,
    institution  TEXT,
    quantity     NUMERIC,
    value        NUMERIC NOT NULL
);

CREATE TABLE digests (
    id          BIGSERIAL PRIMARY KEY,
    provider    TEXT NOT NULL,
    model       TEXT NOT NULL,
    content     TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE runs (
    id           BIGSERIAL PRIMARY KEY,
    service      TEXT NOT NULL,                 -- analyzer | news-collector
    job          TEXT NOT NULL,
    started_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at  TIMESTAMPTZ,
    status       TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'ok', 'error')),
    items        INTEGER NOT NULL DEFAULT 0,
    message      TEXT
);
CREATE INDEX runs_started_idx ON runs (started_at DESC);

-- Configuração editável pelo dashboard; os dois serviços releem a cada minuto.
CREATE TABLE settings (
    key         TEXT PRIMARY KEY,
    value       JSONB NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO settings (key, value) VALUES
    ('analysis_interval_minutes', '60'),
    ('collect_interval_minutes', '60'),
    ('llm_provider', '"ollama"');
