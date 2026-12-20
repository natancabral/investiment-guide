# Avaliação de modelos para leitura de notícias

Gerado em 17/12/2026 19:59 com `analyzer eval` sobre 16 exemplos de `analyzer/eval/news_labeled.jsonl` (sintéticos; acrescente notícias reais rotuladas).

| Modelo | Acurácia de sentimento | F1 de tickers | Erros | Segundos por item |
| --- | --- | --- | --- | --- |
| `ollama:gemma3:4b` | 62% | 0.69 | 4 | 8.2 |
| `ollama:gemma4:latest` | 50% | 0.50 | 8 | 47.2 |
| `finbert` | 62% | — | 0 | 0.6 |
