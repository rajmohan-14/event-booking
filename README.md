# Lumen: Event Ticket Booking System

A full-stack event discovery and ticket booking app, built test-first for the Incubyte TDD Kata. The backend is FastAPI on PostgreSQL; the frontend is a React, TypeScript and Tailwind single-page app.

Customers browse upcoming events, filter them, book tickets and cancel bookings. Admins create, edit and delete events, add seats and follow sales. The booking engine is built so that tickets can't be oversold under concurrent requests, and tests prove it against a real database.

![Event discovery](docs/screenshots/03-event-discovery.png)

## Live demo

The app is deployed on Render's free plan:

| What | Link |
|---|---|
| App | https://lumen-0tc4.onrender.com |
| Interactive API docs | https://lumen-0tc4.onrender.com/docs |
| Health check | https://lumen-0tc4.onrender.com/health/ready |

Sign in with the public demo accounts listed under [Run it locally](#run-it-locally), or register your own.

**Checked on the live site** after deploying on 12 Dec 2026:
- registration and login
- HttpOnly `__Host-` session cookies, and writes refused without the CSRF token
- search, booking and cancellation, with the seat count dropping and coming back
- My Bookings
- admin create, edit, add seats and delete
- direct links and page refreshes
- the shipped frontend files contain no secrets

**This free hosting isn't permanent.** After the service has been idle, Render warns that requests can be delayed by 50 seconds or more while it wakes up. The free database expires 30 days after it was created, so after that, run the app locally as described below. How the deployment works is explained in [`docs/deploy-render.md`](docs/deploy-render.md).

## Features

**Every requirement in the assessment PDF**
- Registration and login with JWT authentication.
- Event management for admins: create, update, delete and add seats.
- A list of upcoming events, plus search by name, venue, category, date range and price range.
- Booking, enforcing every business rule in the PDF:
  - the ticket count must be a whole number from 1 up to the seats available
  - past events can't be booked
  - the price is fixed at booking time
- My Bookings, and cancellation by the owner only, before the event starts and never twice.
- Unique event codes on both create and update.

**Engineering beyond the minimum**
- **Concurrency safety.** Booking locks the event row (`SELECT … FOR UPDATE`), and a database `CHECK` keeps seats from going below zero. A test sends 100 users for the last 5 tickets at the same moment and confirms that exactly 5 are sold.
- **Idempotent booking.** An optional `Idempotency-Key` header means a retried or double-clicked booking returns the original booking instead of creating a second one.
- **Browser sessions in HttpOnly `__Host-` cookies**, with a CSRF token and an Origin check. Bearer tokens still work for API clients.
- **Consistent errors.** Every error uses RFC 9457 problem details with a stable `code`, and the OpenAPI document lists the real errors for each endpoint.
- **Admin overview.** Revenue, tickets sold and seats per event, all computed in the database.
- **A repeatable demo seed** that resets only demo-owned data.
- **CI.** GitHub Actions runs lint, types, tests, browser tests and end-to-end tests on every pull request.

## Architecture

```
backend/app/
  api/           routers, auth dependencies, cookies, CSRF and Origin checks
  services/      business rules and transaction boundaries (auth, events, bookings, demo)
  repositories/  query functions, no business rules
  models/        SQLAlchemy tables with constraints: the last line of defence
  schemas/       Pydantic request and response models
  core/          settings, tokens, password hashing, errors, logging, injected clock
frontend/src/
  api/           typed client generated from the backend's OpenAPI document
  auth/          session state and route guards
  pages/         discovery, event detail and booking, My Bookings, admin
  components/    shared UI, including the generated SVG event posters
```

| Area | Choice |
|---|---|
| Backend | Python 3.12+, FastAPI, SQLAlchemy 2 (synchronous), Alembic, Pydantic 2, PyJWT, Argon2id (pwdlib) |
| Database | PostgreSQL 16 |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query, React Hook Form, Zod |
| Tests | pytest with pytest-cov, Vitest with Testing Library and MSW, Playwright |
| Tooling | Ruff, mypy (strict), ESLint, Docker Compose (local database), GitHub Actions |
| Deployment | One Docker image on Render: FastAPI serves the API and the built React app from the same origin, with a Render PostgreSQL database |

Each major decision, with the alternatives considered and the trade-offs, is recorded in [`docs/decisions.md`](docs/decisions.md) (ADR-001 to ADR-024). The schema is in [`docs/database.md`](docs/database.md).

## Run it locally

You need Python 3.12 or newer, Node 22 or newer, and Docker for PostgreSQL. A PostgreSQL 16 of your own on port 5433 works too.

**1. Database**

```bash
docker compose up -d db          # PostgreSQL 16 on localhost:5433, plus an event_booking_test database
```

**2. Backend** (terminal 1)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
```

Then edit two lines in `.env` for local development over plain HTTP with the Vite dev server:

```
COOKIE_SECURE=false
TRUSTED_ORIGINS=http://localhost:5173
```

Then:

```bash
alembic upgrade head             # create the tables
python -m app.cli seed-demo      # demo users, events and bookings (optional, repeatable)
python -m app.serve              # http://127.0.0.1:8000, interactive API docs at /docs
```

**3. Frontend** (terminal 2)

```bash
cd frontend
npm ci
npm run dev                      # http://localhost:5173, forwards /api to the backend
```

Open http://localhost:5173. After `seed-demo`, the home page has buttons for two demo accounts:

| Account | Email | Password |
|---|---|---|
| Customer | `evaluator@lumen.demo` | `lumen-evaluator` |
| Admin | `admin@lumen.demo` | `lumen-admin-demo` |

These passwords are public by design. The demo domain is reserved, so nobody can register an address there. To create your own admin, run `python -m app.cli create-admin`.

### Environment variables (`backend/.env`)

| Variable | Purpose | Default in `.env.example` |
|---|---|---|
| `ENVIRONMENT` | `development` or `production`. Production refuses unsafe settings. | `development` |
| `LOG_LEVEL` | Log level for the JSON logs | `INFO` |
| `DATABASE_URL` | Application database | `postgresql+psycopg://postgres:postgres@localhost:5433/event_booking` |
| `TEST_DATABASE_URL` | Database used by the tests | the same server, `event_booking_test` |
| `JWT_SECRET` | HS256 signing key, at least 32 characters. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"` | a placeholder |
| `ACCESS_TOKEN_TTL_MINUTES` | Token and cookie lifetime | `60` |
| `COOKIE_SECURE` | HTTPS-only `__Host-` cookies. Set to `false` only for plain-HTTP development. | `true` |
| `TRUSTED_ORIGINS` | Extra origins allowed to send cookie-authenticated writes, such as the Vite dev server | empty |
| `PUBLIC_ORIGIN` | The app's public HTTPS origin. Required in production. | empty |
| `TRUSTED_PROXIES` | Reverse proxies whose forwarded headers are believed | empty |
| `FRONTEND_DIST` | A built frontend folder for the API to serve on its own origin. Used in the Docker image; leave empty locally, where Vite serves the app | empty |

Production deployment settings are explained in [`docs/deployment-security.md`](docs/deployment-security.md).

### Migrations

The schema is managed only by Alembic (`backend/alembic/versions/`):

- `alembic upgrade head` applies all migrations.
- `alembic downgrade base` removes them.
- `alembic check` confirms the models and migrations agree.

The test suite builds its database with the same migrations.

## Tests

| What | Command |
|---|---|
| Backend tests (real PostgreSQL) | `cd backend && python -m pytest --cov` |
| Backend lint and types | `ruff check . && ruff format --check . && mypy` |
| Backend browser tests (CSRF in Chromium) | `python -m playwright install chromium && python -m pytest browser_tests` |
| Frontend unit and component tests | `cd frontend && npm test` |
| Frontend types, lint and build | `npm run typecheck && npm run lint && npm run build` |
| End-to-end tests (backend running as above, after `seed-demo`) | `npx playwright install chromium && npm run test:e2e` |

**Latest results** (GitHub Actions on `main` at `2db806e`, after the deployment changes):

| Suite | Result |
|---|---|
| Backend | 599 passed, 98% coverage |
| Backend browser tests | 4 passed |
| Frontend | 92 passed |
| End-to-end | 5 passed |

Lint, formatting, type checks and the production build are clean. Frontend code coverage isn't measured.

The full report, with commands, outputs, per-file coverage and CI links, is in [`docs/test-report.md`](docs/test-report.md).

## Screenshots

Captured from the running app (local backend with the demo seed, plus the Vite dev server) in Google Chrome on 12 Dec 2026. The booking shown was made through the UI while capturing.

| | |
|---|---|
| Landing page (signed out) ![Landing](docs/screenshots/01-landing.png) | Sign in ![Sign in](docs/screenshots/02-sign-in.png) |
| Event discovery ![Event discovery](docs/screenshots/03-event-discovery.png) | Search filtered by category ![Filtered search](docs/screenshots/04-search-filtered.png) |
| Event detail and booking panel ![Event detail](docs/screenshots/05-event-detail-booking.png) | Booking confirmed ![Booking confirmed](docs/screenshots/06-booking-confirmed.png) |
| My Bookings ![My Bookings](docs/screenshots/07-my-bookings.png) | Admin dashboard ![Admin dashboard](docs/screenshots/08-admin-dashboard.png) |
| Admin: new event form ![Event form](docs/screenshots/09-admin-event-form.png) | Phone: discovery and event detail ![Mobile](docs/screenshots/10-mobile-discovery.png) ![Mobile detail](docs/screenshots/11-mobile-event-detail.png) |

## Documentation

- [`docs/frontend-api-guide.md`](docs/frontend-api-guide.md): every endpoint, with access rules, request and response examples, error codes, and how cookies and CSRF work.
- [`docs/api-contract.md`](docs/api-contract.md): the API contract. The running server also serves `/docs` and `/openapi.json`.
- [`docs/decisions.md`](docs/decisions.md): the engineering decision log.
- [`docs/database.md`](docs/database.md): schema, constraints and indexes.
- [`docs/deploy-render.md`](docs/deploy-render.md): the Render deployment, its environment, the public demo and the free-plan limits.
- [`docs/deployment-security.md`](docs/deployment-security.md): public origin, proxies and the production checklist.
- [`docs/test-report.md`](docs/test-report.md): test results.

## Known limitations

- **JWTs can't be revoked.** Logout clears the browser's cookies, but a copied token stays valid until it expires (60 minutes). There are no refresh tokens.
- **The live demo runs on free hosting.**
  - The web service sleeps when idle, so the first request afterwards is slow while it starts up again.
  - The free PostgreSQL database expires 30 days after it was created unless it's upgraded to a paid plan.
- **The demo credentials are public and meant only for evaluation.** Anyone can use the demo admin account. The demo data is reset whenever the service starts, but a reset doesn't remove events created through the demo admin account. A real customer's booking on a demo event blocks resets until it's handled (ADR-024).
- **The app's Docker image is built only by Render.** Locally, Docker Compose runs just PostgreSQL, and the image wasn't built in the environment used during development.
- **Frontend code coverage isn't measured.**

## My AI Usage

### Tool

I used **Claude** (Anthropic) through the Claude app, in one long conversation from 10 to 13 December 2026. Its complete history is in [`prompts/`](prompts/). No other AI tool is recorded there.

### How I used it

- **Analysis and planning.** I gave Claude the assessment PDF and a detailed brief listing the stack, TDD workflow, concurrency goals and deliverables. Claude produced the requirement analysis, the architecture and the plan.
- **My decisions.** Claude set out options and trade-offs; I made the calls, and each is recorded in the decision log:
  - the account policy: password length, token lifetime, signing in on registration, and the duplicate-email response (ADR-020)
  - accepting the proposed event rules (ADR-021)
  - the booking rules: no extra ticket cap, an optional idempotency key, keeping bookings when an event is deleted, and 403 for a non-owner (ADR-022)
  - HttpOnly cookie sessions with CSRF protection instead of `localStorage` (ADR-023)
  - the demo reset's abort-and-roll-back behaviour (ADR-024)
  - the frontend design brief (LUMEN) and its refinements
- **Implementation.** Claude wrote the code, tests, migrations and documentation test-first in red/green steps. It ran every suite against a real PostgreSQL 16 in its own workspace and made the commits. Each commit carries `Co-authored-by: Claude <noreply@anthropic.com>`.
- **GitHub.** Claude also pushed the commits, opened the pull requests, and created the GitHub repository through the Claude app's built-in browser.
- **Deployment.** I chose Render, the public demo accounts and the free plan. Claude prepared the deployment test-first (PR #6). After I approved the merge and signed in to Render myself, Claude created the Blueprint in the Claude app's built-in browser and checked the live site in that browser.
- **Review.** The first three backend slices (auth, events, bookings) were merged into `main` by Claude, without pull requests, after it reported the results to me. From 11 Dec evening I asked for every change to go through a pull request (PRs #1 to #6). For each one I set the review checks: the actual diff, edge cases, ownership and reset safety, API docs against real behaviour, secrets and generated files. Claude ran those checks and reported back, and it merged each PR only after my explicit approval.

### How the output was checked

- **Red before green.** Every red commit had to fail and every green commit had to pass before it could be committed.
- **Real database tests.** The tests run against real PostgreSQL. For the booking race, concurrent cancellation, add-seats and transaction failure, the tests were first run against a deliberately naive version to show they catch the bug. One example: 100 tickets were sold for 5 seats before the row lock was added.
- **CI on every pull request.** GitHub Actions runs four jobs: backend, frontend, end-to-end and browser.
- **Mistakes found and recorded openly**, not hidden:
  - a commit with a lint error
  - wrong test counts in some commit messages
  - a CI failure from an undeclared `httpx` import
  - a flaky end-to-end selector
  - a concurrency test that assumed one particular ordering

  Each was fixed in a later commit or, for the commit-message counts, corrected in a later commit message, because pushed history was not rewritten.
- **Co-author address.** The PDF's example address (`AI@users.noreply.github.com`) turned out to belong to an unrelated GitHub user. The first repository was deleted on 11 Dec and recreated with Claude's own address, keeping the same commits and timestamps. This is in the chat history.

### Reflection

> _To be written by Raj in his own words before submission: how AI changed the workflow, what worked, what didn't, and what he would do differently._
