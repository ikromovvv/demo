# DemoLens

[Windows home PC setup and Super Montage](docs/HOME_PC.md)

Production plan: [TZ audit and release checklist](docs/PRODUCTION_PLAN.md) · [Agent workflow](AGENTS.md)

**Analyze. Relive. Improve.** — CS2 demo analysis, highlights & AI coaching.

Full requirements: [docs/PROJECT_REQUIREMENTS.md](docs/PROJECT_REQUIREMENTS.md) · Brand: [docs/BRAND_GUIDELINES.md](docs/BRAND_GUIDELINES.md) · Roadmap status: [docs/ROADMAP.md](docs/ROADMAP.md) · **What is done and what is next: [docs/STATUS_AND_NEXT.md](docs/STATUS_AND_NEXT.md)** (in Uzbek)

## Repository layout (spec §18, only what exists today)

```text
demolens/
├── apps/web/                 # Next.js + TypeScript + Tailwind (design direction C+D)
├── services/
│   ├── parser-worker/        # Phase 0: demoparser2 wrapper, metrics, highlights, benchmark
│   ├── core-api/             # Django REST Framework core (accounts, matches, aigw = AI gateway)
│   └── render-agent/         # Desktop agent: links to an account, imports FACEIT demos, records clips (CS2 + HLAE)
├── packages/
│   ├── design-system/        # Design tokens (JSON + CSS variables)
│   ├── sdk-python/           # Developer API client + webhook signature check
│   └── sdk-js/               # Same for JavaScript
├── scripts/                  # extract_radars.py (reads your local CS2 install; images are git-ignored)
├── infra/docker/             # Docker Compose for Postgres/Redis/MinIO (local dev)
├── brand/                    # Logos, colors, UI concepts
└── docs/                     # Requirements, metrics formulas, Phase 0 report
```

The mobile app lives in `apps/mobile` (Expo).

## Quick start

```powershell
# Parser worker (Phase 0)
cd services/parser-worker
python -m venv .venv; .venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\python -m pytest
.venv\Scripts\python -m demolens_parser parse path\to\match.dem --out result.json

# Postgres + Redis for local dev (Docker Desktop must be running)
docker compose -f infra/docker/docker-compose.yml up -d postgres redis

# Core API (Phase 1). Copy .env.example to .env and set DATABASE_URL / REDIS_URL
# (without them it falls back to SQLite + in-memory cache).
cd services/core-api
python -m venv .venv; .venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python manage.py migrate; .venv\Scripts\python manage.py runserver
.venv\Scripts\python manage.py createsuperuser   # admin panel: http://localhost:8000/admin/

# Web (C+D design)
cd apps/web
npm install; npm run dev    # https://localhost:3000 (FACEIT sign-in requires https; first run creates a local certificate)
```

## Operations

- Liveness `GET /api/v1/health`, readiness `GET /api/v1/ready` (DB + cache; 503 when degraded).
- Every response has `X-Request-ID`; the same id is in the API logs and the demo-parsing task logs.
- `LOG_FORMAT=json` for structured logs (default when `DJANGO_DEBUG=0`). Optional `SENTRY_DSN` (needs `sentry-sdk`).
- CI: `.github/workflows/ci.yml` runs parser tests, API tests on PostgreSQL + Redis, web typecheck + build, mobile typecheck + tests, SDK and render-agent tests.

## Non-negotiables (spec §1.1)

- Never collect Steam passwords or session cookies.
- Steam OpenID ≠ Game Coordinator access ≠ demo retrieval.
- Parser extracts events; it does not make MP4s or 3D replays.
- Metrics that can't be computed reliably are marked **unavailable**, never guessed.
