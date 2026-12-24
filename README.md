# ultimaGPT

Локальный AI-ассистент для разработки, работающий на localhost.

Нужны [uv](https://docs.astral.sh/uv/), Docker и make.

```bash
make setup     # зависимости, .env и ключи для токенов
make db-up     # Postgres в Docker
make migrate   # таблицы
make dev                 # API на порту 8000
make dev SERVICE=auth    # авторизация на порту 8001, в другом терминале
make dev SERVICE=harness # агент на порту 8002, в третьем терминале
```

Все эндпоинты API, кроме `/health`, требуют access-токен: получи его через `POST /auth/login` на порту 8001.

Чтобы поговорить с агентом, запусти все три сервиса, создай диалог через `POST /conversations` и отправь
сообщение в `POST /conversations/{id}/messages`. Ответ приходит потоком и сохраняется в базе.

По умолчанию агент работает с Claude, ему нужен доступ к Claude API:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Ключ `ANTHROPIC_API_KEY` можно записать в `.env`.

Другую модель выбирают в `.env`. Подходит любой сервер с Chat Completions API, например локальная Ollama:

```
HARNESS_PROVIDER=openai_compatible
HARNESS_MODEL=qwen3-14b-32k
OPENAI_BASE_URL=http://127.0.0.1:11434/v1
```

Модель должна уметь вызывать инструменты. Для платных сервисов добавь `OPENAI_API_KEY`.

Первый администратор: `make create-admin EMAIL=me@example.com`.

- Проверка состояния: http://127.0.0.1:8000/health
- Документация: http://127.0.0.1:8000/docs и http://127.0.0.1:8001/docs

Откатить последнюю миграцию: `make rollback`, несколько: `make rollback STEPS=2`, для авторизации: `make rollback SERVICE=auth`. Откат удаляет таблицы вместе с данными.

Другой порт: `make dev PORT=9000`. Все команды: `make help`. Правила разработки: [CLAUDE.md](CLAUDE.md).
