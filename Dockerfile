# One image, one origin: FastAPI serves the API and the built React app (ADR-023).
# Render builds it from render.yaml; locally: docker build -t lumen . && docker run ...

# --- Stage 1: build the React app ---------------------------------------------------------
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Stage 2: the API, serving the build ------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ENVIRONMENT=production \
    FRONTEND_DIST=/srv/frontend
WORKDIR /srv/backend
COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install .
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/scripts/start.sh ./start.sh
COPY --from=frontend /frontend/dist /srv/frontend
RUN useradd --create-home --uid 10001 lumen
USER lumen
EXPOSE 10000
CMD ["sh", "start.sh"]
