# 🦅 JobFlowTrack

**Intelligent Job Application Tracker** with ATS resume scoring, email monitoring, and analytics.

---

## Overview

JobFlowTrack is a self-hosted job search management system with three integrated components:

| Component | Description |
|-----------|-------------|
| **Dashboard** | Streamlit web UI for tracking applications, viewing analytics, managing resumes |
| **ATS Scorer** | AI-powered resume analyzer — scores your resume against job descriptions (0-100) with actionable suggestions |
| **Email Agent** | Monitors a dedicated Gmail inbox for recruiter responses, classifies emails, drafts replies. **Read-only** — never sends. |

### Architecture

```
                      ┌─────────────┐
Jay (Browser)  ──────►│  Streamlit   │
                      │  Dashboard   │
                      └──────┬───────┘
                             │ HTTP
                      ┌──────▼───────┐      ┌──────────────┐
                      │   FastAPI    │◄────►│  Email Agent  │
                      │   Backend    │      │  (APScheduler)│
                      └──────┬───────┘      └──────┬───────┘
                             │                     │
                      ┌──────▼───────┐      ┌──────▼───────┐
                      │   SQLite DB  │      │  Gmail API   │
                      │              │      │  (read-only) │
                      └──────────────┘      └──────────────┘
                             │
                   ┌─────────┼─────────┐
                   ▼         ▼         ▼
              ATS Scorer  Contacts   Analytics
           (spaCy + LLM)
```

### Key Features

- **Job Tracking** — Full CRUD with status pipeline (applied → screening → interview → offer/rejected)
- **ATS Scoring** — Keyword matching (TF-IDF + fuzzy), format checking, LLM deep analysis, security-domain aware
- **Email Monitoring** — Gmail API integration with classification (recruiter reply, interview invite, rejection)
- **Draft Replies** — AI-generated response drafts (never auto-sent)
- **Analytics** — Application funnel, source effectiveness, response rates, weekly trends
- **CSV Export** — Export all application data with ATS scores
- **Contact Management** — Track recruiters and hiring managers linked to applications
- **Multi-LLM Support** — Gemini (default), Claude, OpenAI, Ollama (local)

---

## Quick Start (Local Development)

### Prerequisites

- Python 3.11+
- pip

### 1. Clone and Setup

```bash
cd jobflowtrack
python -m venv venv
source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env — at minimum set:
#   JOBFLOWTRACK_GEMINI_API_KEY (for ATS scoring LLM features)
#   JOBFLOWTRACK_GMAIL_CLIENT_ID/SECRET (for email monitoring)
#   JOBFLOWTRACK_EMAIL_ADDRESS (your job search email)
```

### 3. Run the API

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

API docs: http://localhost:8000/docs  
Health check: http://localhost:8000/health

### 4. Run the Dashboard

```bash
streamlit run dashboard/app.py --server.port 8501
```

Dashboard: http://localhost:8501

### 5. Run Tests

```bash
python -m pytest tests/ -v --tb=short
```

---

## Docker Deployment

### Build and Run

```bash
# Start all services (API + Dashboard + Email Agent)
docker-compose up --build -d

# View logs
docker-compose logs -f

# Stop
docker-compose down
```

### Services

| Service | Port | Description |
|---------|------|-------------|
| `api` | 8000 | FastAPI backend |
| `dashboard` | 8501 | Streamlit UI |
| `email-agent` | — | Background email poller |

### Volumes

| Volume | Purpose |
|--------|---------|
| `jobflowtrack-data` | SQLite database |
| `jobflowtrack-resumes` | Uploaded resume PDFs |
| `jobflowtrack-backups` | Database backups |
| `jobflowtrack-logs` | Application logs |

### Health Checks

Docker Compose includes health checks for all services. The dashboard waits for the API to be healthy before starting.

---

## Gmail OAuth Setup

The email agent requires Gmail API access (read-only).

### 1. Create Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or use existing)
3. Enable the **Gmail API**

### 2. Create OAuth2 Credentials

1. Go to **APIs & Services → Credentials**
2. Click **Create Credentials → OAuth 2.0 Client ID**
3. Application type: **Desktop app**
4. Download the JSON credentials

### 3. Configure

Add to your `.env`:

```env
JOBFLOWTRACK_GMAIL_CLIENT_ID=your-client-id
JOBFLOWTRACK_GMAIL_CLIENT_SECRET=your-client-secret
JOBFLOWTRACK_EMAIL_ADDRESS=your-job-email@gmail.com
```

### 4. First-Time Authorization

The first time the email agent connects, it will open a browser for OAuth consent. Grant **read-only** access (gmail.readonly scope). The token is stored locally and refreshes automatically.

**Security:** The agent only requests `gmail.readonly` scope — it cannot send, delete, or modify emails.

---

## Configuration Reference

All configuration is via environment variables prefixed `JOBFLOWTRACK_`. See [`.env.example`](.env.example) for the complete list.

### Core

| Variable | Description | Default |
|----------|-------------|---------|
| `JOBFLOWTRACK_DATABASE_URL` | SQLAlchemy DB URL | `sqlite:///./jobflowtrack.db` |
| `JOBFLOWTRACK_API_HOST` | API bind address | `0.0.0.0` |
| `JOBFLOWTRACK_API_PORT` | API port | `8000` |
| `JOBFLOWTRACK_DASHBOARD_PORT` | Dashboard port | `8501` |
| `JOBFLOWTRACK_RESUME_DIR` | Resume storage directory | `./resumes` |

### LLM

| Variable | Description | Default |
|----------|-------------|---------|
| `JOBFLOWTRACK_LLM_PROVIDER` | LLM backend: gemini, claude, openai, ollama | `gemini` |
| `JOBFLOWTRACK_LLM_MODEL` | Model name | `gemini-2.0-flash` |
| `JOBFLOWTRACK_GEMINI_API_KEY` | Gemini API key | — |
| `JOBFLOWTRACK_ANTHROPIC_API_KEY` | Claude API key | — |
| `JOBFLOWTRACK_OPENAI_API_KEY` | OpenAI API key | — |
| `JOBFLOWTRACK_OLLAMA_BASE_URL` | Ollama server URL | `http://localhost:11434` |

### Email

| Variable | Description | Default |
|----------|-------------|---------|
| `JOBFLOWTRACK_EMAIL_ADDRESS` | Gmail address to monitor | — |
| `JOBFLOWTRACK_GMAIL_CLIENT_ID` | OAuth2 client ID | — |
| `JOBFLOWTRACK_GMAIL_CLIENT_SECRET` | OAuth2 client secret | — |
| `JOBFLOWTRACK_EMAIL_POLL_INTERVAL` | Poll interval (minutes) | `5` |
| `JOBFLOWTRACK_CLAWDBOT_WEBHOOK_URL` | WhatsApp notification webhook | — |

### Logging

| Variable | Description | Default |
|----------|-------------|---------|
| `JOBFLOWTRACK_LOG_LEVEL` | DEBUG, INFO, WARNING, ERROR | `INFO` |
| `JOBFLOWTRACK_LOG_FILE` | Log file path (enables rotation) | *(stdout only)* |
| `JOBFLOWTRACK_LOG_JSON` | JSON log format | `true` |

### Rate Limiting

| Variable | Description | Default |
|----------|-------------|---------|
| `JOBFLOWTRACK_RATE_LIMIT_DEFAULT` | Default API limit | `60/minute` |
| `JOBFLOWTRACK_RATE_LIMIT_SCORING` | Scoring endpoint limit | `10/minute` |

### Backup

| Variable | Description | Default |
|----------|-------------|---------|
| `JOBFLOWTRACK_BACKUP_DIR` | Backup directory | `./backups` |
| `JOBFLOWTRACK_BACKUP_RETENTION` | Max backups to keep | `30` |

---

## API Documentation

Interactive API docs are available at:

- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc

### Key Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Liveness check |
| `GET` | `/ready` | Readiness check (DB, Gmail, LLM) |
| `POST` | `/api/v1/jobs/` | Create job application |
| `GET` | `/api/v1/jobs/` | List jobs (filterable, paginated) |
| `POST` | `/api/v1/scoring/score` | Score resume vs JD |
| `GET` | `/api/v1/emails/` | List monitored emails |
| `GET` | `/api/v1/analytics/summary` | Application analytics |
| `GET` | `/api/v1/jobs/export/csv` | Export all data as CSV |

---

## Database Backup

### Manual Backup

```bash
./scripts/backup_db.sh
```

### Cron Schedule (recommended)

```bash
# Daily at 2 AM
0 2 * * * /path/to/jobflowtrack/scripts/backup_db.sh
```

The script:
- Creates timestamped SQLite backups using the SQLite backup API
- Supports configurable backup directory and retention
- Automatically removes old backups beyond the retention count

---

## Running Tests

```bash
# All tests
python -m pytest tests/ -v --tb=short

# With coverage
python -m pytest tests/ --cov=api --cov=db --cov=scoring --cov-report=term-missing

# Single test file
python -m pytest tests/test_phase5.py -v
```

---

## Project Status

- [x] **Phase 1** — Foundation (CRUD, Dashboard, LLM abstraction, Docker)
- [x] **Phase 2** — ATS Resume Scorer (spaCy + LLM, security-domain aware)
- [x] **Phase 3** — Email Monitor (Gmail API, classification, WhatsApp notifications)
- [x] **Phase 4** — Intelligence (drafts, analytics, contacts, CSV export)
- [x] **Phase 5** — Hardening & Deployment (logging, error handling, health checks, rate limiting, backup, Docker)

---

## License

Private project. All rights reserved.
