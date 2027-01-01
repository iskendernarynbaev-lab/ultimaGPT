# ultimaGPT

A self-hosted AI assistant for developers that runs on your own machine and opens in the browser.
Chat with a local model for free, or connect your own Claude API key and switch models in the middle of a conversation.

![A chat with syntax-highlighted code and the model picker](docs/screenshots/chat.png)

## What it is

ultimaGPT is a learning project built the way a production system would be: small services with clear
boundaries, database migrations, strict typing and tests.

The long-term goal is a coding agent in the spirit of Claude Code. **Today it is a chat assistant with a
working agent loop**: the model can search your Confluence pages, read your project and edit its files after you
approve each change. It cannot run commands yet. See the [roadmap](#roadmap).

## Features

- **Streaming chat.** Replies appear as they are generated, can be stopped, and keep going when you open another chat.
- **File attachments.** Attach text files such as code, Markdown, CSV or logs, up to 1 MB per message. The model
  sees them in every later question of the chat, and you can download them back at any time.
- **Settings page.** Browse all your chats and files, open a file with syntax highlighting, and delete items one by one,
  by selection or all at once.
- **Several models.** Pick a model next to the send button. Each reply remembers which model wrote it.
- **Bring your own key.** The Claude key is checked with Anthropic, stored encrypted and never shown in full again.
- **Your own agents.** Give an agent a name, a color, instructions and a model, decide whether it may search your
  documents, and chat with it. [See how it looks](#agents).
- **Project files.** An agent can list, read and search the files of one project folder, and propose edits. You see
  each change as a diff and allow or decline it. [How to turn it on](#project-files-optional).
- **Tool calls.** The model's actions are visible in the conversation, with their input and result.
- **Answers from your Confluence.** Connect your account, choose spaces, and the agent searches their pages and links to
  the ones it used. Each user searches only the pages they can see.
- **Accounts.** Email and password or Google sign-in. Chats are visible only to their owner.
- **English and Russian** interface.

| Sign in | New chat |
|---|---|
| ![Login page](docs/screenshots/login.png) | ![New chat page](docs/screenshots/home.png) |

![Window for connecting an Anthropic key](docs/screenshots/connect-key.png)

## Agents

An agent is a name, a color, instructions, a model, and what it may use: your documents and project files.
A name is enough to start. The creature watches your cursor and jumps when the agent is saved.

![Creating an agent: name, color, instructions, model, document search and project files](docs/screenshots/agent-create.png)

| Your agents | Start of a chat |
|---|---|
| ![List of agents](docs/screenshots/agents.png) | ![Agent's start page](docs/screenshots/agent-home.png) |

Here an agent told to look for bugs first reviews a function, using a local Qwen3 14B:

![Code Reviewer agent finds a bug and shows a fixed version](docs/screenshots/agent-chat.png)

With access to [project files](#project-files-optional), the agent finds the code itself and proposes a fix. The file
changes only after you press **Allow**:

![An agent shows a diff and waits for the user to allow or decline it](docs/screenshots/agent-edit.png)

See [how an agent works](#how-an-agent-works) inside.

## Architecture

The browser talks to a single address. nginx serves the page and routes API requests to four services.

```mermaid
flowchart LR
    browser([Browser]) --> web["web<br/>nginx + React<br/>:3000"]
    web -->|"/api/auth, /api/users"| auth["auth<br/>accounts, tokens<br/>:8001"]
    web -->|"other /api"| api["api<br/>chats, messages, agents<br/>:8000"]
    web -->|"/api/models, /api/keys,<br/>/api/approvals, /api/workspace"| harness["harness<br/>agent, models, keys<br/>:8002"]
    web -->|"/api/sources"| rag["rag<br/>knowledge sources<br/>:8003"]
    api -->|"runs, SSE"| harness
    harness -->|search| rag
    worker["rag-worker<br/>indexing"] --> confluence
    worker & rag -->|embeddings| ollama
    rag --> confluence[Confluence Cloud]
    auth --> google[Google OAuth]
    harness --> ollama["Ollama<br/>(local)"]
    harness --> anthropic[Claude API]
    api --> s3[("SeaweedFS<br/>attached files, S3 API")]
    auth & api & harness & rag & worker --> db[("PostgreSQL<br/>one schema per service")]
```

| Service | Responsibility | Database schema |
|---|---|---|
| [`web`](services/web) | React interface, nginx as the single entry point | – |
| [`api`](services/api) | Chats, message history, agent settings, saving replies | `ultima_db` |
| [`auth`](services/auth) | Users, sign-in, access and refresh tokens | `ultima_auth` |
| [`harness`](services/harness) | Agent loop, tools, model catalog, users' provider keys | `ultima_harness` |
| [`rag`](services/rag) | Confluence connections, page index and search. A separate `rag-worker` process loads the pages | `ultima_rag` |

Services never import each other's code or read each other's tables. They communicate only over HTTP.

Attached files live in S3-compatible storage, and PostgreSQL keeps only their names, sizes and owners. Locally it is
[SeaweedFS](https://github.com/seaweedfs/seaweedfs), started by `make up`. Only `api` can reach it over the Docker
network, and users download files through `api`, which checks the owner. Deleting is reliable: if the storage is down, `api` keeps the
file in a queue and retries every minute.

### What happens when you send a message

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as api
    participant H as harness
    participant M as Model
    B->>A: question + model id
    A->>A: save files to S3 and the question to PostgreSQL, load the history
    A->>H: POST /runs (history, agent settings, user's token)
    H->>H: find the model, decrypt the user's key if needed
    loop until the model gives a final answer
        H->>M: history + available tools
        M-->>H: text or a tool call
        opt the tool changes a file
            H-->>B: diff, through api
            B->>H: allow or decline
        end
        H->>H: run the tool, add the result
    end
    H-->>A: events (SSE)
    A-->>B: the same events as they arrive
    A->>A: save the reply
```

If the browser disconnects, `api` stops the run and saves the part of the reply it has received.

### How an agent works

```mermaid
flowchart LR
    settings[("Agent settings<br/>in api")] -->|"sent with every run"| build
    subgraph harness
        build["Build the system prompt<br/>and the tool list"] --> model["Ask the model"]
        model -->|"tool call"| tools["Check the input,<br/>run the tools"]
        tools -->|"result or error"| model
    end
    tools <-->|"before a change:<br/>allow or decline"| user([You])
    model -->|"no more tool calls"| answer([Final answer])
```

1. **Settings live in `api`.** They are read again for every question, so an edit also applies to old chats.
   `harness` stores no agents.
2. **The prompt is built from parts:** the agent's name, common rules, and the user's instructions.
3. **Only allowed tools are offered.** Without document search, the model does not receive `search_documents` at all.
   The same goes for project files.
4. **The loop** calls the model, runs the tools it asks for, and adds their results, until the model answers.
   Several tools in one step run at the same time.
5. **Changes wait for you.** Each tool declares the permissions it needs. Reading runs at once, but before writing the
   run pauses, shows a diff and continues when you answer. No answer in 5 minutes means no.
6. **Limits keep a run under control:** 20 model calls per run by default and 30 seconds per tool. A failed tool does not stop the
   run: the model sees the error and can try something else.

The tools for project files are `list_files`, `read_file`, `search_files`, `edit_file` and `create_file`. An agent can
edit only a file it has read in the same run and that has not changed since.

Deleting an agent keeps its chats, and the usual assistant answers in them from then on.

The code is short: the loop is in [`agent/runner.py`](services/harness/src/ultima_harness/agent/runner.py), the prompt in
[`agent/prompts.py`](services/harness/src/ultima_harness/agent/prompts.py), and the tools in
[`tools/`](services/harness/src/ultima_harness/tools).

### Document search (RAG)

1. `rag-worker` takes a selected space from a queue in PostgreSQL (`FOR UPDATE SKIP LOCKED`) every 15 minutes or on request.
2. It reads only pages whose version changed and removes pages that were deleted or closed to the user.
3. A page is split by headings into chunks of up to 1,600 characters. Each chunk keeps the page title and headings.
4. `bge-m3` turns chunks into vectors, stored with pgvector next to a full-text index.
5. The agent calls `search_documents`. `rag` searches by meaning and by words, then merges both rankings.

`make eval-rag` measures the search on a small made-up wiki with 50 questions. Share of questions whose answer was
among the 6 chunks given to the model:

| Search | Ordinary questions | Exact names and codes |
|---|---|---|
| By words | 89% | 100% |
| By meaning | 100% | 92% |
| **Both, words weighted 0.3** | **100%** | **100%** |

The wiki has only 13 short pages, and the weight was chosen on the same questions, so expect lower numbers on real data.

### Inside a service

Python services share one layout, and dependencies point in one direction:

```
routers/       HTTP: parse the request, shape the response
   ↓
services/      use cases and transactions
   ↓
repositories/  database queries
   ↓
models/        tables
```

In `harness` the agent loop knows only the interface in
[`llm/base.py`](services/harness/src/ultima_harness/llm/base.py). Each provider is an adapter behind it, so the
loop does not change when a new one is added.

### Security

- Passwords are hashed with Argon2id. Refresh tokens are single-use and stored only as hashes.
- Access tokens are signed by `auth` with a private key. `api`, `harness` and `rag` verify them with the public key,
  without calling `auth`.
- Provider keys are encrypted with AES-256-GCM and bound to their owner. They go from the browser straight to
  `harness`, so `api` never sees them.
- Project files are available only to agents of administrators, because anyone can register. Tools cannot leave the
  project folder, and skip `.env`, keys and `.git`. These checks are done by code, not by the prompt.
- Model output is treated as untrusted: it is rendered as Markdown without raw HTML or external images.

## Tech stack

**Backend:** Python 3.13, FastAPI, SQLAlchemy 2 (async), PostgreSQL 16+, SeaweedFS (S3), Alembic, uv<br>
**Frontend:** React 19, TypeScript, Vite, nginx<br>
**Quality:** Ruff, pyright (strict), pytest with Testcontainers, Biome, Vitest

## Run it locally

Everything runs in Docker on your computer, and only Ollama runs outside it. These steps are tested on macOS. On Linux
use Docker Desktop: the containers reach the database and Ollama at `host.docker.internal`, which a plain Docker Engine
does not provide.

**1. Install the tools.**

| Tool | What for |
|---|---|
| [Docker Desktop](https://docs.docker.com/get-started/get-docker/) or Colima | Runs the services and the database |
| [uv](https://docs.astral.sh/uv/) | Installs Python 3.13 and the dependencies, runs migrations |
| [Node.js](https://nodejs.org) 24+ | Frontend dependencies |
| git and make | On macOS: `xcode-select --install` |
| [Ollama](https://ollama.com) | The local model. Not needed if you will only use Claude |

**2. Get the code.** With Colima, keep it inside your home folder: by default Colima does not see other folders.

```bash
git clone https://github.com/iskendernarynbaev-lab/ultimaGPT.git
cd ultimaGPT
```

**3. Prepare a local model** (skip this if you will only use Claude). This creates the model the catalog expects, Qwen3
14B with a 32K context window. The download is about 9 GB, and the model needs more than 10 GB of free memory.

```bash
ollama pull qwen3:14b
printf 'FROM qwen3:14b\nPARAMETER num_ctx 32768\n' > Modelfile
ollama create qwen3-14b-32k -f Modelfile
rm Modelfile
```

**4. Start the project.** Docker must be running.

```bash
make setup     # dependencies, .env and secret keys
make db-up     # PostgreSQL in Docker
make migrate   # create the tables
make up        # build and start all services
```

Nothing has to be filled in by hand: `make setup` creates a working `.env`.

**5. Open <http://localhost:3000>**, create an account and send a message. The first answer of a local model is slow,
because Ollama loads it into memory.

To use a PostgreSQL server you already have, put its settings in `.env` and skip `make db-up`. It needs the
[pgvector](https://github.com/pgvector/pgvector#installation) extension.

> [!IMPORTANT]
> `make setup` creates two master keys in `.secrets/`: `harness_master.key` encrypts users' provider keys and
> `rag_master.key` encrypts Confluence tokens. If you lose them, keys must be entered and Confluence connected again. Neither `.secrets/` nor `.env` is committed to git.

### Stop, start again, update

| What you want | Commands |
|---|---|
| Stop, keeping the data | `make down`, then `make db-down` |
| Start again | `make db-up`, then `make up` |
| Apply a change in `.env` | `make up` |
| Update to the latest version | `git pull`, then `make setup`, `make migrate` and `make up` |

### If something does not work

Start with `docker compose ps`: every service except `rag-worker` should be `healthy`. Then look at `make logs`.

| Problem | What to do |
|---|---|
| `bind source path does not exist` | Run `make setup`. With Colima, move the project into your home folder |
| `port is already allocated` | Another program uses one of the ports 3000, 8000–8003, 8333 or 5433. Stop it. Only the database port can be changed, with `POSTGRES_PORT` in `.env` |
| A service cannot connect to the database | Run `make db-up`, or check the `POSTGRES_*` values in `.env` |
| `relation ... does not exist` in the logs | Run `make migrate` |
| The local model does not answer | Check that Ollama is running and `ollama list` shows `qwen3-14b-32k` |

## Optional setup

### Models

Models are listed in [`models.toml`](services/harness/src/ultima_harness/models.toml):

- **Qwen3 14B** runs through Ollama and needs no key. To use another server with a Chat Completions API,
  set `OPENAI_BASE_URL` (for `make dev`) or `DOCKER_OPENAI_BASE_URL` (for `make up`) in `.env`.
  The model must support tool calling.
- **Claude Opus 5.6** needs your own key from the [Claude Console](https://platform.claude.com/settings/keys).
  Choose it in the model picker and paste the key there.

### Google sign-in (optional)

The button stays hidden until this is configured.

1. In the [Google Cloud Console](https://console.cloud.google.com/auth/clients), create a project and fill in the
   consent screen (Audience: External). Until the app is published, only accounts listed under Test users can sign in.
2. Create a client of type Web application with these redirect URIs:
   `http://localhost:3000/auth/google` and `http://127.0.0.1:3000/auth/google`.
3. Put the values in `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, then run `make up`.

### Confluence (optional)

Search needs an embedding model: `ollama pull bge-m3` (1.2 GB).

Works with Confluence Cloud. Register one app for the whole server; every user then connects their own account.

1. In the [Atlassian developer console](https://developer.atlassian.com/console/myapps/), create an OAuth 2.0 integration.
2. Under **Permissions**, add the Confluence API with the granular scopes `read:space:confluence` and
   `read:page:confluence`.
3. Under **Authorization**, set the callback URL to `http://localhost:3000/connect/confluence`, and always open
   ultimaGPT at `localhost`, not `127.0.0.1`.
4. Put the values from **Settings** in `.env` as `ATLASSIAN_CLIENT_ID` and `ATLASSIAN_CLIENT_SECRET`, then run
   `make setup`, `make migrate` and `make up`.
5. In ultimaGPT, open the account menu → Sources → Connect.

A new app works only for its owner. To let other people connect, turn on sharing under **Distribution**.

Atlassian cannot limit access to chosen spaces: the token can read everything the user can. It is stored encrypted,
only `rag` can use it, and `rag` reads only the selected spaces. Disconnecting deletes the token and all loaded pages.

Pages and vectors stay on your server. If Claude answers, the passages found are sent to Anthropic with the question.

### Project files (optional)

1. Set the full path to one folder in `.env`: `HARNESS_WORKSPACE_DIR=/Users/me/projects/my-app`.
2. Make your account an administrator, then log out and log in again: `make grant-admin EMAIL=me@example.com`.
3. Run `make up`, open an agent and choose **Read only** or **Read and edit** under **Project files**.

The contents of the files an agent reads are sent to its model. With Claude they leave your computer, with a local model
they do not. Keep the project under git, so that any change is easy to undo.

The size of a conversation is not limited yet. A local model with a 32K context window handles a few large files per
question. Beyond that Ollama silently drops the oldest part, so ask about a specific folder in a big project.

## Development

Run each service in its own terminal, with automatic reload. `api` also needs the file storage: `make storage-up`.

```bash
make dev                   # api, port 8000
make dev SERVICE=auth      # port 8001
make dev SERVICE=harness   # port 8002
make dev SERVICE=rag       # port 8003
make dev-worker            # loads Confluence pages
make dev-web               # port 3000
```

| Command | What it does |
|---|---|
| `make check` | Linters, type checks and all tests (Docker must be running) |
| `make eval-rag` | Measure search quality (needs Docker and Ollama with `bge-m3`) |
| `make format` | Format the code |
| `make logs` / `make down` | Show logs / stop the services (files are kept) |
| `make migration SERVICE=api NAME="..."` | Create a migration from model changes |
| `make rollback SERVICE=api` | Undo the last migration; this can delete data |
| `make create-admin EMAIL=...` | Create an administrator |
| `make grant-admin EMAIL=...` | Make a registered user an administrator |

`make help` lists everything. Interactive API docs are at `/docs` on ports 8000 to 8003.

```
services/
├── api/       chats, messages and agents
├── auth/      accounts and tokens
├── harness/   agent, tools and model providers
├── rag/       Confluence pages: loading and search
└── web/       browser interface
compose.yaml   all services in Docker
Dockerfile     one image recipe for the Python services
Makefile       all commands
CLAUDE.md      development rules
```

Code comments and development rules are written in Russian.

## Roadmap

- [x] Agent loop with tools and interchangeable model providers
- [x] Web interface, accounts, model choice and personal keys
- [x] Custom agents with their own instructions and model
- [ ] Groups of agents that share a task
- [x] Read a project: list files, open them, search the code
- [x] Edit files, with a diff to approve before anything changes
- [ ] Run commands and tests in an isolated environment
- [ ] Stay within the context window: count tokens, drop old tool results, compact the history
- [ ] Long tasks: planning, project memory
- [x] Search in Confluence pages (RAG)
- [ ] MCP servers
