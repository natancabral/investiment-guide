# Rodar sozinho com launchd (macOS)

Estes arquivos **não foram instalados**. Para ligar, depois de `make up`, rode na raiz do projeto (o `sed` troca `__REPO__` pelo caminho da pasta):

```bash
sed "s#__REPO__#$PWD#g" ops/dev.investguide.analyzer.plist > ~/Library/LaunchAgents/dev.investguide.analyzer.plist
launchctl load ~/Library/LaunchAgents/dev.investguide.analyzer.plist
```

Para desligar: `launchctl unload ~/Library/LaunchAgents/dev.investguide.analyzer.plist` e apague o arquivo copiado.
O analyzer já coleta as notícias (não há mais serviço separado).
O Docker Desktop e o Ollama precisam estar abertos. Logs em `logs/`.
