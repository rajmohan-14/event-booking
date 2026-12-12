# Engineering Decision Log

Each entry records what was decided, why, what else was considered, the trade-offs accepted,
and how the decision could fail. Entries are added as the project is built.

---

## ADR-001: FastAPI for the backend

- **Decision:** Python + FastAPI.
- **Why:** Pydantic validation at the edge, dependency injection built into the framework
  (`Depends`) that tests can override, and OpenAPI docs generated from the same type hints
  that validate requests, so the docs cannot drift from the code.
- **Alternatives:** Django + DRF (batteries included, but the ORM and admin are more than
  this API needs and its DI story is weaker); NestJS (comparable structure, different
  language).
- **Trade-offs:** FastAPI is a thin framework; structure (layers, error handling,
  transactions) is our responsibility rather than the framework's.

## ADR-002: PostgreSQL instead of MongoDB

- **Decision:** PostgreSQL 16.
- **Why:** The core problem is a multi-row invariant: a seat count and a booking must change
  together or not at all. That calls for ACID transactions, row-level locks, foreign keys and
  `CHECK` constraints, which are PostgreSQL's home ground. The data is naturally relational
  (users → bookings ← events).
- **Alternatives:** MongoDB has multi-document transactions, but constraints such as
  "seats never negative" or "total = unit price × tickets" would live only in application
  code. SQLite has no `SELECT … FOR UPDATE` and serialises all writers.
- **Trade-offs:** Schema migrations are required for every change (handled by Alembic).

## ADR-003: Synchronous SQLAlchemy 2.x, not async

- **Decision:** Sync SQLAlchemy sessions with psycopg 3; FastAPI runs sync endpoints in its
  thread pool.
- **Why:** Booking correctness comes from database locks, not from the event loop. Sync code
  is simpler to reason about, debug and test; the 100-thread concurrency test is plain
  `threading`. At the load this system targets, the thread pool is not a bottleneck.
- **Alternatives:** `AsyncSession` + asyncpg: higher concurrency per process, but more
  complex session lifecycles, async test fixtures and easy-to-miss lazy-loading errors.
- **Trade-offs:** Each in-flight request holds a worker thread. Scaling is done with more
  worker processes; the database connection pool is the real limit either way.
- **Failure scenario:** Long-running requests exhaust the thread pool (default 40). Mitigated
  by keeping transactions short and bounded by `page_size` limits.

## ADR-004: Layered structure — routers, services, repositories, models

- **Decision:** Routers handle HTTP (parsing, auth dependencies, status codes); services own
  business rules **and transaction boundaries**; repositories hold queries; models declare
  tables and constraints.
- **Why:** The booking rules must be testable without HTTP and must not be scattered across
  route functions. Putting the transaction in the service means one place decides what is
  atomic.
- **Alternatives:** Fat route handlers (fast to write, hard to test and reuse); a generic
  `BaseRepository[T]` with interfaces for everything (abstraction with no second
  implementation to justify it).
- **Trade-offs:** More files than a minimal app. Repositories are deliberately thin
  functions, not a framework.

## ADR-005: Pessimistic row lock for booking

- **Decision:** Inside one transaction: `SELECT … FROM events WHERE id = :id FOR UPDATE`,
  validate, decrement `seats_available`, insert the booking, commit.
- **Why:** Concurrent bookings for the same event queue on that event's row, so the second
  booker always sees the first booker's decrement. Bookings for different events do not
  block each other. The check-then-write is atomic, and specific errors (sold out vs.
  started vs. too many tickets) are easy to produce.
- **Defence in depth:** `CHECK (seats_available >= 0)` makes overselling impossible even if
  a future code path forgets the lock: the transaction fails instead of corrupting data.
- **Alternatives:**
  - *Conditional update* `UPDATE … SET seats = seats - :n WHERE id = :id AND seats >= :n
    RETURNING …`: equally safe and one round trip shorter, but a zero-row result needs a
    second query to explain *why* it failed.
  - *Optimistic locking* (version column): no locks held, but under contention for the
    last seats most requests fail and must retry, which is exactly the hot-event case.
  - *`SERIALIZABLE` isolation*: correct, but turns contention into serialisation failures
    that every caller must retry.
- **Trade-offs:** A very popular event serialises its bookers on one row. Each transaction
  is a few milliseconds, so throughput per event is in the hundreds per second, far beyond
  this system's needs. Beyond that, the answer is seat inventory sharding or a queue.
- **Proof (planned):** `tests/concurrency` will run 100 simultaneous bookings against the
  last 5 seats and assert that exactly 5 tickets are sold. The plan is to write the naive
  read-check-write version first and watch this test fail before adding the lock.

## ADR-006: Cancellation and lock ordering

- **Decision:** Cancellation locks the **event row first, then the booking row**, re-checks
  status, owner and start time under the lock, marks the booking cancelled and restores
  seats in the same transaction.
- **Why:** Two simultaneous cancels of one booking: the second waits on the lock, then sees
  `cancelled` and receives 409, so seats are restored exactly once. Every code path that
  locks both rows takes them in the same order (event → booking), which rules out deadlock
  between booking and cancellation.
- **Alternatives:** Conditional `UPDATE bookings SET status = 'cancelled' WHERE status =
  'confirmed'` + seat increment: also correct; locking keeps both flows structurally
  identical and easy to explain.

## ADR-007: Idempotency keys for booking

- **Decision:** Optional `Idempotency-Key` header on `POST /events/{id}/book`, stored on the
  booking row with `UNIQUE (user_id, idempotency_key)`. A repeat with the same key returns
  the original booking (`200`) instead of creating another. Same key with a different event
  or ticket count returns `422 IDEMPOTENCY_KEY_REUSED`.
- **Why:** Double-clicks and client retries after a timeout are the realistic source of
  duplicate bookings. If the server committed but the response was lost, the client retries
  with the same key and receives the booking that already exists.
- **Why on the booking row:** The key is written in the same transaction as the booking, so
  "booking exists" and "key recorded" can never disagree. A separate idempotency table would
  need the same transaction anyway.
- **Alternatives:** No idempotency (simplest; duplicates possible); a Redis-based key store
  (another moving part and a consistency gap between Redis and Postgres).
- **Trade-offs:** Keys never expire. Fine at this scale; a production system would scope
  them by time.

## ADR-008: Money as `Decimal`, price snapshot on the booking

- **Decision:** `NUMERIC(10,2)` in the database, `Decimal` in Python, strings in JSON.
  Each booking stores `unit_price` and `total_price` at booking time, with
  `CHECK (total_price = unit_price * tickets)`.
- **Why:** Binary floats cannot represent most decimal prices exactly. The snapshot means a
  later price change by an admin never alters what a customer already paid.

## ADR-009: Injected clock

- **Decision:** Every "now" comes from a `Clock` dependency.
- **Why:** "Cannot book an event that has started" has an exact boundary. Tests freeze the
  clock at that boundary instead of sleeping or creating events a few seconds in the future,
  which would be flaky.

## ADR-010: Tests run against real PostgreSQL

- **Decision:** Integration, API and concurrency tests use a real PostgreSQL test database,
  locally via Docker Compose and in CI via a container.
- **Why:** The most important behaviour (locks, constraints, transaction rollback) does not
  exist in SQLite or in mocks. A test that passes against a fake proves nothing about it.
- **Trade-offs:** Tests need Docker running and are slower than pure unit tests. Pure rules
  still get fast unit tests with no database.
- **Detail:** PostgreSQL's default `max_connections` is 100. The 100-user concurrency test
  plus the app's own pool would exceed it, so the database container starts with
  `max_connections=200`.

## ADR-011: JWT authentication

- **Decision:** PyJWT, HS256, 60-minute access tokens with `sub`, `iat`, `exp`; algorithm
  pinned on decode; the user (and role) is loaded from the database on every request.
- **Why:** Stateless and simple to verify. Loading the user means a deleted or demoted user
  loses access immediately instead of when their token expires, at the cost of one
  primary-key lookup.
- **Alternatives:** Role inside the token (saves a query, stale for up to the token's
  lifetime); server-side sessions (revocable, but adds session storage); python-jose
  (less actively maintained than PyJWT).
- **Known limitation:** No refresh tokens or revocation list; users log in again after expiry.

## ADR-012: Password hashing with Argon2id (pwdlib)

- **Decision:** `pwdlib` with Argon2id.
- **Why:** Argon2id is memory-hard, which makes GPU cracking expensive. passlib, the library
  most tutorials use, is unmaintained and has compatibility issues with current bcrypt
  releases.
- **Also:** Login returns the same 401 for unknown email and wrong password, so the endpoint
  cannot be used to discover which emails are registered.

## ADR-013: RFC 9457 Problem Details for every error

- **Decision:** One error shape for all failures, with a stable `code` and a `request_id`.
- **Why:** The frontend handles errors by `code` in one place; support can match a user's
  error to a log line by `request_id`. Using a published standard avoids inventing a format.

## ADR-014: Soft delete for events

- **Decision:** `DELETE /api/events/:id` sets `deleted_at`. Deleted events disappear from
  listings and cannot be booked; existing bookings remain visible to their owners.
- **Why:** A hard delete would either cascade and destroy booking records, which the spec
  requires to be stored, or be blocked by the foreign key.
- **Trade-off:** Every event query must filter `deleted_at IS NULL`; centralised in the
  repository. Event codes stay reserved after deletion to avoid ambiguity on old bookings.

## ADR-015: Seat counts change only through dedicated operations

- **Decision:** `PUT /events/:id` cannot change seats. Seats change only through booking,
  cancellation and `add-seats`. `total_seats` is stored alongside `seats_available`.
- **Why:** An editable seat count could be set below what has already been sold. With
  dedicated operations the invariant `total = available + sold` holds and is tested.

## ADR-016: Event listing requires authentication

- **Decision:** `GET /api/events` and `/search` require a token, as the spec lists them
  under "Events (Protected)". Visitors see a landing page and the sign-in/sign-up screens.
- **Trade-off:** Public browsing would be friendlier for discovery; it is a one-line change
  of dependency if the product decision changes.

## ADR-017: Categories as `VARCHAR` + `CHECK`, not a native enum

- **Why:** Adding a value to a native PostgreSQL `ENUM` needs special migration handling; a
  `CHECK` constraint is a normal migration. A lookup table would be justified only if admins
  managed categories at runtime.

## ADR-018: Pure ASGI middleware for request IDs

- **Decision:** Request IDs are assigned by a small pure-ASGI middleware, not Starlette's
  `BaseHTTPMiddleware`.
- **Why:** `BaseHTTPMiddleware` has known pitfalls with context variables and streaming
  responses. The request ID is stored on the request scope so even the 500 handler can
  report it.

## ADR-019: Scope decisions

| Considered | Decision | Reason |
|---|---|---|
| API rate limiting | Not built | An in-memory limiter is wrong with multiple workers; a correct one needs Redis. Recorded as future work. |
| QR tickets / receipts | Not built | Without a check-in endpoint a QR code is decorative. |
| Audit trail table | Not built | Booking `created_at` / `cancelled_at` and admin stats cover the core need in the time available. |
| Refresh tokens | Not built | See ADR-011. |
| `pg_trgm` search index | Not built | Sequential scan is cheap at this scale; documented as the production path. |

## ADR-020: Account and session policy

Decided by Raj Mohan on 2026-12-11. Each decision lists the alternative that was rejected
and the cost accepted.

### 1. Passwords: minimum 8 characters, no character-mix rules

- **Why:** Current NIST guidance (SP 800-63B) favours length over composition rules.
  Mix rules push people towards predictable patterns (`Password1!`) without adding much
  strength, and they make sign-up more frustrating.
- **Rejected:** 8+ characters with required upper/lower/digit/symbol.
- **Trade-off:** Weak-but-long passwords such as `password123` are accepted. The production
  answer is a breached-password check (e.g. the HIBP k-anonymity API), recorded as future
  work.
- **Also:** A **maximum of 128 characters**. Argon2 has no input limit, so without a cap a
  multi-megabyte "password" becomes a cheap way to burn server CPU.

### 2. Access tokens expire after 60 minutes

- **Why:** Limits how long a leaked token is useful while keeping a normal session
  uninterrupted.
- **Rejected:** 24-hour tokens (more convenient, but a stolen token works all day).
- **Trade-off:** There are no refresh tokens (ADR-011), so users sign in again after an hour.
  Acceptable for this scope; the frontend sends the user to the login page on a 401.

### 3. Registration signs the user in

- **Why:** Saves a round trip and an extra screen. The response has the same shape as login
  (`AuthResponse`), so the frontend handles both identically.
- **Rejected:** Register, then log in separately.
- **Trade-off:** Without email verification, a token is issued for an address nobody has
  proven they own. Email verification is out of scope and recorded as future work.

### 4. Duplicate email returns `409 EMAIL_ALREADY_REGISTERED`

- **Why:** A clear message is better for real users who forgot they have an account.
- **Rejected:** A generic response that hides whether the email exists.
- **Trade-off:** The endpoint reveals that an email is registered (account enumeration).
  Mitigations in production would be rate limiting on registration and login. **Login does
  not leak this**: unknown email and wrong password return the same `401`, and an unknown
  email still runs a hash verification so the two cases take similar time.

### Implementation rules that follow from these decisions

- **Hashing:** Argon2id via `pwdlib`, with the library's default parameters.
- **Tokens:** HS256 signed with `JWT_SECRET`. The algorithm is a constant, not
  configuration, and decoding accepts only that algorithm, so `alg: none` and algorithm
  swapping are rejected. `exp`, `iat` and `sub` are required claims.
- **Secret:** at least 32 characters. A development default exists so the project runs out
  of the box, but the application refuses to start in `production` with that default.
- **Emails** are trimmed and lower-cased before storage and lookup, so `Raj@Example.com`
  and `raj@example.com` are the same account.
- **Roles:** registration always creates a `customer`. A request that sends `role` is
  rejected (422), and admins are created only by the `create-admin` command.
- **Concurrent registration** with the same email: the database `UNIQUE` constraint decides,
  and the loser receives the same 409 as any other duplicate.

## ADR-021: Event rules

The four product decisions below were proposed as defaults and accepted by Raj Mohan on
2026-12-11 when he asked to start the events work.

### 1. Event codes: 3-32 characters of `A-Z`, `0-9` and `-`, stored upper-case

- **Why:** Codes are identifiers people read aloud, type and print on tickets. A narrow
  alphabet avoids look-alike Unicode, spaces and case variants; `rock-2027` and
  `ROCK-2027` are the same code.
- **Enforced:** normalised (trimmed, upper-cased) by the API, and a database `CHECK`
  constraint on the pattern plus the `UNIQUE` index.
- **Rejected:** free text (harder to search, easy to create near-duplicates).

### 2. An event that has started cannot be edited (409 `EVENT_ALREADY_STARTED`)

- **Why:** Its date is in the past and people have attended it; changing its price or time
  after the fact would make booking records inconsistent with the event they refer to.
- **Rejected:** allowing edits that do not touch the time.
- **Trade-off:** a typo in a past event's description stays. Acceptable.

### 3. Free events are allowed (`ticket_price >= 0`)

- **Why:** Community meetups and free workshops are real events. A zero price needs no
  special handling: total = 0 x tickets.

### 4. Search and listing cover upcoming events only

- **Why:** The spec's list endpoint is "all upcoming events" and customers can only book
  upcoming events. Admins see past events through the admin listing with stats.

### Further rules

- `starts_at` must include a timezone offset and be in the future when created or moved.
- `seats_available` is accepted on create only (ADR-015); `PUT` rejects it (422).
- Deleted events: hidden, unbookable, codes stay reserved (ADR-014).
- Listing order is `starts_at`, then `code`, so pages are stable when two events start at
  the same time.
- Name and venue search escape `%` and `_`, so they match literally.

## ADR-022: Booking rules

Decided by Raj Mohan on 2026-12-11, with his reasons.

| Decision | Choice | Reason (Raj's) |
|---|---|---|
| Maximum tickets per booking | No cap beyond "not more than the seats available" | Follow the exact assignment requirement. |
| Double-click / retry protection | Optional `Idempotency-Key` header | Prevent duplicate bookings without breaking ordinary API requests. |
| Admin deletes an event | Existing bookings stay valid | Preserve booking history and allow cancellation before the event starts. |
| Cancelling someone else's booking | `403 NOT_BOOKING_OWNER` | Clear authorization failure; appropriate for this assessment. |

### Consequences and supporting rules

- **Error codes:** `EVENT_SOLD_OUT` when no seats remain, `INSUFFICIENT_SEATS` when some do
  but fewer than requested (the message says how many), `EVENT_ALREADY_STARTED` at or after
  the start time. Seats never change when a booking is refused.
- **Idempotency:** the key is 1-64 characters of `A-Z a-z 0-9 . _ : -`, scoped to the user.
  A repeat with the same key and the same event and ticket count returns the original
  booking with `200` and `Idempotent-Replayed: true`; the same key with a different request
  is `422 IDEMPOTENCY_KEY_REUSED`.
- **Deleted events:** cannot be booked (404), but their existing bookings can still be
  cancelled until the event's start time, which returns the seats to the hidden event.
- **Owner check comes first:** a non-owner learns nothing about the booking's state (they
  never see "already cancelled" for someone else's booking).
- **Total price column** is `NUMERIC(18,2)`: with no per-booking cap, a large booking at the
  maximum ticket price must still fit.
- **Lock order** for every flow that locks both rows: event, then booking (ADR-006).

## ADR-023: Browser sessions in HttpOnly cookies, with CSRF and Origin checks

Decided by Raj Mohan on 2026-12-11 ("Option C"), after comparing token storage in
`localStorage` with cookies; follow-up decisions on 2026-12-12 as noted.

**Context.** The SPA needs to stay signed in. A JWT in `localStorage` can be read by any
script, so one XSS bug leaks the session. A cookie the script cannot read removes that, but
a browser attaches cookies to requests other sites trigger, which brings CSRF.

**Decision.**

| Topic | Choice |
|---|---|
| Session storage | The JWT in an HttpOnly, `SameSite=Lax`, `Path=/`, host-only cookie that lives as long as the token (60 minutes). The body still returns the token for API clients. |
| Cookie names | `__Host-access_token` and `__Host-csrf_token` when `COOKIE_SECURE=true` (default, required in production): browsers then refuse any copy set with a `Domain`, so a sibling subdomain cannot plant a session ("cookie tossing"). Plain names only for plain-HTTP development. `GET /api/auth/cookie-names` reports the active names. |
| Which credential | An `Authorization` header, if present, alone decides, even when malformed: it is never replaced by the cookie. The cookie is used only when there is no header. |
| CSRF | Signed double-submit: a cookie-authenticated POST/PUT/PATCH/DELETE needs `X-CSRF-Token` equal to the CSRF cookie **and** to HMAC-SHA256(server secret, session token). Constant-time comparison. Bearer requests and safe methods are exempt. |
| Origin (defence in depth) | On those writes, and on login and registration, an `Origin` header must be our own origin or in `TRUSTED_ORIGINS`; no `Origin` (a non-browser client) is allowed. |
| Own origin | `PUBLIC_ORIGIN` (required in production, https); otherwise the request's scheme and `Host`. Forwarded headers only from `TRUSTED_PROXIES`; start with `python -m app.serve` (see `deployment-security.md`). |
| Failures | One code, `403 CSRF_FAILED`, one message; the log names the failed check, never a token. |
| Logout | `POST /api/auth/logout` expires both cookies (204). With the cookie it needs the CSRF token, so another site cannot sign a user out. |

**Consequences.**

- An XSS bug can still act as the user while the page is open, but cannot steal the
  session; CSRF needs our page to read the token. A Content-Security-Policy would narrow
  XSS further; it belongs with serving the SPA and is not part of this decision.
- JWTs cannot be revoked: logout clears the browser's cookies, but a copied token stays
  valid until it expires (at most 60 minutes). No refresh tokens: after 60 minutes the user
  signs in again.
- No CORS: the SPA must be served from the same origin, or through a dev proxy listed in
  `TRUSTED_ORIGINS`.
- Tested against PostgreSQL in `tests/api/test_auth_cookies.py`, `test_cookie_authentication.py`,
  `test_csrf.py`, `test_sign_in_origin.py`, `test_public_origin.py` and `test_logout.py`, and
  in Chromium in `browser_tests/` (a forged form from a sibling subdomain is refused although
  the browser sends the session cookie).

## ADR-024: Evaluator demo data and its reset

- **Decision:** `python -m app.cli seed-demo` replaces a realistic demo (evaluator and admin
  accounts, 18 events, 20 bookings) in one transaction. Requirements and the abort
  behaviour were set by Raj Mohan on 2026-12-11.
- **Demo ownership is a reserved namespace.** Demo users have emails at `lumen.demo`; demo
  events have codes starting `DEMO-`; demo bookings are bookings made by demo users. The API
  refuses to create either name (`EMAIL_DOMAIN_RESERVED`, `EVENT_CODE_RESERVED`), so a
  record in the namespace can only have come from the seed. Without that reservation, a
  real person registering `jane@lumen.demo` would be deleted by the next reset.
- **A code never crosses the namespace boundary** (added after the PR #1 review). Because
  the reset recognises demo events only by their code, an event's code may change only
  within its own side: a real event cannot be renamed into `DEMO-`, and a demo event cannot
  be renamed out of it (both `EVENT_CODE_RESERVED`). Without the second rule the demo admin
  could rename `DEMO-JAZZ-TERRACE` to `JAZZ-TERRACE`, and every later reset would leave it
  behind as a "real" event. A demo event may move to another `DEMO-` code, under the usual
  format and uniqueness rules, because it stays demo-owned. Emails need no such rule: the
  API has no way to change one.
- **Never delete real data.** If any real customer's booking (confirmed or cancelled)
  refers to a demo event, the reset aborts before changing anything and names the events by
  code and name only - never the customer. Deleting the event would require deleting that
  booking, which is not ours to delete.
- **A demo user's booking on a real event** is demo-owned and removed, but its seats are
  returned to the real event so that event keeps balancing.
- **Atomic:** lock the demo events, check, return seats, delete, rebuild, verify every
  event's seat balance, commit; any exception rolls everything back. Tests compare every
  column of every row before and after an abort and after an injected mid-reset failure.
- **Repeatable:** dates are relative to the clock, so any reset produces the same shape of
  demo (this week's events, one starting within the hour, one sold out, past events).
- **Production guard:** refuses when `ENVIRONMENT=production` unless `--allow-production`
  is passed, for a deliberately public demo deployment.
- **Known limitation:** on a shared public demo, anyone using the published admin account
  can change demo data until the next reset; the reset is the remedy, not a prevention.
  Events that account *creates* get ordinary codes, so they are not demo-owned and every
  reset leaves them; they must be removed by hand. Recognising ownership by an immutable
  marker (a "created by the seed" column) would cover them, but needs a migration and was
  deferred.
