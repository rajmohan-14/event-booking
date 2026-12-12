# Deployment security: public origin, reverse proxies, Origin checks

How the app decides which browser requests come from its own pages, and what production
must configure for that to work. The decisions are recorded in ADR-023.

## Why the app needs to know its own origin

Two checks compare the browser's `Origin` header with the app's own origin:

| Check | Applies to | Code |
|---|---|---|
| Sign-in Origin check (`app/api/sign_in_origin.py`) | `POST /api/auth/login`, `POST /api/auth/register` | 403 `CSRF_FAILED` |
| CSRF check (`app/api/csrf_protection.py`) | POST/PUT/PATCH/DELETE authenticated by the session cookie | 403 `CSRF_FAILED` |

An `Origin` is allowed when it equals the app's own origin or an entry in
`TRUSTED_ORIGINS` (exact scheme, host and port; case-insensitive). A request without an
`Origin` header is not refused by the Origin check: browsers always send one with a POST,
so its absence means a non-browser client (curl, a mobile app, a server). Cookie writes
still need a valid CSRF token either way; Bearer-authenticated requests are not
Origin-checked.

## How the app determines its own origin

1. **`PUBLIC_ORIGIN` is set** (required in production, `https://` only): that value is the
   app's own origin. Nothing in a request — `Host`, `X-Forwarded-*`, the internal address
   the proxy used — can change it.
2. **`PUBLIC_ORIGIN` is not set** (development, tests): the origin is the request's scheme
   and `Host` header. The scheme is the connection's, except that `X-Forwarded-Proto` is
   applied for requests that come from an address in `TRUSTED_PROXIES`.

`PUBLIC_ORIGIN` must be a bare origin: scheme, host and optional port, with no path,
query, fragment or credentials. A trailing slash and an upper-case host are normalised.

## Forwarded headers

`X-Forwarded-Proto` and `X-Forwarded-For` are believed only from `TRUSTED_PROXIES`: IP
addresses or networks, comma-separated (for example `10.0.0.0/8`). The default is empty,
which means forwarded headers are ignored. `*` and host names are refused at startup.

Start the server with **`python -m app.serve`**, not a bare `uvicorn app.main:app`. Uvicorn
on its own believes forwarded headers from `127.0.0.1` (or `FORWARDED_ALLOW_IPS`)
regardless of the app's settings; `app.serve` turns that off, so `TRUSTED_PROXIES` is the
only place they are trusted. Checked on real servers: a request from `127.0.0.1` claiming
`X-Forwarded-Proto: https` passed the Origin check under bare uvicorn and was refused under
`python -m app.serve`.

## Production checklist

| Setting | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `PUBLIC_ORIGIN` | the address users type, e.g. `https://lumen.example.com` (startup fails without it) |
| `COOKIE_SECURE` | `true` (startup fails with `false`) |
| `TRUSTED_ORIGINS` | empty when the SPA is served by the app on the same origin |
| `TRUSTED_PROXIES` | the proxy's address or network, or empty if nothing reads the forwarded headers |
| Start command | `python -m app.serve --host 0.0.0.0 --port <port>` |

With `PUBLIC_ORIGIN` set, the Origin checks do not depend on forwarded headers at all;
`TRUSTED_PROXIES` then only affects the scheme and client address the app sees.

## Development

Leave `PUBLIC_ORIGIN` empty. Behind the Vite dev server's proxy, set
`TRUSTED_ORIGINS=http://localhost:5173`, because the browser's `Origin` is the dev server's.
Over plain HTTP set `COOKIE_SECURE=false`; the cookie names then drop the `__Host-` prefix.
