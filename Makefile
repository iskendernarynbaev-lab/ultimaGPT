.DEFAULT_GOAL := help
.PHONY: help setup dev dev-worker eval-rag dev-web up down logs create-admin grant-admin db-up db-down storage-up storage-down migrate rollback migration migration-status \
	format lint typecheck test check

HOST ?= 127.0.0.1
# Сервисы, у которых есть база и миграции.
SERVICES := api auth harness rag
SERVICE ?= api
PORT_api := 8000
PORT_auth := 8001
PORT_harness := 8002
PORT_rag := 8003
PORT ?= $(PORT_$(SERVICE))
STEPS ?= 1

# Путь к сокету внутри Docker-хоста: без него тесты не стартуют в Colima.
export TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE ?= /var/run/docker.sock

# От имени этого пользователя контейнеры auth, harness и rag читают свои секретные ключи.
export HOST_UID := $(shell id -u)

NPM := npm --prefix services/web
ALEMBIC := uv run --package ultima-$(SERVICE) alembic -c services/$(SERVICE)/alembic.ini
AUTH_CLI := PYTHONPATH=services/auth/src uv run --package ultima-auth python -m ultima_auth.cli
HARNESS_CLI := PYTHONPATH=services/harness/src uv run --package ultima-harness python -m ultima_harness.cli
RAG_CLI := PYTHONPATH=services/rag/src uv run --package ultima-rag python -m ultima_rag.cli

help: ## Показать список команд
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-18s %s\n", $$1, $$2}'

setup: ## Установить зависимости, создать .env и секретные ключи
	uv sync --all-packages
	$(NPM) ci
	@test -f .env || cp .env.example .env
	@# Настройки, появившиеся после создания .env. Заданные значения не меняются.
	@added=$$(awk -F= 'NR == FNR { known[$$1]; next } /^[A-Z]/ && !($$1 in known)' .env .env.example); \
		if [ -n "$$added" ]; then printf '\n%s\n' "$$added" >> .env; echo "Added to .env:"; echo "$$added" | cut -d= -f1; fi
	@$(AUTH_CLI) generate-key
	@$(HARNESS_CLI)
	@$(RAG_CLI)

dev: ## Запустить сервис с автоперезагрузкой (SERVICE=api|auth|harness|rag, PORT=...)
	uv run --package ultima-$(SERVICE) uvicorn --factory ultima_$(SERVICE).main:create_app --app-dir services/$(SERVICE)/src --reload --reload-dir services/$(SERVICE)/src --host $(HOST) --port $(PORT)

dev-worker: ## Запустить загрузку страниц Confluence в индекс, для make dev SERVICE=rag
	PYTHONPATH=services/rag/src uv run --package ultima-rag python -m ultima_rag.worker

eval-rag: ## Измерить качество поиска на учебных страницах (нужны Docker и Ollama с bge-m3)
	uv run --all-packages python services/rag/evals/run.py

dev-web: ## Запустить фронтенд с автообновлением (порт 3000)
	$(NPM) run dev

up: ## Собрать и запустить все сервисы в Docker (база берётся из .env)
	docker compose up -d --build --wait storage api auth harness rag rag-worker web

down: ## Остановить и удалить контейнеры сервисов (файлы сохранятся)
	docker compose rm --stop --force api auth harness rag rag-worker web storage

logs: ## Показывать логи всех сервисов
	docker compose logs --follow --tail 50 api auth harness rag rag-worker web storage

create-admin: ## Создать администратора (EMAIL=...), пароль спросит сам
	@test -n "$(EMAIL)" || { echo 'Expected EMAIL, e.g.: make create-admin EMAIL=me@example.com'; exit 1; }
	@$(AUTH_CLI) create-admin --email "$(EMAIL)"

grant-admin: ## Сделать администратором того, кто уже зарегистрирован (EMAIL=...)
	@test -n "$(EMAIL)" || { echo 'Expected EMAIL, e.g.: make grant-admin EMAIL=me@example.com'; exit 1; }
	@$(AUTH_CLI) grant-admin --email "$(EMAIL)"

db-up: ## Запустить Postgres и дождаться готовности
	docker compose up -d --wait postgres

db-down: ## Остановить Postgres (данные сохранятся)
	docker compose stop postgres

storage-up: ## Запустить только хранилище файлов, для make dev
	docker compose up -d --wait storage

storage-down: ## Остановить хранилище (файлы сохранятся)
	docker compose stop storage

migrate: ## Накатить все миграции всех сервисов
	@for service in $(SERVICES); do \
		echo "== $$service"; \
		uv run --package ultima-$$service alembic -c services/$$service/alembic.ini upgrade head || exit 1; \
	done

rollback: ## Откатить последнюю миграцию (SERVICE=api, STEPS=1)
	$(ALEMBIC) downgrade -$(STEPS)

migration: ## Создать миграцию по изменениям моделей (SERVICE=api, NAME="add messages")
	@test -n "$(NAME)" || { echo 'Expected NAME, e.g.: make migration NAME="add messages"'; exit 1; }
	$(ALEMBIC) revision --autogenerate -m "$(NAME)"

migration-status: ## Показать версию и список миграций (SERVICE=api)
	$(ALEMBIC) current
	$(ALEMBIC) history

format: ## Отформатировать код и исправить автоисправимое
	uv run --all-packages ruff check --fix .
	uv run --all-packages ruff format .
	$(NPM) run format

lint: ## Проверить стиль, ничего не меняя
	uv run --all-packages ruff check .
	uv run --all-packages ruff format --check .
	$(NPM) run lint

typecheck: ## Проверить типы (pyright strict и TypeScript)
	uv run --all-packages pyright
	$(NPM) run typecheck

test: ## Запустить тесты
	uv run --all-packages pytest
	$(NPM) test

check: lint typecheck test ## Все проверки разом
