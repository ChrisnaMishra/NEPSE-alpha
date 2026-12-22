# Public view-only demo: one container with the API and the dashboard, simulated data only.
# Build from the project root:
#   docker build -f infrastructure/demo.Dockerfile -t nepse-alpha-demo .
#   docker run --rm -p 8000:8000 nepse-alpha-demo      then open http://localhost:8000
FROM node:22-alpine AS web
WORKDIR /web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
    DEMO_MODE=true STATIC_DIR=/app/web PORT=8000
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=web /web/dist ./web
RUN useradd -m appuser
USER appuser
EXPOSE 8000
# One worker: the demo database and the rate limits live inside the process. The host's proxy
# passes on the visitor's address.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
