# 🦅 JobHawk

**Intelligent Job Application Tracker** with ATS scoring and email monitoring.

## Quick Start

### 1. Setup

```bash
cd jobhawk
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your API keys
```

### 2. Run the API

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

API docs available at: http://localhost:8000/docs

### 3. Run the Dashboard

```bash
streamlit run dashboard/app.py --server.port 8501
```

Dashboard at: http://localhost:8501

### 4. Docker

```bash
docker-compose up --build
```

- API: http://localhost:8000
- Dashboard: http://localhost:8501

## Configuration

All config via environment variables prefixed `JOBHAWK_`. See `.env.example` for all options.

| Variable | Description | Default |
|----------|-------------|---------|
| `JOBHAWK_DATABASE_URL` | SQLAlchemy DB URL | `sqlite:///./jobhawk.db` |
| `JOBHAWK_EMAIL_ADDRESS` | Job search email | *(required)* |
| `JOBHAWK_LLM_PROVIDER` | LLM provider | `gemini` |
| `JOBHAWK_LLM_MODEL` | LLM model name | `gemini-2.0-flash` |
| `JOBHAWK_GEMINI_API_KEY` | Gemini API key | - |

## Running Tests

```bash
pytest tests/ -v --cov=api --cov=db --cov-report=term-missing
```

## Project Status

- [x] **Phase 1** — Foundation (CRUD, Dashboard, LLM abstraction, Docker)
- [ ] **Phase 2** — ATS Resume Scorer
- [ ] **Phase 3** — Email Monitor
- [ ] **Phase 4** — Intelligence (drafts, analytics, reminders)
- [ ] **Phase 5** — Hardening & Deployment
