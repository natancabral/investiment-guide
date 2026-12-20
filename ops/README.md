# Rodar sozinho com launchd (macOS)

Estes arquivos **não foram instalados**. Para ligar, depois de `make up` e de `./mvnw -DskipTests package` em `news-collector/`:

```bash
cp ops/dev.investguide.*.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/dev.investguide.analyzer.plist
launchctl load ~/Library/LaunchAgents/dev.investguide.collector.plist
```

Para desligar: `launchctl unload ~/Library/LaunchAgents/dev.investguide.analyzer.plist` (e o do collector) e apague os arquivos copiados.
O Docker Desktop e o Ollama precisam estar abertos. Logs em `logs/`.
