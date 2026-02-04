"""Phase 5 tests — Hardening & Deployment.

Tests for:
- Health check endpoints (/health, /ready)
- Global error handling (structured error responses)
- Rate limiting middleware
- Structured logging
- Backup script logic
- Configuration (new settings)
"""

import json
import logging
import os
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient


# ═══════════════════════════════════════════════════════════════════════
# Health Check Tests
# ═══════════════════════════════════════════════════════════════════════


class TestHealthEndpoints:
    """Tests for /health and /ready endpoints."""

    def test_health_returns_200(self, client: TestClient):
        """GET /health returns 200 with status healthy."""
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert "version" in data
        assert "uptime_seconds" in data
        assert "timestamp" in data

    def test_health_has_version(self, client: TestClient):
        """Health response includes version string."""
        resp = client.get("/health")
        data = resp.json()
        assert data["version"] == "1.0.0"

    def test_health_uptime_positive(self, client: TestClient):
        """Uptime should be >= 0."""
        resp = client.get("/health")
        data = resp.json()
        assert data["uptime_seconds"] >= 0

    def test_health_timestamp_is_iso(self, client: TestClient):
        """Timestamp should be valid ISO 8601."""
        resp = client.get("/health")
        data = resp.json()
        # Should not raise
        datetime.fromisoformat(data["timestamp"])

    def test_ready_returns_200(self, client: TestClient):
        """GET /ready returns 200 with readiness checks."""
        resp = client.get("/ready")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ready"
        assert "checks" in data
        assert "database" in data["checks"]

    def test_ready_database_check(self, client: TestClient):
        """Readiness check includes database status."""
        resp = client.get("/ready")
        data = resp.json()
        assert data["checks"]["database"]["status"] == "ok"

    def test_ready_has_version_and_uptime(self, client: TestClient):
        """Ready response includes version and uptime."""
        resp = client.get("/ready")
        data = resp.json()
        assert "version" in data
        assert "uptime_seconds" in data

    def test_ready_includes_llm_check(self, client: TestClient):
        """Ready response includes LLM provider check."""
        resp = client.get("/ready")
        data = resp.json()
        assert "llm" in data["checks"]

    def test_ready_includes_gmail_check(self, client: TestClient):
        """Ready response includes Gmail check."""
        resp = client.get("/ready")
        data = resp.json()
        assert "gmail" in data["checks"]


# ═══════════════════════════════════════════════════════════════════════
# Error Handling Tests
# ═══════════════════════════════════════════════════════════════════════


class TestErrorHandlers:
    """Tests for global error handling and structured error responses."""

    def test_404_returns_structured_error(self, client: TestClient):
        """404 errors return structured JSON with error, detail, status_code."""
        resp = client.get("/api/v1/jobs/99999")
        assert resp.status_code == 404
        data = resp.json()
        assert "error" in data
        assert "detail" in data
        assert data["status_code"] == 404
        assert "timestamp" in data
        assert "path" in data

    def test_404_error_has_path(self, client: TestClient):
        """Error response includes the request path."""
        resp = client.get("/api/v1/jobs/99999")
        data = resp.json()
        assert "/api/v1/jobs/99999" in data["path"]

    def test_validation_error_structured(self, client: TestClient):
        """Validation errors return structured format."""
        # Missing required fields
        resp = client.post("/api/v1/jobs/", json={})
        assert resp.status_code == 422
        data = resp.json()
        assert data["status_code"] == 422
        assert "error" in data
        assert data["error"] == "Validation Error"

    def test_method_not_allowed(self, client: TestClient):
        """405 Method Not Allowed returns structured error."""
        resp = client.patch("/health")
        assert resp.status_code in (405, 404)  # May vary by FastAPI version
        data = resp.json()
        assert "error" in data or "detail" in data

    def test_root_endpoint(self, client: TestClient):
        """Root endpoint returns app info with health links."""
        resp = client.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["app"] == "JobFlowTrack"
        assert data["version"] == "1.0.0"
        assert "health" in data
        assert "ready" in data

    def test_nonexistent_scoring_job_404(self, client: TestClient):
        """Scoring a non-existent job returns 404."""
        resp = client.post("/api/v1/scoring/score", json={
            "job_id": 99999,
            "resume_text": "test resume",
        })
        assert resp.status_code == 404
        data = resp.json()
        assert data["status_code"] == 404


# ═══════════════════════════════════════════════════════════════════════
# Rate Limiting Tests
# ═══════════════════════════════════════════════════════════════════════


class TestRateLimiter:
    """Tests for rate limiting middleware."""

    def test_parse_rate_limit_minute(self):
        """Parse '60/minute' rate limit string."""
        from api.rate_limiter import parse_rate_limit

        capacity, rate = parse_rate_limit("60/minute")
        assert capacity == 60
        assert rate == pytest.approx(1.0, abs=0.01)

    def test_parse_rate_limit_hour(self):
        """Parse '100/hour' rate limit string."""
        from api.rate_limiter import parse_rate_limit

        capacity, rate = parse_rate_limit("100/hour")
        assert capacity == 100
        assert rate == pytest.approx(100 / 3600, abs=0.001)

    def test_parse_rate_limit_second(self):
        """Parse '5/second' rate limit string."""
        from api.rate_limiter import parse_rate_limit

        capacity, rate = parse_rate_limit("5/second")
        assert capacity == 5
        assert rate == pytest.approx(5.0, abs=0.01)

    def test_parse_invalid_format(self):
        """Invalid format raises ValueError."""
        from api.rate_limiter import parse_rate_limit

        with pytest.raises(ValueError):
            parse_rate_limit("invalid")

    def test_parse_invalid_period(self):
        """Invalid period raises ValueError."""
        from api.rate_limiter import parse_rate_limit

        with pytest.raises(ValueError):
            parse_rate_limit("10/week")

    def test_token_bucket_allows_requests(self):
        """Token bucket allows requests within capacity."""
        from api.rate_limiter import TokenBucket

        bucket = TokenBucket(capacity=5, refill_rate=1.0)
        for _ in range(5):
            assert bucket.consume() is True

    def test_token_bucket_blocks_excess(self):
        """Token bucket blocks requests exceeding capacity."""
        from api.rate_limiter import TokenBucket

        bucket = TokenBucket(capacity=2, refill_rate=0.001)
        assert bucket.consume() is True
        assert bucket.consume() is True
        assert bucket.consume() is False

    def test_token_bucket_refills(self):
        """Token bucket refills over time."""
        from api.rate_limiter import TokenBucket

        bucket = TokenBucket(capacity=1, refill_rate=1000.0)  # Very fast refill
        assert bucket.consume() is True
        assert bucket.consume() is False
        time.sleep(0.01)  # Wait for refill
        assert bucket.consume() is True


# ═══════════════════════════════════════════════════════════════════════
# Structured Logging Tests
# ═══════════════════════════════════════════════════════════════════════


class TestStructuredLogging:
    """Tests for JSON logging configuration."""

    def test_json_formatter_output(self):
        """JSONFormatter produces valid JSON."""
        from config.logging import JSONFormatter

        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Test message",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        data = json.loads(output)
        assert data["level"] == "INFO"
        assert data["message"] == "Test message"
        assert data["logger"] == "test"
        assert "timestamp" in data

    def test_json_formatter_with_exception(self):
        """JSONFormatter includes exception details."""
        from config.logging import JSONFormatter

        formatter = JSONFormatter()
        try:
            raise ValueError("test error")
        except ValueError:
            import sys
            exc_info = sys.exc_info()
            record = logging.LogRecord(
                name="test",
                level=logging.ERROR,
                pathname="test.py",
                lineno=1,
                msg="Error occurred",
                args=(),
                exc_info=exc_info,
            )
            output = formatter.format(record)
            data = json.loads(output)
            assert "exception" in data
            assert data["exception"]["type"] == "ValueError"
            assert "test error" in data["exception"]["message"]

    def test_json_formatter_extra_fields(self):
        """JSONFormatter includes extra fields when present."""
        from config.logging import JSONFormatter

        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Request",
            args=(),
            exc_info=None,
        )
        record.method = "GET"
        record.path = "/health"
        record.status_code = 200
        record.duration_ms = 12.5

        output = formatter.format(record)
        data = json.loads(output)
        assert data["method"] == "GET"
        assert data["path"] == "/health"
        assert data["status_code"] == 200
        assert data["duration_ms"] == 12.5

    def test_setup_logging_configures_root(self):
        """setup_logging sets root logger level."""
        from config.logging import setup_logging

        setup_logging(level="WARNING", json_format=False)
        root = logging.getLogger()
        assert root.level == logging.WARNING
        # Reset
        setup_logging(level="INFO", json_format=True)

    def test_setup_logging_with_file(self):
        """setup_logging creates file handler when log_file specified."""
        from config.logging import setup_logging

        with tempfile.NamedTemporaryFile(suffix=".log", delete=False) as f:
            log_path = f.name

        try:
            setup_logging(level="DEBUG", log_file=log_path, json_format=True)
            root = logging.getLogger()
            file_handlers = [
                h for h in root.handlers
                if hasattr(h, "baseFilename")
            ]
            assert len(file_handlers) >= 1
        finally:
            # Reset and cleanup
            setup_logging(level="INFO", json_format=True)
            os.unlink(log_path)


# ═══════════════════════════════════════════════════════════════════════
# Backup Script Tests
# ═══════════════════════════════════════════════════════════════════════


class TestBackupScript:
    """Tests for the database backup script."""

    def test_backup_script_exists_and_executable(self):
        """Backup script exists and is executable."""
        script = Path(__file__).resolve().parent.parent / "scripts" / "backup_db.sh"
        assert script.exists(), f"Backup script not found: {script}"
        assert os.access(script, os.X_OK), "Backup script is not executable"

    def test_backup_creates_file(self):
        """Backup script creates a timestamped backup file."""
        project_dir = Path(__file__).resolve().parent.parent
        script = project_dir / "scripts" / "backup_db.sh"

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            backup_dir = os.path.join(tmpdir, "backups")

            # Create a dummy SQLite DB
            import sqlite3
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
            conn.execute("INSERT INTO test VALUES (1)")
            conn.commit()
            conn.close()

            env = os.environ.copy()
            env["JOBFLOWTRACK_DATABASE_URL"] = f"sqlite:///{db_path}"
            env["JOBFLOWTRACK_BACKUP_DIR"] = backup_dir
            env["JOBFLOWTRACK_BACKUP_RETENTION"] = "5"

            result = subprocess.run(
                [str(script)],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )

            assert result.returncode == 0, f"Backup failed: {result.stderr}"
            assert os.path.isdir(backup_dir)

            backups = list(Path(backup_dir).glob("jobflowtrack_*.db"))
            assert len(backups) == 1

    def test_backup_retention(self):
        """Backup script enforces retention policy."""
        project_dir = Path(__file__).resolve().parent.parent
        script = project_dir / "scripts" / "backup_db.sh"

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            backup_dir = os.path.join(tmpdir, "backups")
            os.makedirs(backup_dir)

            # Create dummy DB
            import sqlite3
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
            conn.commit()
            conn.close()

            # Create 3 old backups
            for i in range(3):
                old_file = os.path.join(backup_dir, f"jobflowtrack_2026010{i}_000000.db")
                with open(old_file, "w") as f:
                    f.write("old")

            env = os.environ.copy()
            env["JOBFLOWTRACK_DATABASE_URL"] = f"sqlite:///{db_path}"
            env["JOBFLOWTRACK_BACKUP_DIR"] = backup_dir
            env["JOBFLOWTRACK_BACKUP_RETENTION"] = "2"  # Keep only 2

            result = subprocess.run(
                [str(script)],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )

            assert result.returncode == 0, f"Backup failed: {result.stderr}"

            backups = list(Path(backup_dir).glob("jobflowtrack_*.db"))
            assert len(backups) == 2, f"Expected 2 backups, got {len(backups)}: {backups}"

    def test_backup_missing_db_fails(self):
        """Backup script exits with error if DB file doesn't exist."""
        project_dir = Path(__file__).resolve().parent.parent
        script = project_dir / "scripts" / "backup_db.sh"

        with tempfile.TemporaryDirectory() as tmpdir:
            env = os.environ.copy()
            env["JOBFLOWTRACK_DATABASE_URL"] = f"sqlite:///{tmpdir}/nonexistent.db"
            env["JOBFLOWTRACK_BACKUP_DIR"] = os.path.join(tmpdir, "backups")

            result = subprocess.run(
                [str(script)],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )

            assert result.returncode != 0


# ═══════════════════════════════════════════════════════════════════════
# Configuration Tests
# ═══════════════════════════════════════════════════════════════════════


class TestPhase5Configuration:
    """Tests for new Phase 5 settings fields."""

    def test_settings_has_log_level(self):
        """Settings includes log_level field."""
        from config.settings import Settings
        s = Settings()
        assert s.log_level == "INFO"

    def test_settings_has_log_file(self):
        """Settings includes log_file field."""
        from config.settings import Settings
        s = Settings()
        assert s.log_file == ""

    def test_settings_has_rate_limits(self):
        """Settings includes rate limiting fields."""
        from config.settings import Settings
        s = Settings()
        assert s.rate_limit_default == "60/minute"
        assert s.rate_limit_scoring == "10/minute"

    def test_settings_has_backup_config(self):
        """Settings includes backup fields."""
        from config.settings import Settings
        s = Settings()
        assert s.backup_dir == "./backups"
        assert s.backup_retention == 30

    def test_settings_has_log_json(self):
        """Settings includes JSON log format toggle."""
        from config.settings import Settings
        s = Settings()
        assert s.log_json is True

    def test_settings_has_email_poll_interval(self):
        """Settings includes email poll interval."""
        from config.settings import Settings
        s = Settings()
        assert s.email_poll_interval == 5


# ═══════════════════════════════════════════════════════════════════════
# API Version & Middleware Integration Tests
# ═══════════════════════════════════════════════════════════════════════


class TestAPIIntegration:
    """Integration tests for Phase 5 API features."""

    def test_root_has_health_links(self, client: TestClient):
        """Root endpoint includes links to health endpoints."""
        resp = client.get("/")
        data = resp.json()
        assert data["health"] == "/health"
        assert data["ready"] == "/ready"

    def test_api_version_is_1_0_0(self, client: TestClient):
        """API version should be 1.0.0 in Phase 5."""
        resp = client.get("/health")
        assert resp.json()["version"] == "1.0.0"

    def test_error_response_has_timestamp(self, client: TestClient):
        """All error responses include ISO timestamp."""
        resp = client.get("/api/v1/jobs/99999")
        data = resp.json()
        ts = data.get("timestamp", "")
        # Should parse as ISO datetime
        datetime.fromisoformat(ts)

    def test_docs_endpoint_available(self, client: TestClient):
        """OpenAPI docs should be available."""
        resp = client.get("/docs")
        assert resp.status_code == 200

    def test_health_and_ready_both_work(self, client: TestClient):
        """Both health endpoints return 200."""
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200
