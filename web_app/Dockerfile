# ---------------------------------------------------------------------------
# Stage 1: Build Astro Static Frontend
# ---------------------------------------------------------------------------
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---------------------------------------------------------------------------
# Stage 2: Runtime Container (Python 3.11 + FFmpeg + Node.js runtime)
# ---------------------------------------------------------------------------
FROM python:3.11-slim
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    nodejs \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY web_app/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY web_app/ ./web_app/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

ENV PORT=8000
EXPOSE 8000

CMD ["python", "web_app/server.py"]
