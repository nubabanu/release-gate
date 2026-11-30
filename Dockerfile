# Stage 1: build the frontend.
FROM node:24-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: the API, which also serves the built frontend.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RELEASE_GATE_HOST=0.0.0.0 \
    RELEASE_GATE_STATE=/app/state/releases.json
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY release_gate ./release_gate
COPY data ./data
COPY --from=frontend /frontend/dist ./frontend/dist
RUN useradd --system --uid 10001 --no-create-home app && mkdir -p /app/state && chown app /app/state
USER 10001
EXPOSE 8000
# Healthy means ready: a promotion would work now. While the container starts it is
# checked every second, so `docker compose up --wait` returns as soon as the app answers.
HEALTHCHECK --interval=30s --timeout=3s --start-period=30s --start-interval=1s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz')"]
CMD ["python", "-m", "release_gate"]
