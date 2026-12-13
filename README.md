# Event Ticket Booking System

A submission for the **Incubyte TDD Kata: Event Ticket Booking System**. It's a full-stack app (named *Lumen* in the UI) where customers find upcoming events, book tickets and cancel bookings, and admins manage events and seats. The backend is a FastAPI REST API on PostgreSQL; the frontend is a React single-page app styled with Tailwind CSS. Both were built test-first.

| | |
|---|---|
| Live application | https://lumen-0tc4.onrender.com (free hosting; see [Deployment](#9-deployment)) |
| Interactive API docs | https://lumen-0tc4.onrender.com/docs |
| Test report | [Test report](#5-test-report) below, plus [`docs/test-report.md`](docs/test-report.md) |
| AI chat history | [`prompts/`](prompts/) |
| Requirement checklist | [Assignment compliance checklist](#10-assignment-compliance-checklist) |

**Contents:**
1. [Project overview](#1-project-overview)
2. [Backend API: requirements and implementation](#2-backend-api-requirements-and-implementation)
3. [Frontend application: requirements and implementation](#3-frontend-application-requirements-and-implementation)
4. [Test-Driven Development](#4-test-driven-development)
5. [Test report](#5-test-report)
6. [Technical implementation](#6-technical-implementation)
7. [Set up and run locally](#7-set-up-and-run-locally)
8. [Screenshots](#8-screenshots)
9. [Deployment](#9-deployment)
10. [Assignment compliance checklist](#10-assignment-compliance-checklist)
11. [My AI Usage](#11-my-ai-usage)

---

## 1. Project overview

The kata asks for a RESTful backend with authentication, event management and ticket booking under specific business rules; a React and Tailwind SPA on top of it; a test-driven Git history; and transparency about AI use.

This implementation provides:

- **Accounts.** Registration and login with JWT authentication. Two roles exist, customer and admin. Admin accounts are created only with a command, never through registration.
- **Admin event management.** Admins create, update and delete events and add seats.
- **Browsing.** Signed-in users list upcoming events and search them by name, venue, category, date range and price range.
- **Bookings.** Customers book tickets, see their bookings, and cancel them, under every business rule in the PDF.
- **Safety under load.** Booking stays correct when many requests arrive at once: a test races 100 users for the last 5 tickets against a real database.

---

## 2. Backend API: requirements and implementation

| PDF requirement | Implementation |
|---|---|
| Technology: Node.js/TypeScript, **Python (Django/FastAPI)** or Ruby | Python 3.12+ with **FastAPI** |
| A real database, not in-memory | **PostgreSQL 16**, schema managed by Alembic migrations. Tests also run against real PostgreSQL |
| Users register and log in | `POST /api/auth/register` (signs the new user in), `POST /api/auth/login` |
| Token-based authentication (e.g. JWT) | HS256 JWT, valid for 60 minutes. API clients send `Authorization: Bearer <token>`. The browser app gets the same token in an HttpOnly cookie, and its writes also need a CSRF token ([ADR-023](docs/decisions.md)) |

### Endpoints required by the PDF

All of them exist with the paths the PDF gives. Paths shown here with `:id` are written as `{event_id}` and `{booking_id}` in the code.

| Endpoint | Access | Behaviour | Main tests (`backend/tests/`) |
|---|---|---|---|
| `POST /api/auth/register` | public | Creates a customer and signs them in. A duplicate email → `409 EMAIL_ALREADY_REGISTERED` | `api/test_register.py`, `integration/test_registration_race.py` |
| `POST /api/auth/login` | public | Wrong password and unknown email get the same `401 INVALID_CREDENTIALS` | `api/test_login.py` |
| `POST /api/events` | admin | Creates an event | `api/test_events_create.py`, `api/test_admin_guard.py` |
| `GET /api/events` | signed in | Upcoming events only, soonest first, paginated | `api/test_events_listing.py` |
| `GET /api/events/search` | signed in | Filters by `name`, `venue`, `category`, date range and price range, combined | `api/test_events_search.py` |
| `PUT /api/events/:id` | admin | Updates an upcoming event's details. Seats are changed only through add-seats ([ADR-015](docs/decisions.md)) | `api/test_events_update.py` |
| `DELETE /api/events/:id` | admin | Soft delete: the event leaves listings and can't be booked, while existing bookings are kept ([ADR-014](docs/decisions.md)) | `api/test_events_delete.py` |
| `POST /api/events/:id/book` | signed in | Body `{"tickets": 2}`; seats available drop by that amount | `api/test_book_tickets.py`, `concurrency/test_last_tickets_race.py` |
| `POST /api/events/:id/add-seats` | admin | Body `{"seats": 50}` | `api/test_events_add_seats.py`, `concurrency/test_add_seats_race.py` |
| `GET /api/bookings/me` | signed in | The caller's bookings only, optionally filtered by `?view=upcoming\|past\|cancelled` | `api/test_my_bookings.py`, `api/test_my_bookings_views.py` |
| `POST /api/bookings/:id/cancel` | the booking's owner | See the cancellation rule below | `api/test_cancel_booking.py`, `concurrency/test_cancellation_race.py` |

- **"Protected" endpoints:** the PDF lists all event and booking endpoints as protected, so they all require a signed-in user, including the event list. Without a session they answer `401`; customers calling admin endpoints get `403 ADMIN_REQUIRED`.
- **Extra endpoints**, used by the frontend and for operations:
  - `GET /api/auth/me`, `POST /api/auth/logout` and `GET /api/auth/cookie-names`
  - `GET /api/events/:id` and `GET /api/bookings/:id`
  - `GET /api/admin/events` and `GET /api/admin/summary`
  - `GET /health` and `GET /health/ready`

  Every endpoint, with real request and response examples, is described in [`docs/frontend-api-guide.md`](docs/frontend-api-guide.md) and [`docs/api-contract.md`](docs/api-contract.md).

### Event fields

The PDF's fields are: unique ID, event code, name, venue, category, date and time, ticket price and seats available. In the implementation they are:
- `id` (UUID), `code`, `name`, `venue`
- `category`: concert, conference, sports, theatre, comedy or workshop
- `starts_at` (stored with its time zone)
- `ticket_price` (`NUMERIC(10,2)`)
- `seats_available`

The implementation also stores `total_seats` and an optional `description`. See [`docs/database.md`](docs/database.md).

### Business rules

Each rule is enforced in the service layer, backed where possible by a database constraint, and covered by tests.

| PDF rule | How it is enforced | Tests |
|---|---|---|
| **Unique event code** on add and update, with a clear error | Codes are trimmed and upper-cased, so `rock-2027` and `ROCK-2027` clash, and a database `UNIQUE` index backs the rule. A duplicate gets `409 EVENT_CODE_TAKEN`. Saving an event with its own unchanged code is allowed | `api/test_events_create.py`, `api/test_events_update.py`, `integration/test_event_code_race.py` (simultaneous creates) |
| **Ticket count** is a whole number ≥ 1 and ≤ seats available; a clear error; seats unchanged | Strict integer validation: `0`, `-1`, `2.5`, `"2"`, `true`, `null`, a missing value or an extra field get `422 VALIDATION_ERROR`. More tickets than available gets `409 INSUFFICIENT_SEATS` (or `EVENT_SOLD_OUT`). The checks run under a row lock, and a `CHECK (seats_available >= 0)` constraint backs them. Tests re-read the seats to confirm they didn't change | `api/test_book_tickets.py`, `concurrency/test_last_tickets_race.py` |
| **No booking of past events** | `starts_at` is compared with the current time under the row lock, giving `409 EVENT_ALREADY_STARTED`. The clock is injected, so tests check the exact boundary: an event starting *now* can't be booked | `api/test_book_tickets.py` |
| **Booking record:** user, event, tickets, total price (price at booking × tickets), booking time, status | The `bookings` table stores `user_id`, `event_id`, `tickets`, `unit_price` (the price at booking time), `total_price` with `CHECK (total_price = unit_price * tickets)`, `created_at`, and `status` (`confirmed` or `cancelled`) with `cancelled_at`. Money is `Decimal`, never float | `integration/test_bookings_table.py`, `api/test_book_tickets.py` (a later price change doesn't alter a booking) |
| **Cancellation:** only the owner, only before the event starts, marks it cancelled, returns its tickets, never twice | Another user, admins included, gets `403 NOT_BOOKING_OWNER`. After the event starts → `409 EVENT_ALREADY_STARTED`. A second cancel → `409 BOOKING_ALREADY_CANCELLED`. The event and booking rows are locked in a fixed order, so the seats are returned exactly once | `api/test_cancel_booking.py`, `concurrency/test_cancellation_race.py` (10 simultaneous cancels of one booking: exactly 1 succeeds) |

Every error follows one format, RFC 9457 problem details (`application/problem+json`), with a stable `code` and the `request_id` (ADR-013).

---

## 3. Frontend application: requirements and implementation

| PDF requirement | Implementation | Tests (`frontend/`) |
|---|---|---|
| SPA with **HTML5, CSS3, Tailwind and React** | React 19 with TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query, React Hook Form and Zod | Built in CI |
| Registration and login forms | `/register` and `/login`. They show the server's field errors. After sign-in, the user returns to the page they were trying to reach | `src/auth/shell.test.tsx`, `e2e/customer.spec.ts` |
| A dashboard or homepage showing all upcoming events | `/events`: every upcoming event as a card with date, venue, price and seats left. Visitors who aren't signed in see a landing page with sign-in and demo-account buttons, because the PDF makes the event list a protected endpoint | `src/pages/EventsPage.test.tsx` |
| Search and filter events | Name, venue, category, date range, price range and sort, all sent to the API. The filters are kept in the URL, so a search survives a refresh | `src/pages/EventsPage.test.tsx`, `e2e/customer.spec.ts` |
| A **"Book" button** on each event to choose how many tickets; disabled when sold out or started | Each event card opens the event's page (`/events/:id`), which has the **Book** button with a ticket-count stepper (1 up to the seats available) and the exact total. The button is disabled, with the reason shown, when the event is sold out or has started, based on the server's `is_bookable` flag. A retried booking can't create a duplicate (`Idempotency-Key`). *Difference from the PDF: the Book control is on each event's page, not on the list cards.* | `src/pages/EventDetailPage.test.tsx` (sold out, started, booking states), `e2e/customer.spec.ts` |
| A **"My Bookings"** page with **Cancel** on bookings that can still be cancelled | `/bookings`, with Upcoming, Past and Cancelled tabs. **Cancel booking** appears only when the server says `can_cancel`, and asks for confirmation | `src/pages/MyBookingsPage.test.tsx`, `e2e/customer.spec.ts` |
| **Admin:** add, update and delete events, and add seats | `/admin`: sales summary, every event with seats sold and revenue, **New event**, **Edit**, **Add seats** and **Delete** (with confirmation). Customers see "Admins only" | `src/pages/AdminPage.test.tsx`, `e2e/admin.spec.ts` |
| Visually appealing, responsive, good UX | A custom "LUMEN" design: ink and ivory colours with one lime accent colour, and a generated SVG poster for each event. Loading, empty and error states are handled. It was checked in Chrome at desktop and phone widths, and one end-to-end test runs on a phone viewport | `e2e/mobile.spec.ts` |

---

## 4. Test-Driven Development

### Process

Each feature was built as a small slice on its own branch:

1. **Red:** a `test(...)` commit adds tests for the behaviour and is committed only after they were seen to fail for the expected reason. The failure count is written in the commit message, for example `RED: 4 failed, 244 passed`.
2. **Green:** a `feat(...)` or `fix(...)` commit adds the smallest implementation that makes them pass, and records the new count, for example `GREEN: 248 passed`.
3. **Refactor:** when needed, a `refactor(...)` commit changes structure only, with the suite still green.

A commit script refused to commit unless lint, type checks and the tests matched what the message claimed. Branches were merged with merge commits, never squashed, so this history stays visible in `git log`.

As of `5041ee0`, `main` has 143 non-merge commits: 49 `test`, 45 `feat`, 20 `docs`, 11 `fix`, 8 `refactor`, 4 `build`, 4 `chore` and 2 `ci`, plus 12 merge commits.

### Examples from the Git history

| Behaviour | Red | Green / refactor | What the test proved |
|---|---|---|---|
| Overselling under concurrency | `b543e50` test(bookings): prove overselling when 100 users race for 5 tickets | `78077cf` fix(bookings): lock the event row so seats can never be oversold | A minimal booking version (`3314125`) passed the functional tests. The race test then measured **100 tickets sold for 5 seats**. With `SELECT … FOR UPDATE`: 5 booked, 95 `EVENT_SOLD_OUT`, 0 left |
| Concurrent add-seats | `c825b79` test(events): specify adding seats, including concurrent additions | `1103222` feat(events): add seats to upcoming events under a row lock | With 20 admins adding 5 seats at once, the deliberately naive version lost updates (505 seats instead of 600) |
| Cancellation | `6b88f10` test(bookings): specify cancellation, including concurrent cancels | `1dec871` feat(bookings): cancel bookings under event-then-booking locks | Of 10 simultaneous cancels, exactly 1 succeeds, and the seats are returned once |
| Idempotent retries | `b66a61b` test(bookings): specify idempotent retries | `a6668ec` feat(bookings): make bookings idempotent with an optional key | 20 simultaneous requests with one key produce exactly 1 booking |
| Red → green → refactor | `f9a7f90` test(bookings): specify the booking detail for its owner | `e1616da` feat(bookings) → `5ab2172` refactor(bookings): one ownership check for viewing and cancelling | The refactor commit changes no test |
| A bug found after release | `64f905d` test(frontend): the event edit form must follow the server's DEMO- rule | `8dffc87` fix(frontend): the event edit form follows the server's DEMO- rule | The edit form blocked every edit to seeded demo events. The tests reproduced the error message first |

### Testing strategy

- **Backend tests run against real PostgreSQL 16**, never SQLite or mocks. Alembic builds the schema for every run, and the concurrency tests use real threads, connections and row locks.
  - **Unit:** passwords, tokens, settings, cookies.
  - **Integration:** constraints, migrations, races, the demo seed.
  - **API:** every endpoint, including status codes, error codes and role checks.
  - **Concurrency:** the race tests above.
- **Time** comes from an injected clock, so start-time and token-expiry boundaries are tested exactly.
- **Browser tests** (`backend/browser_tests/`) use Playwright to check, in a real Chromium, that a sibling subdomain's forged form is refused (CSRF), and that logout removes the session cookies.
- **Frontend tests:** Vitest and Testing Library render the real routes and guards, with API responses stubbed by MSW. The API client, formatting and money helpers, booking flow and the bugs found during testing were done strictly red/green. Page tests were written alongside the pages; each commit message says which approach it used.
- **End-to-end tests:** Playwright runs the production build against the real, seeded backend, with nothing mocked. They cover:
  - registration → search → booking → cancellation → sign-out → sign-in
  - sold-out events and admin access
  - admin create, duplicate code, edit, add seats and delete
  - a phone viewport

---

## 5. Test report

Results for the current code (`main` at `fbf6f16`), from two independent runs:

| Suite | Command | Local run (fresh clone, 13 Dec 2026) | GitHub Actions ([run 49003799611](https://github.com/rajmohan-14/event-booking/actions/runs/49003799611)) |
|---|---|---|---|
| Backend: unit, integration, API, concurrency | `python -m pytest --cov` | **599 passed**, coverage **98%** | **599 passed**, 98% |
| Backend lint and types | `ruff check .`, `ruff format --check .`, `mypy` | clean (mypy: no issues in 111 files) | clean |
| Backend browser tests (CSRF) | `python -m pytest browser_tests` | **4 passed** | **4 passed** |
| Frontend unit and component | `npm test` | **97 passed** (9 files) | **97 passed** |
| Frontend types, lint, build | `npm run typecheck`, `npm run lint`, `npm run build` | clean, build succeeds | clean |
| End-to-end (real backend) | `npm run test:e2e` | **5 passed** | **5 passed** |

- **What the coverage figure means:** backend statement and branch coverage, measured by pytest-cov. Frontend code coverage is **not measured**: no coverage tool is installed in the frontend.
- **Local test environment:** PostgreSQL 16.15 with `max_connections=200`, Python 3.13, and Google Chrome for the browser and end-to-end tests. The browser tests were pointed at it with `BROWSER_EXECUTABLE`; `npx playwright install chromium` itself wasn't run there. CI uses PostgreSQL `16-alpine`, Python 3.12, Node 22 and Playwright's Chromium.
- **More detail:** [`docs/test-report.md`](docs/test-report.md) has the full per-file backend coverage table and command output for commit `80b821b`, plus a section for `2db806e`. Both are earlier commits than the results above.

---

## 6. Technical implementation

### Architecture

```
backend/app/
  api/           FastAPI routers, auth dependencies, cookies, CSRF and Origin checks,
                 and serving the built frontend in production
  services/      business rules and transaction boundaries (auth, events, bookings, demo)
  repositories/  query functions, with no business rules
  models/        SQLAlchemy tables, with constraints as the last line of defence
  schemas/       Pydantic request and response models
  core/          settings, JWT, password hashing, errors, JSON logging, injected clock
backend/alembic/ database migrations
frontend/src/
  api/           typed API client, with types generated from the backend's OpenAPI document
  auth/          session state and route guards
  pages/, features/, components/   the screens, their parts and the generated event posters
```

- **Request flow:** a router validates input, then a service applies the business rules inside a transaction, then a repository runs the SQL, then the database's constraints back everything up.
- **Wiring:** dependencies such as the session, clock and token service come in through FastAPI dependency injection, which is how tests swap them.

### Key design decisions

Each is recorded with its alternatives and trade-offs in [`docs/decisions.md`](docs/decisions.md) (ADR-001 to ADR-024):

- **Pessimistic row lock for booking** (`SELECT … FOR UPDATE` on the event row), with the seat decrement and the booking insert in one transaction (ADR-005). Cancellation locks the event, then the booking, in that fixed order (ADR-006).
- **Optional `Idempotency-Key`** on booking, backed by a unique constraint (ADR-007).
- **Price snapshot and `Decimal` money** (ADR-008).
- **Synchronous SQLAlchemy 2**: correctness comes from database locks, and sync code is simpler to test (ADR-003).
- **Argon2id password hashing** via pwdlib (ADR-012).
- **The role is read from the database on every request**, never trusted from the token (ADR-020).
- **Browser sessions** in HttpOnly `__Host-` cookies with a CSRF token and an Origin check, while Bearer tokens still work for API clients (ADR-023).
- **Soft delete for events** (ADR-014). **Seats change only through book, cancel and add-seats** (ADR-015).
- **A repeatable demo seed** that resets only demo-owned data. Demo email addresses and `DEMO-` event codes are reserved, so real data can't be mistaken for demo data (ADR-024).

### Technologies

| Area | Libraries |
|---|---|
| Backend | FastAPI, SQLAlchemy 2, Alembic, psycopg 3, Pydantic 2, pydantic-settings, PyJWT, pwdlib (Argon2), Uvicorn |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query, React Hook Form, Zod, openapi-typescript |
| Tests | pytest, pytest-cov, Vitest, Testing Library, MSW, Playwright |
| Tooling | Ruff, mypy (strict), ESLint, Docker Compose (local database), GitHub Actions, Docker and Render (deployment) |

---

## 7. Set up and run locally

These commands were run on a fresh clone of `main` (13 Dec 2026). The one exception is `docker compose up -d db`, which couldn't run in the environment used; a PostgreSQL 16 on port 5433 was used in its place.

### Prerequisites

- Python 3.12 or newer
- Node.js 22 or newer
- Docker, for PostgreSQL. Your own PostgreSQL 16 on port 5433 also works, with databases `event_booking` and `event_booking_test` and user/password `postgres`/`postgres`.

### 1. Clone and start the database

```bash
git clone https://github.com/rajmohan-14/event-booking.git
cd event-booking
docker compose up -d db          # PostgreSQL 16 on localhost:5433, also creates event_booking_test
```

### 2. Backend (terminal 1)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
```

For local development over plain HTTP with the Vite dev server, set these two lines in `backend/.env`:

```
COOKIE_SECURE=false
TRUSTED_ORIGINS=http://localhost:5173
```

Then create the tables, optionally load the demo data, and start the API:

```bash
alembic upgrade head             # apply the migrations
python -m app.cli seed-demo      # optional, repeatable: demo users, events and bookings
python -m app.serve              # http://127.0.0.1:8000, API docs at http://127.0.0.1:8000/docs
```

To create an admin of your own, run `python -m app.cli create-admin`.

### 3. Frontend (terminal 2)

```bash
cd frontend
npm ci
npm run dev                      # http://localhost:5173; forwards /api to the backend
```

Open http://localhost:5173. After `seed-demo`, the home page offers two demo accounts. **These credentials are public on purpose, for evaluation only:**

| Account | Email | Password |
|---|---|---|
| Customer | `evaluator@lumen.demo` | `lumen-evaluator` |
| Admin | `admin@lumen.demo` | `lumen-admin-demo` |

### Environment variables (`backend/.env`)

| Variable | Purpose | Default in `.env.example` |
|---|---|---|
| `ENVIRONMENT` | `development` or `production`. Production refuses unsafe settings | `development` |
| `LOG_LEVEL` | Log level of the JSON logs | `INFO` |
| `DATABASE_URL` / `TEST_DATABASE_URL` | Application and test databases | `postgresql+psycopg://postgres:postgres@localhost:5433/event_booking` / `…/event_booking_test` |
| `JWT_SECRET` | HS256 key, at least 32 characters. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"` | a placeholder |
| `ACCESS_TOKEN_TTL_MINUTES` | Token and cookie lifetime | `60` |
| `COOKIE_SECURE` | HTTPS-only `__Host-` cookies. Set it to `false` only for plain-HTTP development | `true` |
| `TRUSTED_ORIGINS` | Extra origins allowed to send cookie-authenticated writes, such as the Vite dev server | empty |
| `PUBLIC_ORIGIN`, `TRUSTED_PROXIES` | Production settings: the public HTTPS origin, and which proxies' forwarded headers to trust ([`docs/deployment-security.md`](docs/deployment-security.md)) | empty |
| `FRONTEND_DIST` | A built frontend for the API to serve, as in the Docker image. Leave it empty locally | empty |

### 4. Run the tests

Run the backend tests with the database from step 1 running:

```bash
cd backend                       # with the virtual environment active
python -m pytest --cov           # unit, integration, API and concurrency tests on PostgreSQL
ruff check . && ruff format --check . && mypy
python -m playwright install chromium && python -m pytest browser_tests
```

For the frontend:

```bash
cd frontend
npm test                                          # unit and component tests
npm run typecheck && npm run lint && npm run build
npx playwright install chromium && npm run test:e2e   # needs the backend running as in step 2, after seed-demo
```

---

## 8. Screenshots

Captured in Google Chrome on 12 Dec 2026 from the running app (local backend with the demo data, plus the Vite dev server). The booking shown was made through the UI while capturing.

| | |
|---|---|
| Landing page for visitors ![Landing](docs/screenshots/01-landing.png) | Sign in ![Sign in](docs/screenshots/02-sign-in.png) |
| Upcoming events ![Event discovery](docs/screenshots/03-event-discovery.png) | Search filtered by category ![Filtered search](docs/screenshots/04-search-filtered.png) |
| Event page with the Book control ![Event detail](docs/screenshots/05-event-detail-booking.png) | Booking confirmed ![Booking confirmed](docs/screenshots/06-booking-confirmed.png) |
| My Bookings with Cancel ![My Bookings](docs/screenshots/07-my-bookings.png) | Admin dashboard ![Admin dashboard](docs/screenshots/08-admin-dashboard.png) |
| Admin: new event form ![Event form](docs/screenshots/09-admin-event-form.png) | Phone: events and an event page ![Mobile](docs/screenshots/10-mobile-discovery.png) ![Mobile detail](docs/screenshots/11-mobile-event-detail.png) |

---

## 9. Deployment

The app is live at **https://lumen-0tc4.onrender.com** on Render's free plan, an optional item in the PDF.

| | |
|---|---|
| Application | https://lumen-0tc4.onrender.com |
| Interactive API docs | https://lumen-0tc4.onrender.com/docs |
| Health check (includes the database) | https://lumen-0tc4.onrender.com/health/ready |

**How it's deployed:** see [`docs/deploy-render.md`](docs/deploy-render.md) and [`render.yaml`](render.yaml).
- **One Docker web service:** FastAPI serves the API and the built React app from the same origin, so the cookie and CSRF protections need no cross-site exceptions. Separate `onrender.com` services would count as different sites to the browser.
- **One Render PostgreSQL database.**
- **Start-up order:** migrations run before the server starts listening, then the demo data is reset.
- **Secrets:** Render generates the JWT secret; no secret is stored in the repository.

**Checked on the live site after deployment (12 Dec 2026):**
- registration and login
- HttpOnly `__Host-` session cookies, and a write without the CSRF token refused (`403`)
- search, booking and cancellation, with the seat count dropping and coming back
- My Bookings
- admin create, edit, add seats and delete
- customers refused admin access (`403`)
- direct links and page refreshes
- the shipped frontend files contain no secrets

**Free-plan limits:**
- **Cold starts:** the service sleeps when idle, and Render warns the next request can be delayed by 50 seconds or more.
- **The database expires:** the free database expires 30 days after it was created unless it's upgraded, so the live demo isn't permanent. The app can always be run locally as described above.
- **Public demo accounts:** anyone can use the demo admin. The demo data is reset when the service starts, but events created through the demo admin account aren't removed by the reset (ADR-024).

---

## 10. Assignment compliance checklist

| PDF requirement | Status | Evidence | Notes and limitations |
|---|---|---|---|
| Backend in Python/FastAPI | ✅ | `backend/` | |
| Real database, not in-memory | ✅ | PostgreSQL 16, `backend/alembic/` | |
| Register and log in | ✅ | `api/test_register.py`, `api/test_login.py` | |
| Token-based (JWT) protection | ✅ | `api/test_current_user.py`, `api/test_cookie_authentication.py`, `unit/test_tokens.py` | JWTs can't be revoked before they expire (60 min); logout clears the browser's cookies |
| All 11 endpoints listed in the PDF, with admin-only rules | ✅ | [Section 2](#endpoints-required-by-the-pdf), `api/test_admin_guard.py` | `DELETE` is a soft delete |
| Event fields | ✅ | `backend/app/models/event.py`, `integration/test_events_table.py` | |
| Rule: unique event code | ✅ | `api/test_events_create.py`, `api/test_events_update.py` | |
| Rule: ticket count, seats unchanged when refused | ✅ | `api/test_book_tickets.py` | |
| Rule: no booking of past events | ✅ | `api/test_book_tickets.py` | |
| Rule: booking record contents | ✅ | `integration/test_bookings_table.py` | |
| Rule: cancellation | ✅ | `api/test_cancel_booking.py`, `concurrency/test_cancellation_race.py` | |
| SPA with HTML5, CSS3, Tailwind, React | ✅ | `frontend/` | Also uses TypeScript |
| Registration and login forms | ✅ | `src/auth/shell.test.tsx`, `e2e/customer.spec.ts` | |
| Homepage or dashboard of upcoming events | ✅ | `/events`, `src/pages/EventsPage.test.tsx` | Requires sign-in, because the PDF lists the endpoint as protected |
| Search and filter | ✅ | `src/pages/EventsPage.test.tsx` | |
| Book button with quantity, disabled when sold out or started | ✅ | `src/pages/EventDetailPage.test.tsx`, `e2e/customer.spec.ts` | On each event's page, not on the list cards |
| My Bookings with Cancel where allowed | ✅ | `src/pages/MyBookingsPage.test.tsx` | |
| Admin UI: add, update, delete events, add seats | ✅ | `src/pages/AdminPage.test.tsx`, `e2e/admin.spec.ts` | |
| Visually appealing and responsive | ✅ | [Screenshots](#8-screenshots), `e2e/mobile.spec.ts` | A judgement for the evaluator |
| TDD with Red-Green-Refactor visible in commits | ✅ | `git log`; [Section 4](#4-test-driven-development) | Some frontend page tests were written alongside the pages, as their commit messages state |
| High coverage with meaningful tests | ✅ backend | 98% backend coverage | Frontend coverage not measured |
| Clean code, SOLID, documented | ✅ | Layered backend, strict mypy and ESLint, `docs/decisions.md` | |
| Frequent, descriptive commits | ✅ | Over 150 commits on `main` (Conventional Commits) | |
| AI co-author on AI-assisted commits, after two empty lines | ✅ | Every commit on `main` | The trailer is `Co-authored-by: Claude <noreply@anthropic.com>`, not the PDF's example address ([see below](#11-my-ai-usage)) |
| README: explanation, local setup, screenshots, My AI Usage | ✅ | This file | Reflection written by me, in [My AI Usage](#reflection) |
| Test report | ✅ | [Section 5](#5-test-report), [`docs/test-report.md`](docs/test-report.md) | |
| `prompts/` with every AI session, unedited | ⚠️ | [`prompts/`](prompts/) | The chat history covers the conversation up to 11:53 IST on 13 Dec 2026, redacted only as the PDF allows (see [`prompts/README.md`](prompts/README.md)). Later messages are not included; they cover submission housekeeping: privacy redactions, merging PRs #8 and #9, and README checklist fixes. |
| Fresh repository, first commit after receiving the assignment | ✅ | First commit: 11 Dec 2026, 00:04 IST | |
| Optional: deployed application | ✅ | https://lumen-0tc4.onrender.com | Free plan: cold starts, and the database expires 30 days after creation |
| Public repository or Git bundle | ✅ | https://github.com/rajmohan-14/event-booking | |

---

## 11. My AI Usage

### Tools

I used **Claude** (Anthropic), through the Claude app, as my AI development assistant from 10 to 13 December 2026. The chat history, up to 11:53 IST on 13 Dec 2026, is in [`prompts/`](prompts/). Every AI-assisted commit carries `Co-authored-by: Claude <noreply@anthropic.com>` after two empty lines, as the assignment requires.

### How I approached the assignment

I owned the assignment and the final submission. I started from the PDF and set the goals the work had to meet:
- every endpoint and business rule implemented exactly as specified
- a visible Red-Green-Refactor history
- tests against a real database
- an honest record of AI use

I also set two goals of my own: the booking engine had to be safe under concurrent requests, and that safety had to be proved by a test, not just claimed. Claude turned this brief into a detailed requirement analysis and plan, which I used to direct the work in small, reviewable slices.

### Decisions I made

At the main design points, Claude set out the options and their trade-offs, and I decided. The decisions and their reasoning are recorded in [`docs/decisions.md`](docs/decisions.md):

- **Account policy (ADR-020):**
  - an 8-character minimum password without composition rules
  - 60-minute access tokens
  - registration signs the user in
  - a clear `409` for a duplicate email

  I asked for an implementation that is simple, secure, testable and maintainable, with secure password hashing and strict JWT validation.
- **Booking rules (ADR-022):**
  - **No extra ticket cap,** to follow the assignment's rule exactly.
  - **An optional `Idempotency-Key`,** so that a double-click or a retry after a timeout can't create a second booking, while ordinary API requests keep working.
  - **Bookings stay valid when an admin deletes an event,** to preserve booking history and still allow cancellation before the event starts.
  - **`403 NOT_BOOKING_OWNER`** when someone tries to cancel another user's booking, as a clear authorization failure.
- **Browser authentication (ADR-023):** I asked for the trade-offs between three options before choosing: a token in `localStorage`, a token held only in memory, and an HttpOnly cookie. I chose the HttpOnly cookie with CSRF protection, keeping Bearer tokens for API clients:
  - a cookie that page scripts can't read limits what an injected script could do
  - cookies need CSRF protection in return, so writes must carry a CSRF token

  I then added requirements step by step: `__Host-` cookie names, Origin validation on login and registration, and trusting forwarded headers only from configured proxies.
- **Concurrency and consistency (ADR-005 to ADR-008):** booking and cancellation lock the event row in PostgreSQL. The seat change and the booking record are written in one transaction, and the price is stored with the booking. I required these to be tested against the real database, not mocks.
- **Demo-data safety (ADR-024):** I required the demo reset to be atomic and to touch only demo-owned records. If a real customer has booked a demo event, the reset must abort and roll back, naming the event without exposing any customer details. I also required tests proving that real data survives untouched.
- **Deployment:** I chose Render's free plan with public demo accounts. I approved one service for the frontend and the API, after reviewing why two separate `onrender.com` services would break the cookie session.

For other design points, such as event soft-delete (ADR-014), the event code rules (ADR-021) and the database choice, I accepted the proposed defaults after reviewing them.

### Technical areas I worked through

These are the areas where I made or reviewed decisions and checked the results in this project:

- **API design with FastAPI:** a layered structure of routers, services and repositories; one error format (RFC 9457) with stable error codes; and the role checked from the database on every request.
- **PostgreSQL transactions and row-level locking:** why `SELECT … FOR UPDATE` on the event row stops overselling, and why cancellation locks rows in a fixed order to avoid deadlocks.
- **Race conditions:** the test I asked for sends 100 users for the last 5 tickets at once. Against the first, lock-free version, it sold **100 tickets for 5 seats**. With the row lock, exactly 5 succeed and 95 are refused.
- **Authentication:** JWT validation and expiry, HttpOnly `__Host-` cookies, CSRF tokens tied to the session, and Origin checks.
- **Idempotent requests:** how a retried booking with the same key returns the original booking instead of creating another.
- **TDD and testing:** Red-Green-Refactor commits; integration and concurrency tests on PostgreSQL; browser tests for CSRF; and end-to-end tests against the real backend.

### How AI assisted the work

Claude was the main tool I used to carry out the work. It generated most of the code, the tests, the migrations and the documentation. It ran the test suites and the CI checks, made and pushed the commits for me, and opened the pull requests. With my approval, it created the GitHub repository and the Render Blueprint through the Claude app's built-in browser, after I signed in to those accounts myself. Throughout, the requirements, decisions and approvals were mine.

### How I reviewed and validated it

- **I directed the review.**
  - From PR #1 onwards, I required every change to go through a pull request.
  - For each one, I set the review checks: the actual diff, the business rules and edge cases, authorization, ownership and database consistency, the API documentation against real behaviour, and secrets or generated files in the repository.
  - I approved each merge only after those checks and CI had passed.
  - The first three backend slices (auth, events, bookings) were merged before I introduced this process.
- **I asked for changes when something wasn't right.**
  - The PDF's example co-author address linked my commits to an unrelated GitHub user, so I had the repository recreated with the correct attribution.
  - A review of the demo reset found that a demo event could be renamed out of the reset's reach. I had that fixed with failing tests first, before approving the merge.
  - I had the test suite type-checked as strictly as the application, with no suppressed errors.
  - I required red commits to fail on assertions, not on missing imports.
- **I validated the running system.** After deployment, I used the live application myself. The admin event form refused my edit to a demo event with a misleading error, and I reported it. The investigation showed the form blocked every edit to demo events, which led to a failing test reproducing the bug, a fix, and a re-check on the live site.
- **I kept the record honest.** Mistakes along the way are left visible in the history and corrected in later commits:
  - a commit with a lint error
  - miscounted test totals in commit messages
  - a CI failure from an undeclared dependency
  - a flaky end-to-end selector

### Reflection

This assignment helped me understand that building a working application is not just about implementing features. It is equally important to ensure that the system behaves correctly under different conditions, handles edge cases, and maintains data consistency.

One of my biggest learnings was around concurrency in ticket booking. Initially, the booking functionality worked correctly during normal testing, but it failed when multiple users tried to book the last available tickets simultaneously. This helped me understand the importance of database transactions, row-level locking, and testing real-world scenarios rather than relying only on basic functional tests.

Using Claude significantly accelerated my development process, especially when working on API implementation, test generation, database migrations, and documentation. However, I learned that AI-generated code should never be accepted without verification. I had to review implementation decisions, examine test failures, check database behaviour, and validate the application through actual usage. Identifying and fixing issues such as the demo event editing bug reinforced this lesson.

Another important learning was the value of Test-Driven Development. Following the Red-Green-Refactor approach helped me think about expected behaviour and failure conditions before implementing the actual functionality. It also made it easier to identify regressions when making changes.

If I were to approach this assignment again, I would spend more time defining the system's requirements and edge cases before implementation. I would also establish a consistent review process from the beginning and maintain complete development records throughout the project.

Overall, this assignment improved my understanding of backend engineering, database consistency, authentication, automated testing, and responsible AI-assisted development. My biggest takeaway is that AI can improve development speed, but understanding the code, making engineering decisions, and taking responsibility for the final system remain essential.
