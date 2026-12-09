# Last Stable Orbit. Everything runs in Docker except the server tests (uv).
.PHONY: help env passcode passcodes up down logs dev sandbox sandbox-down test test-server test-web reset-world backup backup-if-saved restore

help:
	@echo "make env          write .env with a random secret and a GM passcode (once)"
	@echo "make passcode     show the GM passcode (players just pick their character)"
	@echo "make up           back up the save, then build and run the app on http://localhost:8070"
	@echo "make logs         follow the app's logs"
	@echo "make down         stop everything"
	@echo "make dev          hot-reloading dev setup on http://localhost:5173"
	@echo "make sandbox      a fresh copy of your save with the Bench, hot-reloading, on http://localhost:8072 (passcode: test)"
	@echo "make sandbox-down stop the sandbox"
	@echo "make test         server tests (uv) and web tests (docker)"
	@echo "make reset-world  back up the save, then wipe it and reload the default preset"
	@echo "make backup       copy the saved game to backups/ (safe while the game runs)"
	@echo "make restore FILE=backups/<file>  put a backup back (backs up the current save first, restarts the app)"

env:
	$(shell command -v python3 || echo uv run --no-project python) scripts/make_env.py

passcode passcodes:
	@grep '^LSO_GM_PASSCODE=' .env | cut -d= -f2-

up:
	@$(MAKE) --no-print-directory backup-if-saved
	docker compose up --build -d app
	@echo "Running on http://localhost:8070 (or your LSO_PORT)"

down:
	docker compose --profile dev down

logs:
	docker compose logs -f app

dev:
	docker compose --profile dev up --build api web

sandbox:
	docker compose --profile sandbox stop sandbox sandbox-web
	docker volume create lso_lso-sandbox-data >/dev/null
	docker run --rm -v lso_lso-data:/from:ro -v lso_lso-sandbox-data:/to alpine sh -c "rm -f /to/*; cp -a /from/. /to/"
	docker compose --profile sandbox up --build -d sandbox sandbox-web
	@echo "Sandbox on http://localhost:8072 (GM passcode: test). Your real save is untouched."

sandbox-down:
	docker compose --profile sandbox stop sandbox sandbox-web

test: test-server test-web

test-server:
	cd server && uv run pytest -q

test-web:
	docker run --rm -v "$(CURDIR)":/repo -v lso-web-node-modules:/repo/web/node_modules -w /repo/web node:22-alpine \
		sh -c "npm ci --no-audit --no-fund --loglevel=error && npx tsc -b && npx vitest run"

reset-world:
	@$(MAKE) --no-print-directory backup-if-saved
	docker compose stop app
	docker compose run --rm --no-deps --entrypoint sh app -c "rm -f /data/lso.db /data/lso.db-wal /data/lso.db-shm"
	docker compose up -d app

# The saved game is lso.db in the lso_lso-data volume. scripts/save.py does the copying inside the app's image (it has
# Python's sqlite3), and each backup is one file in backups/ here, owned by whoever ran make.
SAVE = docker compose run --rm --no-deps -T -e HOST_UID=$$(id -u) -e HOST_GID=$$(id -g) -e STAMP=$$(date +%Y-%m-%d-%H%M%S) \
	-v "$(CURDIR)/scripts/save.py:/save.py:ro" --entrypoint python

backup:
	@mkdir -p backups
	@$(SAVE) -v "$(CURDIR)/backups:/backups" app /save.py backup

# make up and make reset-world back up first, once there is a save and an image to read it with
backup-if-saved:
	@if docker volume inspect lso_lso-data >/dev/null 2>&1 && docker image inspect lso-app >/dev/null 2>&1; then \
		$(MAKE) --no-print-directory backup; fi

restore:
	@test -n "$(FILE)" || { echo "Which one? make restore FILE=backups/<file>. The newest:"; ls -1t backups/*.db 2>/dev/null | head -5; exit 1; }
	@test -f "$(FILE)" || { echo "$(FILE): no such file"; exit 1; }
	@$(SAVE) -v "$(abspath $(FILE)):/restore/$(notdir $(FILE)):ro" app /save.py check /restore/$(notdir $(FILE))
	@$(MAKE) --no-print-directory backup
	docker compose stop app
	@$(SAVE) -v "$(abspath $(FILE)):/restore/$(notdir $(FILE)):ro" app /save.py restore /restore/$(notdir $(FILE)) \
		|| { docker compose up -d app; exit 1; }
	docker compose up -d app
