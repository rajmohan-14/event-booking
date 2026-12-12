# API Contract

Base path: `/api`. All request and response bodies are JSON. Timestamps are ISO-8601 with a
UTC offset; timestamps without a timezone are rejected. Money is serialised as a **string**
decimal (`"59.97"`) so no client ever parses it into a binary float.

Interactive docs are served by FastAPI at `/docs` (Swagger UI) and `/openapi.json`.

## Authentication

Protected endpoints accept either credential (ADR-023):

- **Browser:** the HttpOnly session cookie set by register and login. State-changing
  requests (POST, PUT, PATCH, DELETE) made with it also need `X-CSRF-Token` (the CSRF
  cookie's value) and, if the browser sends `Origin`, our own origin; otherwise
  `403 CSRF_FAILED`. `POST /api/auth/logout` expires the cookies. Details and examples:
  [`frontend-api-guide.md`](frontend-api-guide.md).
- **API clients:** `Authorization: Bearer <access_token>`. If this header is present it
  alone decides; the cookie is not consulted.

The token is a JWT (HS256) with claims `sub` (user id), `iat` and `exp`, valid for 60
minutes. The user's role is loaded from the database on every request, not trusted from the
token.

| Situation | Response |
|---|---|
| No `Authorization` header, or a scheme other than `Bearer` | `401 NOT_AUTHENTICATED` |
| Token malformed, wrongly signed, expired, or for a user that no longer exists | `401 INVALID_TOKEN` |
| Valid token, but the endpoint needs an admin | `403 ADMIN_REQUIRED` |
| Cookie-authenticated write without a valid `X-CSRF-Token`, or from a foreign `Origin` | `403 CSRF_FAILED` |

Every 401 carries `WWW-Authenticate: Bearer`.

## Error format (RFC 9457 Problem Details)

Every error, including validation errors, 404s from unknown routes and unexpected 500s, uses
`Content-Type: application/problem+json`:

```json
{
  "type": "about:blank",
  "title": "Conflict",
  "status": 409,
  "detail": "Only 3 seats are available for this event.",
  "code": "INSUFFICIENT_SEATS",
  "request_id": "6f1c2e8a9b0d4c3e8f7a6b5c4d3e2f1a"
}
```

- `code` is stable and machine-readable: the frontend switches on `code`, never on `detail`.
- `request_id` matches the `X-Request-ID` response header and the server logs.
- Validation errors (422) add `errors: [{ "loc": [...], "msg": "...", "type": "..." }]`.
  Submitted values are never echoed back, because they can contain passwords.
- A client may send its own `X-Request-ID` (1–64 characters of `A–Z a–z 0–9 - _ .`);
  anything else is replaced by a server-generated id.
- 500 responses never include exception messages or stack traces.

### Status code policy

| Status | Meaning in this API |
|---|---|
| 401 | Missing, invalid or expired token; wrong credentials |
| 403 | Authenticated but not allowed (not admin, not the booking owner) |
| 404 | Resource does not exist (or is soft-deleted) |
| 409 | Request is valid but conflicts with current state (sold out, already started, already cancelled, duplicate code or email) |
| 422 | Request body or query parameters fail validation, including malformed JSON |
| 500 | Unexpected server error |

## Endpoints

| Method | Path | Auth | Success | Error codes |
|---|---|---|---|---|
| `POST` | `/api/auth/register` | public | `201` `AuthResponse` + cookies | `422 VALIDATION_ERROR`, `422 EMAIL_DOMAIN_RESERVED`, `409 EMAIL_ALREADY_REGISTERED`, `403 CSRF_FAILED` (foreign `Origin`) |
| `POST` | `/api/auth/login` | public | `200` `AuthResponse` + cookies | `422`, `401 INVALID_CREDENTIALS`, `403 CSRF_FAILED` (foreign `Origin`) |
| `POST` | `/api/auth/logout` | user | `204`, cookies expired | `401`, `403 CSRF_FAILED` |
| `GET` | `/api/auth/me` | user | `200` `User` | `401` |
| `GET` | `/api/auth/cookie-names` | public | `200` the active cookie names | — |
| `GET` | `/api/events` | user | `200` `Page<Event>` (upcoming only) | `401`, `422` |
| `GET` | `/api/events/search` | user | `200` `Page<Event>` | `401`, `422` |
| `GET` | `/api/events/{id}` | user | `200` `Event` | `401`, `404 EVENT_NOT_FOUND` |
| `POST` | `/api/events` | admin | `201` `Event` | `401`, `403 ADMIN_REQUIRED`, `403 CSRF_FAILED`, `409 EVENT_CODE_TAKEN`, `422`, `422 EVENT_START_IN_PAST`, `422 EVENT_CODE_RESERVED` |
| `PUT` | `/api/events/{id}` | admin | `200` `Event` | as above, plus `404` |
| `DELETE` | `/api/events/{id}` | admin | `204` | `401`, `403`, `404`, `422` |
| `POST` | `/api/events/{id}/add-seats` | admin | `200` `Event` | `401`, `403`, `404`, `409 EVENT_ALREADY_STARTED`, `422` |
| `POST` | `/api/events/{id}/book` | user | `201` `Booking` (`200` on idempotent replay) | `401`, `403 CSRF_FAILED`, `404`, `409 EVENT_ALREADY_STARTED`, `409 EVENT_SOLD_OUT`, `409 INSUFFICIENT_SEATS`, `422`, `422 IDEMPOTENCY_KEY_REUSED` |
| `GET` | `/api/bookings/me?view=upcoming\|past\|cancelled` | user | `200` `Page<Booking>` (no `view`: all, newest first) | `401`, `422` |
| `GET` | `/api/bookings/{id}` | owner | `200` `Booking` | `401`, `403 NOT_BOOKING_OWNER`, `404 BOOKING_NOT_FOUND`, `422` |
| `POST` | `/api/bookings/{id}/cancel` | owner | `200` `Booking` | `401`, `403 NOT_BOOKING_OWNER`, `403 CSRF_FAILED`, `404 BOOKING_NOT_FOUND`, `409 BOOKING_ALREADY_CANCELLED`, `409 EVENT_ALREADY_STARTED` |
| `GET` | `/api/admin/events` | admin | `200` `Page<EventWithStats>` (includes past events) | `401`, `403`, `422` |
| `GET` | `/api/admin/summary` | admin | `200` `AdminSummary` | `401`, `403` |
| `GET` | `/health` | public | `200` liveness | — |
| `GET` | `/health/ready` | public | `200` / `503` readiness (checks the database) | — |

The generated OpenAPI document (`/openapi.json`) lists, for every operation, exactly the
error statuses and codes it returns; `tests/api/test_openapi_errors.py` keeps it honest.
Every cookie-authenticated `POST`/`PUT`/`DELETE` above (including add-seats) can also return
`403 CSRF_FAILED`.

## Request bodies

**Register**: `{ "email": "a@b.com", "password": "8–128 chars", "full_name": "1–100 chars" }`.
Unknown fields (including `role`) are rejected with 422.

**Login**: `{ "email": "...", "password": "..." }`.

**Create / update event** (`PUT` is a full replacement of the editable fields):

```json
{
  "code": "ROCK-2027",
  "name": "Rock Night",
  "venue": "NSCI Dome, Mumbai",
  "category": "concert",
  "description": "optional",
  "starts_at": "2027-01-15T19:30:00+05:30",
  "ticket_price": "1499.00",
  "seats_available": 500
}
```

`seats_available` is accepted on create only. After creation, seats change only through
booking, cancellation and `add-seats`. `starts_at` must be in the future.

**Book**: `{ "tickets": 2 }`. Strict integer, `1 ≤ tickets`; `true`, `"2"`, `2.5` and `2.0`
are rejected. Optional header `Idempotency-Key: <1–64 chars>`.

**Add seats**: `{ "seats": 50 }`. Strict integer, `1 ≤ seats ≤ 100000`.

## Query parameters

**Pagination** (all list endpoints): `page` (≥ 1, default 1), `page_size` (1–100, default 20).

**Search** (`/api/events/search`), all optional and combined with AND:

| Param | Behaviour |
|---|---|
| `name` | case-insensitive substring match; `%` and `_` match literally |
| `venue` | case-insensitive substring match |
| `category` | exact category |
| `date_from`, `date_to` | inclusive range on `starts_at`; `date_from > date_to` → 422 |
| `min_price`, `max_price` | inclusive range on `ticket_price`; `min_price > max_price` → 422 |
| `sort` | `starts_at` (default), `-starts_at`, `ticket_price`, `-ticket_price` |

Search returns upcoming events only.

## Response shapes

```text
AuthResponse = { access_token, token_type: "bearer", expires_in, user: User }
User         = { id, email, full_name, role, created_at }
Event        = { id, code, name, venue, category, description, starts_at, ticket_price,
                 total_seats, seats_available, is_bookable }
EventWithStats = Event + { seats_sold, revenue, is_deleted }
AdminSummary = { revenue, tickets_sold, confirmed_bookings, cancelled_bookings,
                 upcoming_events, upcoming_capacity, upcoming_seats_available }
Booking      = { id, event: { id, code, name, venue, category, starts_at }, tickets,
                 unit_price, total_price, status, booked_at, cancelled_at, can_cancel }
Page<T>      = { items: T[], page, page_size, total }
```

`is_bookable` and `can_cancel` are computed by the server using the server clock, so the
UI never decides time-based rules with the browser's clock. The server still re-checks
every rule when the request arrives.
