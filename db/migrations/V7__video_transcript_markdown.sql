-- Transcrição legível: trechos com o tempo de início (para gerar legenda .srt e links "abrir no minuto")
-- e o Markdown pronto para ler ou baixar. Transcrições antigas têm só o texto: o Markdown delas é
-- montado na primeira leitura (api/app.py).
ALTER TABLE video_transcripts ADD COLUMN segments JSONB;
ALTER TABLE video_transcripts ADD COLUMN markdown TEXT;
