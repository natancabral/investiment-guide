-- Anexos de notas/extratos encontrados no e-mail.
CREATE TABLE email_documents (
    id          BIGSERIAL PRIMARY KEY,
    account     TEXT NOT NULL,
    message_id  TEXT NOT NULL,
    sender      TEXT NOT NULL,
    subject     TEXT NOT NULL,
    received_at TIMESTAMPTZ,
    filename    TEXT NOT NULL,
    path        TEXT NOT NULL,
    imported_at TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (account, message_id, filename)
);

-- newsletters recebidas por e-mail viram fontes de notícia
ALTER TABLE sources DROP CONSTRAINT sources_kind_check;
ALTER TABLE sources ADD CONSTRAINT sources_kind_check CHECK (kind IN ('rss', 'youtube', 'html', 'official', 'email'));
