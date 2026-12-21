-- Tentativas de enriquecimento: falhas passageiras (ex.: 403 do YouTube) voltam para a fila
-- até MAX_ATTEMPTS (nlp/pipeline.py). Os 'failed' já existentes começam em 0 e serão tentados de novo.
ALTER TABLE articles ADD COLUMN attempts SMALLINT NOT NULL DEFAULT 0;
