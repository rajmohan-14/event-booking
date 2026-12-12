# Frontend API guide

Everything the React app needs to talk to the backend. Every example below was produced by
the running app (December 2026); the machine-readable contract is the OpenAPI document at
`/openapi.json` (Swagger UI at `/docs`). Design decisions: [`decisions.md`](decisions.md)
(ADR-020 to ADR-024). Deployment settings: [`deployment-security.md`](deployment-security.md).

## 1. Basics

- **Base path:** `/api`. Call it with a **relative URL** (`fetch('/api/events')`): the SPA is
  served from the same origin as the API, or reaches it through the Vite dev proxy. There is
  no CORS: a cross-origin call from the browser is refused.
- **JSON** everywhere. Send `Content-Type: application/json`; other body types are a 422.
- **Money is a string** with two decimals (`"499.00"`). Display it; do not do float maths.
- **Timestamps** are ISO-8601 with an offset. Event times are returned in UTC (`...Z`).
  Timestamps you send must include an offset (`2027-01-11T19:30:00+05:30` or `...Z`);
  without one they are a 422. In a query string encode `+` as `%2B` (or use `Z`).
- **IDs** are UUID strings.

## 2. Signing in from the browser (cookies + CSRF)

The browser keeps the session in cookies; the SPA never stores the token.

| Cookie (production / HTTPS) | Cookie (dev, `COOKIE_SECURE=false`) | Readable by JS | Purpose |
|---|---|---|---|
| `__Host-access_token` | `access_token` | **no** (HttpOnly) | the session (a 60-minute JWT) |
| `__Host-csrf_token` | `csrf_token` | yes | copy it into `X-CSRF-Token` |

Both cookies: `Path=/`, `SameSite=Lax`, no `Domain`, `Max-Age=3600`, `Secure` in production.
**Do not hard-code the names**: ask the server.

```http
GET /api/auth/cookie-names        (public, no sign-in)
200 {"access_token": "__Host-access_token", "csrf_token": "__Host-csrf_token"}
```

**Rules**

1. `fetch` same-origin requests send cookies by default (`credentials: 'same-origin'`).
2. For every **POST, PUT, PATCH and DELETE** made with the cookie, send header
   `X-CSRF-Token: <value of the CSRF cookie>`. GET needs nothing.
3. Read the CSRF cookie **at request time** (it changes at every sign-in).
4. Missing or wrong token, or a request from another origin: `403 CSRF_FAILED`.
5. When the session expires (60 minutes, no refresh) requests get `401` → send the user to
   sign in again.

```ts
async function api(path: string, init: RequestInit = {}) {
  const names = await getCookieNames();            // cache GET /api/auth/cookie-names
  const csrf = document.cookie.split('; ')
    .find(c => c.startsWith(names.csrf_token + '='))?.split('=')[1];
  const headers = new Headers(init.headers);
  if (init.body !== undefined) headers.set('Content-Type', 'application/json');
  if (csrf && !['GET', 'HEAD'].includes(init.method ?? 'GET')) headers.set('X-CSRF-Token', csrf);
  return fetch(path, { ...init, headers });
}
```

This flow is tested in Chromium (`backend/browser_tests/`): sign in, book, cancel, sign out.

**Bearer tokens** still work for API clients (Postman, curl): `Authorization: Bearer <token>`
from the login body. Bearer requests need no CSRF token. If an `Authorization` header is
present it alone decides: a bad one is a 401 even if a valid cookie is also sent.

## 3. Errors

Every error has the same shape (`application/problem+json`). Switch on **`code`**; show
`detail` to the user; quote `request_id` in bug reports.

```json
{"type": "about:blank", "title": "Conflict", "status": 409,
 "detail": "Only 130 seats are available for this event.",
 "code": "INSUFFICIENT_SEATS", "request_id": "8229ad85f66146c1a8fb2907ec145cb5"}
```

Validation errors (422) add `errors`, one per field (`loc` is the path):

```json
{"status": 422, "code": "VALIDATION_ERROR", "title": "Unprocessable Content",
 "detail": "The request is invalid. See 'errors' for details.", "request_id": "…",
 "errors": [{"loc": ["body", "tickets"], "msg": "Input should be greater than or equal to 1",
             "type": "greater_than_equal"}]}
```

Errors every protected endpoint can return:

| Status | `code` | When | Frontend action |
|---|---|---|---|
| 401 | `NOT_AUTHENTICATED` | not signed in | go to `/login?next=…` |
| 401 | `INVALID_TOKEN` | session expired, tampered, or user gone | go to `/login?next=…` |
| 403 | `ADMIN_REQUIRED` | admin endpoint, customer user | hide admin UI |
| 403 | `CSRF_FAILED` | missing/wrong `X-CSRF-Token`, or foreign origin | reload the page |
| 422 | `VALIDATION_ERROR` | bad body, query or path | show `errors` next to fields |
| 500 | `INTERNAL_ERROR` | unexpected failure | generic message + `request_id` |

## 4. Endpoints

Access: **Public** = no sign-in; **User** = any signed-in user; **Admin** = role `admin`.
"Write" = needs `X-CSRF-Token` when using the cookie.

| Method & path | Access | Success | Endpoint-specific errors |
|---|---|---|---|
| `POST /api/auth/register` | Public | 201 + cookies | 409 `EMAIL_ALREADY_REGISTERED`, 422 `EMAIL_DOMAIN_RESERVED`, 403 `CSRF_FAILED` (foreign origin) |
| `POST /api/auth/login` | Public | 200 + cookies | 401 `INVALID_CREDENTIALS`, 403 `CSRF_FAILED` (foreign origin) |
| `POST /api/auth/logout` | User, write | 204, cookies expired | |
| `GET /api/auth/me` | User | 200 user | |
| `GET /api/auth/cookie-names` | Public | 200 | |
| `GET /api/events` | User | 200 page of upcoming events | |
| `GET /api/events/search` | User | 200 page | 422 `INVALID_DATE_RANGE`, `INVALID_PRICE_RANGE` |
| `GET /api/events/{id}` | User | 200 event | 404 `EVENT_NOT_FOUND` |
| `POST /api/events` | Admin, write | 201 event | 409 `EVENT_CODE_TAKEN`, 422 `EVENT_START_IN_PAST`, `EVENT_CODE_RESERVED` |
| `PUT /api/events/{id}` | Admin, write | 200 event | 404, 409 `EVENT_CODE_TAKEN`, `EVENT_ALREADY_STARTED`, 422 `EVENT_START_IN_PAST`, `EVENT_CODE_RESERVED` |
| `DELETE /api/events/{id}` | Admin, write | 204 | 404 `EVENT_NOT_FOUND` |
| `POST /api/events/{id}/add-seats` | Admin, write | 200 event | 404, 409 `EVENT_ALREADY_STARTED` |
| `POST /api/events/{id}/book` | User, write | 201 booking (200 on replay) | 404, 409 `EVENT_ALREADY_STARTED`, `EVENT_SOLD_OUT`, `INSUFFICIENT_SEATS`, 422 `IDEMPOTENCY_KEY_REUSED` |
| `GET /api/bookings/me` | User | 200 page of my bookings | |
| `GET /api/bookings/{id}` | User (owner) | 200 booking | 403 `NOT_BOOKING_OWNER`, 404 `BOOKING_NOT_FOUND` |
| `POST /api/bookings/{id}/cancel` | User (owner), write | 200 booking | 403 `NOT_BOOKING_OWNER`, 404, 409 `BOOKING_ALREADY_CANCELLED`, `EVENT_ALREADY_STARTED` |
| `GET /api/admin/events` | Admin | 200 page, incl. deleted, with sales | |
| `GET /api/admin/summary` | Admin | 200 totals | |

The exact list per endpoint is in `/openapi.json` (each response names its codes).

### Auth

```http
POST /api/auth/register   {"email": "raj@example.com", "password": "correct horse battery", "full_name": "Raj"}
POST /api/auth/login      {"email": "raj@example.com", "password": "correct horse battery"}
```

Password: 8 to 128 characters, no composition rules. Registration signs the user in. Both
answer (201 / 200):

```json
{"access_token": "eyJhbGciOi…", "token_type": "bearer", "expires_in": 3600,
 "user": {"id": "64d4432a-…", "email": "raj@example.com", "full_name": "Raj",
          "role": "customer", "created_at": "2026-12-12T09:52:00.207400+05:30"}}
```

(`created_at` carries the database's time-zone offset; parse it as ISO-8601 with offset.)

The browser app can ignore `access_token`: the cookies are already set. **Role:**
`user.role` is `"customer"` or `"admin"`; on page load call `GET /api/auth/me` (200 → the
same `user` object; 401 → signed out). Email domain `lumen.demo` is reserved for demo
accounts.

`POST /api/auth/logout` (with `X-CSRF-Token`) → 204 and both cookies expired. A 401 means
the session had already expired: treat it as signed out too.

### Events

Event object:

```json
{"id": "863bee25-…", "code": "JAZZ-2027", "name": "Jazz on the Terrace",
 "venue": "The Foundry, Mumbai", "category": "concert", "description": "An evening of jazz.",
 "starts_at": "2027-01-11T04:22:00Z", "ticket_price": "499.00",
 "total_seats": 120, "seats_available": 120, "is_bookable": true}
```

`is_bookable` is false when the event has started, is sold out or was deleted: use it to
disable the **Book** button. Categories: `concert`, `conference`, `sports`, `theatre`,
`comedy`, `workshop`.

**Pages** (all list endpoints): query `page` (from 1, default 1) and `page_size` (1 to 100,
default 20); answer `{"items": [...], "page": 1, "page_size": 20, "total": 37}`.

`GET /api/events` lists upcoming events, soonest first. `GET /api/events/search` takes, all
optional and combined with AND:

| Query | Meaning |
|---|---|
| `name`, `venue` | contains, case-insensitive (max 200 characters) |
| `category` | one of the categories above |
| `date_from`, `date_to` | start time range, inclusive, with offset (`2027-01-01T00:00:00Z`) |
| `min_price`, `max_price` | price range, inclusive, `>= 0` |
| `sort` | `starts_at` (default), `-starts_at`, `ticket_price`, `-ticket_price` |

Create (`POST /api/events`) body; update (`PUT`) is the same **without** `seats_available`
(seats change only through add-seats; sending it to PUT is a 422):

```json
{"code": "jazz-2027", "name": "Jazz on the Terrace", "venue": "The Foundry, Mumbai",
 "category": "concert", "description": "An evening of jazz.",
 "starts_at": "2027-01-11T19:30:00+05:30", "ticket_price": "499.00", "seats_available": 120}
```

`code`: 3 to 32 of `A-Z 0-9 -`, stored upper-cased, unique (also among deleted events);
codes starting `DEMO-` are reserved. `name`, `venue`: 1 to 200 characters;
`description`: optional, up to 2000; `ticket_price`: `>= 0`, two decimals; `starts_at`: in
the future. Delete is a soft delete: bookings stay and can still be cancelled.

`POST /api/events/{id}/add-seats` body `{"seats": 50}` (whole number, 1 to 100000) → the
event with `total_seats` and `seats_available` increased.

### Bookings

`POST /api/events/{id}/book` body `{"tickets": 2}`: a whole number `>= 1` (`2.5`, `"2"` and
`true` are a 422; more than `seats_available` is 409 `INSUFFICIENT_SEATS`; nothing changes on
any error). Optional header `Idempotency-Key` (1 to 64 of `A-Za-z0-9._:-`): send a new one per
click and reuse it on retry; a repeat returns 200 with `Idempotent-Replayed: true` and the
same booking. Booking object (201):

```json
{"id": "564fe0bf-…",
 "event": {"id": "863bee25-…", "code": "JAZZ-2027", "name": "Jazz on the Terrace",
           "venue": "The Foundry, Mumbai", "category": "concert",
           "starts_at": "2027-01-11T04:22:00Z"},
 "tickets": 2, "unit_price": "499.00", "total_price": "998.00", "status": "confirmed",
 "booked_at": "2026-12-12T04:22:00.534975Z", "cancelled_at": null, "can_cancel": true}
```

`unit_price` is the price when booked (later price changes do not alter it). `can_cancel`
is true while the booking is confirmed and the event has not started: use it for the
**Cancel** button. `status`: `confirmed` or `cancelled`.

`GET /api/bookings/me?view=upcoming|past|cancelled` (plus `page`, `page_size`): the
signed-in user's bookings only. Without `view`: all, newest first. `upcoming` = confirmed,
not started, soonest first; `past` = confirmed, started, latest first; `cancelled` =
latest cancelled first.

`POST /api/bookings/{id}/cancel` (no body) → 200, the booking with `status: "cancelled"`;
its tickets go back to the event.

### Admin

`GET /api/admin/summary`:

```json
{"revenue": "0.00", "tickets_sold": 0, "confirmed_bookings": 0, "cancelled_bookings": 1,
 "upcoming_events": 1, "upcoming_capacity": 130, "upcoming_seats_available": 130}
```

`GET /api/admin/events` (paged): every event including deleted ones, each with
`seats_sold`, `revenue` and `is_deleted` added to the event object.

## 5. Running it for frontend work

```bash
docker compose up -d db                       # PostgreSQL 16 on localhost:5433
cd backend && cp .env.example .env            # then set the values below
pip install -e ".[dev]" && alembic upgrade head
python -m app.cli seed-demo                   # optional: demo users, events and bookings
python -m app.serve                           # http://127.0.0.1:8000
```

`.env` for the Vite dev server (`http://localhost:5173`, proxying `/api` to port 8000):

| Variable | Value | Why |
|---|---|---|
| `COOKIE_SECURE` | `false` | plain HTTP in development; cookie names lose `__Host-` |
| `TRUSTED_ORIGINS` | `http://localhost:5173` | the browser's Origin is the dev server's |
| `PUBLIC_ORIGIN` | (empty) | only needed in production |

Demo accounts after `seed-demo` (password in brackets): `evaluator@lumen.demo`
(`lumen-evaluator`, customer) and `admin@lumen.demo` (`lumen-admin-demo`, admin).
