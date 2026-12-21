# Uso: make up | make analyzer | make dashboard | make test
# Derruba quem estiver escutando na porta $(1) (SIGTERM; SIGKILL se não sair em 10s)
free = @pids=$$(lsof -ti tcp:$(1) -sTCP:LISTEN); if [ -n "$$pids" ]; then echo "liberando porta $(1)"; kill $$pids; \
	for i in $$(seq 20); do lsof -ti tcp:$(1) -sTCP:LISTEN >/dev/null || break; sleep 0.5; done; \
	pids=$$(lsof -ti tcp:$(1) -sTCP:LISTEN); [ -z "$$pids" ] || kill -9 $$pids; fi

.PHONY: up down stop analyzer dashboard test status hooks version

up:            ## Postgres + migrações (db/migrations, aplicadas pelo analyzer)
	docker compose up -d --wait postgres
	cd analyzer && uv run analyzer migrate

down:
	docker compose down

analyzer: up   ## API + agendador (ciclo a cada N min)
	$(call free,28417)
	cd analyzer && uv run analyzer serve

dashboard:     ## Dashboard em http://localhost:36254
	$(call free,36254)
	cd dashboard && npm install && npm run dev

stop:          ## Para a API e o dashboard
	-@lsof -ti :28417 -ti :36254 -sTCP:LISTEN | xargs kill 2>/dev/null; echo parado

test:
	cd analyzer && uv run pytest -q
	cd dashboard && npm run build

status:
	@curl -s localhost:28417/api/health || echo "analyzer fora do ar"; echo

hooks:         ## Ativa os git hooks do projeto (bump de versão a cada commit)
	git config core.hooksPath .githooks

version:
	@cat VERSION 2>/dev/null || echo 0.1.0
