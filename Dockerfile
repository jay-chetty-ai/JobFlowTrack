# ── JobHawk Multi-Stage Dockerfile ─────────────────────────────────────
#
# Targets:
#   api       — FastAPI backend (default)
#   dashboard — Streamlit UI
#   agent     — Email monitoring agent
#
# Build:
#   docker build --target api -t jobhawk-api .
#   docker build --target dashboard -t jobhawk-dashboard .
#   docker build --target agent -t jobhawk-agent .

# ── Stage 1: Base ─────────────────────────────────────────────────────
FROM python:3.12-slim AS base

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    sqlite3 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create directories for runtime data
RUN mkdir -p /app/data /app/resumes /app/backups /app/logs

# ── Stage 2: API ──────────────────────────────────────────────────────
FROM base AS api

EXPOSE 8000

ENV JOBHAWK_DATABASE_URL=sqlite:///./data/jobhawk.db \
    JOBHAWK_RESUME_DIR=/app/resumes \
    JOBHAWK_BACKUP_DIR=/app/backups \
    JOBHAWK_LOG_FILE=/app/logs/jobhawk-api.log \
    JOBHAWK_LOG_LEVEL=INFO

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]

# ── Stage 3: Dashboard ───────────────────────────────────────────────
FROM base AS dashboard

EXPOSE 8501

ENV JOBHAWK_API_HOST=api \
    JOBHAWK_API_PORT=8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "dashboard/app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--browser.gatherUsageStats=false"]

# ── Stage 4: Email Agent ─────────────────────────────────────────────
FROM base AS agent

ENV JOBHAWK_DATABASE_URL=sqlite:///./data/jobhawk.db \
    JOBHAWK_LOG_FILE=/app/logs/jobhawk-agent.log \
    JOBHAWK_LOG_LEVEL=INFO \
    JOBHAWK_EMAIL_POLL_INTERVAL=5

CMD ["python", "-m", "email_agent.monitor"]
