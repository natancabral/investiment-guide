-- Ocupações permitidas ao MEI (Anexo XI da Resolução CGSN 140/2018), lidas do Portal do Empreendedor.
-- O tipo de atividade (serviços, comércio, indústria, transporte) é deduzido da seção do CNAE.
CREATE TABLE mei_occupations (
    occupation    TEXT PRIMARY KEY,
    cnae          TEXT NOT NULL,
    atividade     TEXT NOT NULL,          -- servicos | comercio | industria | transporte_cargas | transporte_passageiros
    letter        TEXT NOT NULL,
    source_url    TEXT NOT NULL,
    page_modified TIMESTAMPTZ,            -- "modificado em" da página oficial da letra
    fetched_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX mei_occupations_cnae_idx ON mei_occupations (cnae);
