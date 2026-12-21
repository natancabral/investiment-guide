-- Porte e idade das instituições, lidos do IF.data do Banco Central (dados do conglomerado prudencial).
ALTER TABLE institutions
    ADD COLUMN bc_cnpj        TEXT,           -- raiz do CNPJ (8 dígitos) da instituição no Banco Central
    ADD COLUMN bc_name        TEXT,           -- nome oficial no cadastro do BC
    ADD COLUMN bc_group       TEXT,           -- código do conglomerado prudencial usado nos valores
    ADD COLUMN bc_since       DATE,           -- início de atividade no cadastro do BC
    ADD COLUMN total_assets   NUMERIC,        -- ativo total (R$)
    ADD COLUMN equity         NUMERIC,        -- patrimônio líquido (R$)
    ADD COLUMN credit_clients BIGINT,         -- clientes com operações de crédito ativas
    ADD COLUMN bc_ref         TEXT,           -- data-base dos valores (AAAAMM)
    ADD COLUMN bc_checked_at  TIMESTAMPTZ;
