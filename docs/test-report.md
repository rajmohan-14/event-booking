# Test report

Every number below was copied from a real run. Local runs and GitHub Actions runs are reported separately.

- **Code under test:** commit `80b821b`, the head of `feat/frontend` (PR #4). The `docs/submission` branch adds documentation, screenshots and chat history only, so the application code is identical.
- **Local runs:** 12 Dec 2026, 16:09–16:13 IST, in Claude's cloud workspace. PostgreSQL 16.15 (`max_connections=200`), Python 3.13.18, Google Chrome 158.
- **CI runs:** GitHub Actions on PR #4, run [48955809291](https://github.com/rajmohan-14/event-booking/actions/runs/48955809291), 12 Dec 2026, 14:36–14:38 IST. PostgreSQL `postgres:16-alpine`, Playwright's own Chromium.

## After the deployment changes (`main` at `2db806e`)

PR #6 added the Render deployment: the API serves the built app, Render's database URL is accepted, and a Dockerfile, start script and Blueprint were added. It also added 34 backend tests.

**GitHub Actions** on `main` at `2db806e`, run [48997840695](https://github.com/rajmohan-14/event-booking/actions/runs/48997840695):

| Job | Result |
|---|---|
| Backend (lint, types, tests) | success: 599 passed, 98% coverage, `mypy` clean on 111 files |
| Browser (CSRF in Chromium) | success: 4 passed |
| Frontend (types, lint, tests, build) | success: 92 passed |
| End-to-end (real backend, Chromium) | success: 5 passed |

**Run locally** on the PR's head `1c1e7b3`, which has the same code as `2db806e`:
- 599 backend tests passed.
- The 5 end-to-end tests passed against the single-origin build, with the installed backend serving the production frontend and using `__Host-` cookies.

**Not run locally:** a Docker build of the image. The development environment could not download base images from Docker Hub, so Render built the image for the first time when it deployed.

The sections below are the detailed report for `80b821b`, before the deployment changes.

## Summary

| Suite | What it covers | Local | GitHub CI |
|---|---|---|---|
| Backend (pytest, real PostgreSQL) | API, business rules, database constraints, migrations, concurrency | **565 passed**, 98% coverage | **565 passed**, 98% coverage |
| Backend lint and types | `ruff check`, `ruff format --check`, `mypy` (strict, app and tests) | clean | clean |
| Backend browser tests (Playwright) | CSRF and `__Host-` cookies in a real browser | **4 passed** | **4 passed** |
| Frontend unit and component (Vitest) | API client, helpers, pages, route guards | **92 passed** (9 files) | **92 passed** (9 files) |
| Frontend types, lint, build | `tsc -b`, ESLint, `vite build` | clean, build succeeds | clean, build succeeds |
| End-to-end (Playwright, real backend, no mocks) | customer, admin and phone journeys | **5 passed** | **5 passed** |

**Not measured:** frontend code coverage. The project has no Vitest coverage provider installed, so no frontend coverage figure is claimed.

## Backend

Command, run from `backend/`:

```
$ python -m pytest -p no:cacheprovider --cov
======================= 565 passed in 128.60s (0:02:08) ========================
```

In CI the same suite took 77.44 s.

The suite runs against a real PostgreSQL database (`event_booking_test`). Alembic builds the schema on every run, and there is no SQLite and no database mocking.

| Folder | Tests | Kind |
|---|---|---|
| `tests/api` | 450 | HTTP requests through the FastAPI app |
| `tests/integration` | 47 | Database constraints, migrations, demo seed, registration and event-code races |
| `tests/unit` | 60 | Passwords, tokens, settings, logging, cookies, server entry point |
| `tests/concurrency` | 8 | Real threads and real row locks: 100 users race for the last 5 tickets, concurrent cancels, idempotent retries, concurrent add-seats |

Lint and types:

```
$ ruff check .            → All checks passed!
$ ruff format --check .   → 112 files already formatted
$ mypy                    → Success: no issues found in 108 source files
```

### Coverage (pytest-cov, statements and branches)

```
Name                              Stmts   Miss Branch BrPart  Cover   Missing
app/api/admin.py                     15      0      0      0   100%
app/api/auth.py                      29      0      0      0   100%
app/api/bookings.py                  30      0      2      0   100%
app/api/cookies.py                   21      0      2      0   100%
app/api/csrf_protection.py           40      0     14      0   100%
app/api/deps.py                      69      0     12      0   100%
app/api/docs.py                      37      0      8      1    98%   62->60
app/api/events.py                    37      0      0      0   100%
app/api/health.py                    20      0      0      0   100%
app/api/origins.py                    9      0      2      0   100%
app/api/sign_in_origin.py            11      0      2      0   100%
app/cli.py                           82      3     16      3    94%   106, 119, 138
app/core/clock.py                    16      1      2      1    89%   28
app/core/config.py                   93      0     24      0   100%
app/core/csrf.py                      7      0      0      0   100%
app/core/demo.py                      7      0      0      0   100%
app/core/errors.py                   60      0      4      0   100%
app/core/logging.py                  19      0      2      0   100%
app/core/passwords.py                17      0      0      0   100%
app/core/request_context.py          52      0     14      0   100%
app/core/tokens.py                   34      0      2      0   100%
app/db/base.py                        5      0      0      0   100%
app/db/errors.py                      5      0      0      0   100%
app/db/session.py                    13      0      0      0   100%
app/main.py                          54      0      4      1    98%   84->93
app/models/booking.py                29      0      0      0   100%
app/models/event.py                  38      0      0      0   100%
app/models/user.py                   22      0      0      0   100%
app/repositories/bookings.py         34      0      8      0   100%
app/repositories/events.py           67      0     14      0   100%
app/repositories/stats.py            20      0      0      0   100%
app/repositories/users.py             8      0      0      0   100%
app/schemas/admin.py                 15      0      0      0   100%
app/schemas/auth.py                  47      0      0      0   100%
app/schemas/bookings.py              30      0      0      0   100%
app/schemas/common.py                18      0      0      0   100%
app/schemas/events.py                78      0      0      0   100%
app/serve.py                         13      1      2      1    87%   35
app/services/auth_service.py         60      1     10      1    97%   101
app/services/booking_service.py     113      4     32      1    95%   140-143
app/services/demo_service.py        110      3     18      3    95%   452, 454, 472
app/services/event_service.py       128      1     26      1    99%   215
TOTAL                              1616     14    220     13    98%
```

Empty `__init__.py` files (0 statements, 100%) are left out of the table above.

### Backend browser tests

Command, run from `backend/`:

```
$ python -m pytest browser_tests
============================== 4 passed in 8.27s ===============================
```

The local run used Google Chrome 158 (`BROWSER_EXECUTABLE=/usr/bin/google-chrome`); CI used Playwright's Chromium. The four tests are:

- a sibling subdomain's forged form is refused with `403 CSRF_FAILED`, and the booking stays confirmed
- an unrelated site's request carries no cookie
- the app's own page can cancel a booking
- logout really removes both `__Host-` cookies

## Frontend

Commands, run from `frontend/`:

```
$ npm run typecheck   → ok
$ npm run lint        → ok
$ npx vitest run
 Test Files  9 passed (9)
      Tests  92 passed (92)
$ npm run build       → built (276 modules)
```

The 9 test files are:

- `src/api/client.test.ts`
- `src/auth/shell.test.tsx`
- `src/lib/format.test.ts`
- `src/lib/money.test.ts`
- `src/lib/redirect.test.ts`
- `src/pages/AdminPage.test.tsx`
- `src/pages/EventDetailPage.test.tsx`
- `src/pages/EventsPage.test.tsx`
- `src/pages/MyBookingsPage.test.tsx`

The page tests render the real routes and guards, with API responses stubbed by MSW using the shapes documented in `docs/frontend-api-guide.md`.

## End-to-end

These run against the real, migrated and seeded backend (`python -m app.serve`) and the production frontend build served by `vite preview`. Nothing is mocked.

Command, run from `frontend/`:

```
$ npm run test:e2e
  ✓  1 [desktop] › e2e/admin.spec.ts:4:1 › an admin creates, edits, adds seats to and deletes an event (3.2s)
  ✓  2 [desktop] › e2e/customer.spec.ts:4:1 › a visitor registers, finds an event, books, sees and cancels the booking, and signs out (2.3s)
  ✓  3 [desktop] › e2e/customer.spec.ts:48:1 › a sold-out event cannot be booked, and customers cannot open the admin area (1.3s)
  ✓  4 [desktop] › e2e/mobile.spec.ts:4:1 › on a phone, a customer can find an event and reach the Book button (1.1s)
  ✓  5 [mobile] › e2e/mobile.spec.ts:4:1 › on a phone, a customer can find an event and reach the Book button (1.0s)
  5 passed (15.3s)
```

In CI the same 5 passed in 9.4 s.

## GitHub Actions jobs on `80b821b`

| Job | Result | Duration |
|---|---|---|
| [Backend (lint, types, tests)](https://github.com/rajmohan-14/event-booking/actions/runs/48955809291/job/150573402677) | success | 2 min 6 s |
| [Frontend (types, lint, tests, build)](https://github.com/rajmohan-14/event-booking/actions/runs/48955809291/job/150573402548) | success | 21 s |
| [End-to-end (real backend, Chromium)](https://github.com/rajmohan-14/event-booking/actions/runs/48955809291/job/150573402616) | success | 59 s |
| [Browser (CSRF in Chromium)](https://github.com/rajmohan-14/event-booking/actions/runs/48955809291/job/150573402337) | success | 55 s |

The earlier run on `399fbf5` failed in the end-to-end job. A test looked for a link containing "Sign in" and matched two links. Commit `80b821b` made that check exact; the app itself was not changed.
