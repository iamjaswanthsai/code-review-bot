# AI Code Review Bot

A FastAPI service that reviews GitHub pull requests with Google Gemini:
it fetches a PR's diff via the GitHub API, parses the unified diff into
structured per-file hunks, asks Gemini to review only the added lines, and
returns categorized feedback (bug / security / performance / best practice /
style / maintainability / error handling) with severity levels. Reviews can
optionally be posted back to the PR, can be triggered automatically by a
GitHub webhook, and are recorded in SQLite for a small built-in dashboard.

## Features

- **Manual review** — `POST /api/review` with `{repo, pr_number, post_to_github}`
  fetches, analyzes, and returns a structured review; optionally posts it to GitHub.
- **Webhook review** — `POST /api/webhook` handles `pull_request` events
  (`opened`, `synchronize`) in a background task, with optional HMAC-SHA256
  signature verification when `GITHUB_WEBHOOK_SECRET` is set.
- **Diff-aware analysis** — a hand-written unified-diff parser
  (`backend/services/diff_parser.py`) tracks old/new line numbers per hunk;
  removed files, unknown-language files, and files with no additions are skipped,
  and very large diffs are truncated (`MAX_DIFF_SIZE_CHARS`, `MAX_FILES_PER_REVIEW`).
- **Structured LLM output** — Gemini is prompted for JSON comments
  (`line`, `severity`, `category`, `message`, optional `suggestion`), validated
  with Pydantic enums; malformed comments are skipped, and a summary call
  produces an overall `approve` / `request_changes` / `comment` assessment
  (with a rule-based fallback if that call fails).
- **Token / cost estimate** — token usage from per-file calls is summed and
  converted with a hard-coded approximation (~$1.25 per 1M tokens); treat it
  as an estimate, not billing data (the summary call's tokens are not counted).
- **History dashboard** — reviews are stored in SQLite (`data/reviews.db`);
  `GET /api/reviews` and `GET /api/stats` feed the vanilla HTML/CSS/JS
  dashboard served at `/`.

## Architecture

```mermaid
flowchart TD
    UI["Dashboard UI<br/>frontend/ (vanilla HTML/CSS/JS)"]
    GH["GitHub<br/>PR events + REST API"]
    GEM["Google Gemini<br/>google-generativeai"]

    subgraph API["FastAPI app (backend/main.py)"]
        WH["routers/webhook.py<br/>POST /api/review<br/>POST /api/webhook"]
        DASH["routers/dashboard.py<br/>GET /api/reviews, /api/stats"]
        CLIENT["services/github_client.py<br/>PyGithub wrapper"]
        PARSER["services/diff_parser.py<br/>unified diff → FileDiff hunks"]
        ANALYZER["services/analyzer.py<br/>per-file prompt → JSON comments<br/>+ summary / assessment"]
        DB[("models/database.py<br/>SQLite data/reviews.db")]
    end

    UI -->|"POST /api/review"| WH
    UI -->|"GET history / stats"| DASH
    GH -->|"webhook: pull_request<br/>opened / synchronize"| WH
    WH --> CLIENT
    CLIENT -->|"fetch PR info + file patches"| GH
    CLIENT --> PARSER
    PARSER --> ANALYZER
    ANALYZER -->|"generate_content"| GEM
    ANALYZER -->|"ReviewResult"| WH
    WH -->|"optional: post PR review<br/>(fallback: issue comment)"| GH
    WH -->|"save ReviewRecord"| DB
    DASH --> DB
```

## Tech stack

| Layer | Technology |
|---|---|
| API | Python 3.10+, FastAPI 0.115, Uvicorn, Pydantic 2.9 |
| LLM | Google Gemini via `google-generativeai` 0.8 (default model `gemini-1.5-pro`, configurable) |
| GitHub | PyGithub 2.3 (personal access token auth) |
| Storage | SQLite via the standard-library `sqlite3` module |
| Frontend | Vanilla HTML/CSS/JS served as static files by FastAPI |
| Tests / CI | pytest, Ruff, GitHub Actions (`.github/workflows/ci.yml`) |

## Quickstart

Prerequisites: Python 3.10+, a [Gemini API key](https://aistudio.google.com/apikey),
and a [GitHub personal access token](https://github.com/settings/tokens)
with access to the repositories you want to review (posting reviews needs
write access to those repos).

```bash
git clone https://github.com/iamjaswanthsai/code-review-bot.git
cd code-review-bot
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # set GEMINI_API_KEY and GITHUB_TOKEN
uvicorn backend.main:app --reload --port 8001
```

Then open <http://localhost:8001>, enter `owner/repo` and a PR number, and
click **Run Review**. API docs are at <http://localhost:8001/docs>;
`GET /api/health` returns `{"status": "healthy"}`.

### Configuration

Settings are read from `.env` in `backend/config.py`:

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | — (required) | Gemini API key |
| `GEMINI_MODEL` | `gemini-1.5-pro` | Gemini model name |
| `GITHUB_TOKEN` | — (required) | GitHub personal access token |
| `GITHUB_WEBHOOK_SECRET` | empty | If set, webhook signatures are verified; if empty, verification is skipped |
| `HOST` / `PORT` | `0.0.0.0` / `8001` | Server bind (used by `python -m backend.main`) |
| `MAX_FILES_PER_REVIEW` | `20` | Cap on files sent to Gemini per PR |
| `MAX_DIFF_SIZE_CHARS` | `100000` | Per-file diff truncation limit |
| `REVIEW_STYLE` | `thorough` | Present in config; not currently used by the analyzer prompts |

Note: `.env.example` also lists `GITHUB_APP_ID` / `GITHUB_PRIVATE_KEY_PATH`,
but GitHub App authentication is **not implemented** — only the token path
in `GitHubClient` exists.

### Webhook setup (optional)

Expose the server (e.g. `ngrok http 8001`), then in the target repo add a
webhook: payload URL `https://<your-host>/api/webhook`, content type
`application/json`, secret matching `GITHUB_WEBHOOK_SECRET`, events:
**Pull requests**. Set the secret — without it, signatures are not verified.

## API

| Method & path | Description |
|---|---|
| `GET /` | Dashboard UI |
| `GET /api/health` | Health check |
| `POST /api/review` | Manually review `{repo, pr_number, post_to_github}` |
| `POST /api/webhook` | GitHub `pull_request` webhook (background review + post) |
| `GET /api/reviews?limit=&offset=` | Paginated review history |
| `GET /api/stats` | Aggregate + per-repo statistics |

## Tests

Unit tests cover the pure, dependency-light parts (diff parser and Pydantic
schemas) and need no API keys or network:

```bash
pip install -r requirements.txt -r requirements-dev.txt
ruff check backend tests
pytest -q
```

CI runs the same lint + tests on Python 3.10 and 3.11 for pushes and PRs.

## Project structure

```
code-review-bot/
├── backend/
│   ├── main.py               # FastAPI app, CORS, static frontend, /api/health
│   ├── config.py             # .env-backed settings
│   ├── routers/
│   │   ├── webhook.py        # POST /api/review, POST /api/webhook
│   │   └── dashboard.py      # GET /api/reviews, GET /api/stats
│   ├── services/
│   │   ├── github_client.py  # PyGithub: fetch diffs, post reviews
│   │   ├── diff_parser.py    # Unified diff → structured hunks
│   │   └── analyzer.py       # Gemini prompts, JSON parsing, summary
│   └── models/
│       ├── schemas.py        # Pydantic models + Severity/Category enums
│       └── database.py       # SQLite review history
├── frontend/                 # Dashboard (index.html, style.css, app.js)
├── tests/                    # pytest unit tests (diff parser, schemas)
├── .github/workflows/ci.yml  # Ruff + pytest
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml            # pytest + Ruff config
├── .env.example
└── LICENSE
```

## Known limitations

Honest gaps, useful as discussion points and a roadmap:

- **No authentication** on `POST /api/review`, and CORS allows all origins —
  anyone who can reach the server can spend your Gemini/GitHub quota. Don't
  expose it publicly as-is.
- **Blocking calls in async handlers** — GitHub/Gemini calls are synchronous,
  so a review blocks the event loop; a queue/worker would be the next step.
- **Inline comment positioning** — `post_review` passes the new-file line
  number as the diff `position`, which GitHub interprets differently, so
  inline posting may fail and fall back to a summary issue comment.
- **Import-time side effects** — settings, the SQLite DB, and the Gemini
  client are initialized at import, which complicates testing the routers.
- **Older SDKs** — `google-generativeai` 0.8 and FastAPI's deprecated
  `on_event` startup hook; both have newer replacements.
- **Unused dependencies** — `httpx`, `aiosqlite`, `cryptography`, and
  `pyyaml` are pinned in `requirements.txt` but not imported by the code.
- No per-repo configuration file is read; review behaviour is controlled
  only by the environment variables above.

## License

[MIT](LICENSE) © Jaswanth Sai Rajavarapu
