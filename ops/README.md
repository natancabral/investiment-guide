# Rodar sozinho com launchd (macOS)

Estes arquivos **não foram instalados**. Para ligar, depois de `make up`:

```bash
cp ops/dev.investguide.analyzer.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/dev.investguide.analyzer.plist
```

Para desligar: `launchctl unload ~/Library/LaunchAgents/dev.investguide.analyzer.plist` e apague o arquivo copiado.
O analyzer já coleta as notícias (não há mais serviço separado).
O Docker Desktop e o Ollama precisam estar abertos. Logs em `logs/`.
