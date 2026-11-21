# Một image cho cả API và giao diện (backend phục vụ frontend/dist qua FRONTEND_DIST), để tiết kiệm slot khi deploy.
# Build: docker build --platform linux/amd64 -t p069-api .
# Dữ liệu ghi được (model embedding, index Chroma) nằm ở /data: thư mục được giữ lại khi redeploy trên nền tảng có volume.

# ---- Stage 1: frontend ----
FROM node:24-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY tests/fixtures/cards /app/tests/fixtures/cards
# "/" = gọi API cùng địa chỉ với trang (không trỏ cứng tới localhost:8000)
ENV VITE_API_URL=/ VITE_USE_MOCK=false
RUN npm run build

# ---- Stage 2: thư viện Python ----
FROM python:3.12-slim AS builder
WORKDIR /app
COPY requirements.txt .
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# ---- Stage 3: chạy ----
FROM python:3.12-slim
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    FRONTEND_DIST=/app/frontend/dist \
    EMBEDDING_CACHE_DIR=/data/models \
    CHROMA_PERSIST_DIR=/data/chroma

RUN useradd -m appuser
COPY --from=builder /opt/venv /opt/venv
COPY src/ src/
COPY migrations/ migrations/
COPY alembic.ini requirements.txt ./
COPY packs/ packs/
COPY config/ config/
COPY prompts/ prompts/
COPY docs/policies/ docs/policies/
COPY data/holidays_2026.csv data/holidays_2026.csv
COPY scripts/ scripts/
COPY --from=frontend /app/frontend/dist frontend/dist

RUN mkdir -p /data /app/data && chown -R appuser:appuser /app/data /data && chmod +x scripts/docker_start.sh

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["scripts/docker_start.sh"]
