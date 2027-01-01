FROM node:22-alpine AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/public ./public
COPY frontend/scripts ./scripts
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONPATH=/app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/data ./data
COPY scripts/live_smoke.py scripts/evaluate_groq.py scripts/evaluate_whisper.py ./scripts/
COPY --from=frontend /src/public ./web
RUN useradd -m appuser && mkdir -p /data/whisper && chown -R appuser:appuser /data
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
