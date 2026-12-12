# Event Ticket Booking System

A full-stack event discovery and ticket booking system built test-first for the
Incubyte TDD Kata: FastAPI + PostgreSQL backend, React + TypeScript + Tailwind frontend.

> Work in progress. Screenshots, the test report and the "My AI Usage" section are added
> as the project is completed.

## Run it locally

You need Python 3.12+, Node 22+ and Docker (for PostgreSQL), or a PostgreSQL 16 of your own.

**1. Database**

```bash
docker compose up -d db          # PostgreSQL 16 on localhost:5433
```

**2. Backend** (terminal 1)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env             # then set COOKIE_SECURE=false for plain-HTTP development
alembic upgrade head
python -m app.cli seed-demo      # demo users, events and bookings (optional, repeatable)
python -m app.serve              # http://127.0.0.1:8000, API docs at /docs
```

**3. Frontend** (terminal 2)

```bash
cd frontend
npm ci
npm run dev                      # http://localhost:5173, proxies /api to the backend
```

Open http://localhost:5173. After `seed-demo`, the home page offers two demo accounts:
`evaluator@lumen.demo` / `lumen-evaluator` (customer) and `admin@lumen.demo` /
`lumen-admin-demo` (admin).

## Tests

| What | Command |
|---|---|
| Backend (PostgreSQL) | `cd backend && python -m pytest --cov` |
| Backend lint and types | `ruff check . && ruff format --check . && mypy` |
| Backend CSRF browser tests | `cd backend && python -m playwright install chromium && python -m pytest browser_tests` |
| Frontend unit and component | `cd frontend && npm test` |
| Frontend types, lint, build | `npm run typecheck && npm run lint && npm run build` |
| End-to-end (real backend running as above) | `cd frontend && npx playwright install chromium && npm run test:e2e` |

All of them run in GitHub Actions on every pull request.

## Documentation

- Frontend integration guide: [`docs/frontend-api-guide.md`](docs/frontend-api-guide.md)
- Design decisions: [`docs/decisions.md`](docs/decisions.md)
- Database schema: [`docs/database.md`](docs/database.md)
- API contract: [`docs/api-contract.md`](docs/api-contract.md)
- Deployment security: [`docs/deployment-security.md`](docs/deployment-security.md)
