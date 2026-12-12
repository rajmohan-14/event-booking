# Deploying to Render

The app deploys as **one Render web service** (Docker) and **one Render PostgreSQL database**, both described in [`render.yaml`](../render.yaml).

The service runs FastAPI, which serves the API under `/api` and the built React app on the same origin. That keeps the browser session exactly as designed (ADR-023): HttpOnly `__Host-` cookies with `SameSite=Lax`, plus the CSRF and Origin checks.

## Why one service

`onrender.com` is on the Public Suffix List, so two Render services (for example `lumen-web.onrender.com` and `lumen-api.onrender.com`) are different *sites* to a browser. The `SameSite=Lax` session cookie would not be sent between them.

Making that work would need `SameSite=None` cookies, cross-origin requests with credentials, and frontend changes. Browsers that block third-party cookies would still break sign-in. Serving the app from the API avoids all of that.

## What happens on deploy

1. **Build** (`Dockerfile`):
   - Node 22 builds the React app (`npm ci && npm run build`).
   - A Python 3.12 image installs the backend and copies in the build.
   - The container runs as a non-root user.
2. **Start** (`backend/scripts/start.sh`):
   1. Sets `PUBLIC_ORIGIN`, if it isn't set already, from Render's `RENDER_EXTERNAL_URL`.
   2. Runs `alembic upgrade head`.
   3. Optionally resets the public demo data.
   4. Starts the server with `python -m app.serve --host 0.0.0.0 --port $PORT`.

   The server only listens after the migrations succeed.
3. **Health check:** Render sends traffic only once `GET /health/ready` (which checks the database) returns 200. If migrations or start-up fail, the deploy fails, and any previous version stays live.

## Environment

| Variable | Set by | Value |
|---|---|---|
| `ENVIRONMENT` | `render.yaml` | `production`: requires a real secret, Secure cookies and an HTTPS public origin |
| `DATABASE_URL` | Render, from the database | Render's `postgresql://…` URL; the app switches it to the psycopg driver |
| `JWT_SECRET` | Render (`generateValue`) | random, never stored in Git |
| `SEED_DEMO_ON_START` | `render.yaml` | `true`: reset the public demo on every start |
| `PUBLIC_ORIGIN` | `start.sh` | Render's `RENDER_EXTERNAL_URL`, unless set by hand (for example for a custom domain) |
| `FRONTEND_DIST` | `Dockerfile` | `/srv/frontend` |
| `COOKIE_SECURE`, `TRUSTED_ORIGINS`, `TRUSTED_PROXIES` | not set | defaults: Secure `__Host-` cookies, no extra origins, forwarded headers ignored. `PUBLIC_ORIGIN` already makes the Origin checks independent of request headers |

There's nothing secret to type in.

## Public demo

With `SEED_DEMO_ON_START=true`, every start resets **only** the demo-owned accounts, events and bookings (ADR-024). The demo credentials are public on purpose:

| Account | Email | Password |
|---|---|---|
| Customer | `evaluator@lumen.demo` | `lumen-evaluator` |
| Admin | `admin@lumen.demo` | `lumen-admin-demo` |

Some things follow from that:

- **Anyone can use the demo admin account.** Changes it makes last until the next restart. A free Render service restarts after it has been idle and wakes up again.
- **Visitors can register their own accounts.** Their data isn't demo data and is never reset.
- **A blocked reset doesn't stop the app.** If a registered user has booked a demo event, the reset refuses and changes nothing; the app starts anyway with the existing data.
- **Never use these accounts for anything real.**

## Free plan limits

- **The free database expires 30 days after it's created.** After that it's unavailable unless it's upgraded to a paid plan.
- **The free web service sleeps when idle,** so the first request after a quiet period is slow while it wakes up.

## Steps in the Render Dashboard

1. Sign in to Render with the GitHub account that owns the repository.
2. Choose **New → Blueprint**.
3. Select the `event-booking` repository and the branch to deploy.
4. Review the two resources (`lumen-db` and `lumen`, both on the Free plan), then apply.
5. Wait for the database, then the first build and deploy. The service's URL is shown on its page.
