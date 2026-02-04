# ── JobFlowTrack Multi-Stage Dockerfile ─────────────────────────────────────
#
# Targets:
#   api       — FastAPI backend (default)
#   dashboard — Streamlit UI
#   agent     — Email monitoring agent
#
# Build:
#   docker build --target api -t jobflowtrack-api .
#   docker build --target dashboard -t jobflowtrack-dashboard .
#   docker build --target agent -t jobflowtrack-agent .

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

ENV JOBFLOWTRACK_DATABASE_URL=sqlite:///./data/jobflowtrack.db \
    JOBFLOWTRACK_RESUME_DIR=/app/resumes \
    JOBFLOWTRACK_BACKUP_DIR=/app/backups \
    JOBFLOWTRACK_LOG_FILE=/app/logs/jobflowtrack-api.log \
    JOBFLOWTRACK_LOG_LEVEL=INFO

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]

# ── Stage 3: Dashboard ───────────────────────────────────────────────
FROM base AS dashboard

EXPOSE 8501

ENV JOBFLOWTRACK_API_HOST=api \
    JOBFLOWTRACK_API_PORT=8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "dashboard/app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--browser.gatherUsageStats=false"]

# ── Stage 4: Email Agent ─────────────────────────────────────────────
FROM base AS agent

ENV JOBFLOWTRACK_DATABASE_URL=sqlite:///./data/jobflowtrack.db \
    JOBFLOWTRACK_LOG_FILE=/app/logs/jobflowtrack-agent.log \
    JOBFLOWTRACK_LOG_LEVEL=INFO \
    JOBFLOWTRACK_EMAIL_POLL_INTERVAL=5

CMD ["python", "-m", "email_agent.monitor"]
