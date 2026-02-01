"""Unit tests for Pydantic request/response schemas."""

import pytest
from datetime import date, datetime
from pydantic import ValidationError

from api.schemas.job import (
    JobCreate,
    JobUpdate,
    JobResponse,
    JobListResponse,
    JobStatus,
    JobSource,
    WorkType,
    StatusHistoryCreate,
    StatusHistoryResponse,
)


class TestJobCreate:
    """Tests for JobCreate schema validation."""

    def test_valid_full_job(self) -> None:
        job = JobCreate(
            company="Acme Corp",
            position="Security Architect",
            job_url="https://acme.com/jobs/123",
            source=JobSource.linkedin,
            source_detail="Found via recruiter Jane",
            status=JobStatus.applied,
            date_applied=date(2026, 1, 15),
            salary_min=150000,
            salary_max=200000,
            location="Austin, TX",
            work_type=WorkType.remote,
            notes="Great company",
            jd_text="Full JD text...",
            resume_used="v3",
        )
        assert job.company == "Acme Corp"
        assert job.source == JobSource.linkedin
        assert job.status == JobStatus.applied

    def test_valid_minimal_job(self) -> None:
        job = JobCreate(
            company="TechCo",
            position="Dev",
            source=JobSource.company_website,
            date_applied=date(2026, 1, 20),
        )
        assert job.status == JobStatus.applied  # default
        assert job.salary_min is None
        assert job.work_type is None

    def test_missing_company(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            JobCreate(
                position="Dev",
                source="linkedin",
                date_applied="2026-01-20",
            )
        errors = exc_info.value.errors()
        assert any(e["loc"] == ("company",) for e in errors)

    def test_missing_position(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            JobCreate(
                company="Co",
                source="linkedin",
                date_applied="2026-01-20",
            )
        assert any(e["loc"] == ("position",) for e in exc_info.value.errors())

    def test_missing_source(self) -> None:
        with pytest.raises(ValidationError):
            JobCreate(
                company="Co",
                position="Dev",
                date_applied="2026-01-20",
            )

    def test_missing_date_applied(self) -> None:
        with pytest.raises(ValidationError):
            JobCreate(
                company="Co",
                position="Dev",
                source="linkedin",
            )

    def test_empty_company(self) -> None:
        with pytest.raises(ValidationError):
            JobCreate(
                company="",
                position="Dev",
                source="linkedin",
                date_applied="2026-01-20",
            )

    def test_invalid_source(self) -> None:
        with pytest.raises(ValidationError):
            JobCreate(
                company="Co",
                position="Dev",
                source="invalid_source",
                date_applied="2026-01-20",
            )

    def test_invalid_status(self) -> None:
        with pytest.raises(ValidationError):
            JobCreate(
                company="Co",
                position="Dev",
                source="linkedin",
                date_applied="2026-01-20",
                status="invalid_status",
            )

    def test_invalid_work_type(self) -> None:
        with pytest.raises(ValidationError):
            JobCreate(
                company="Co",
                position="Dev",
                source="linkedin",
                date_applied="2026-01-20",
                work_type="teleport",
            )

    def test_salary_max_less_than_min(self) -> None:
        with pytest.raises(ValidationError, match="salary_max"):
            JobCreate(
                company="Co",
                position="Dev",
                source="linkedin",
                date_applied="2026-01-20",
                salary_min=200000,
                salary_max=100000,
            )

    def test_negative_salary(self) -> None:
        with pytest.raises(ValidationError):
            JobCreate(
                company="Co",
                position="Dev",
                source="linkedin",
                date_applied="2026-01-20",
                salary_min=-1,
            )

    def test_all_valid_sources(self) -> None:
        for src in JobSource:
            job = JobCreate(
                company="Co",
                position="Dev",
                source=src,
                date_applied=date(2026, 1, 1),
            )
            assert job.source == src

    def test_all_valid_statuses(self) -> None:
        for status in JobStatus:
            job = JobCreate(
                company="Co",
                position="Dev",
                source="linkedin",
                date_applied=date(2026, 1, 1),
                status=status,
            )
            assert job.status == status

    def test_date_as_string(self) -> None:
        """Pydantic should parse date strings."""
        job = JobCreate(
            company="Co",
            position="Dev",
            source="linkedin",
            date_applied="2026-01-15",
        )
        assert job.date_applied == date(2026, 1, 15)


class TestJobUpdate:
    """Tests for JobUpdate schema (partial updates)."""

    def test_empty_update(self) -> None:
        update = JobUpdate()
        # All fields should be None / unset
        data = update.model_dump(exclude_unset=True)
        assert data == {}

    def test_partial_update(self) -> None:
        update = JobUpdate(status=JobStatus.interview, notes="Good call")
        data = update.model_dump(exclude_unset=True)
        assert data == {"status": JobStatus.interview, "notes": "Good call"}

    def test_salary_validation(self) -> None:
        with pytest.raises(ValidationError, match="salary_max"):
            JobUpdate(salary_min=200000, salary_max=100000)


class TestJobResponse:
    """Tests for JobResponse schema."""

    def test_from_orm_data(self) -> None:
        now = datetime.utcnow()
        resp = JobResponse(
            id=1,
            company="Co",
            position="Dev",
            job_url=None,
            source="linkedin",
            source_detail=None,
            status="applied",
            date_applied=date(2026, 1, 1),
            date_updated=None,
            salary_min=None,
            salary_max=None,
            location=None,
            work_type=None,
            notes=None,
            jd_text=None,
            jd_file_path=None,
            resume_used=None,
            cover_letter=None,
            created_at=now,
            updated_at=now,
            status_history=[],
        )
        assert resp.id == 1
        assert resp.status_history == []


class TestJobListResponse:
    """Tests for JobListResponse schema."""

    def test_empty_list(self) -> None:
        resp = JobListResponse(jobs=[], total=0, page=1, per_page=20)
        assert resp.total == 0
        assert len(resp.jobs) == 0


class TestStatusHistoryCreate:
    """Tests for StatusHistoryCreate schema."""

    def test_valid_status_change(self) -> None:
        sh = StatusHistoryCreate(new_status=JobStatus.interview, notes="Round 1")
        assert sh.new_status == JobStatus.interview

    def test_missing_new_status(self) -> None:
        with pytest.raises(ValidationError):
            StatusHistoryCreate()

    def test_invalid_new_status(self) -> None:
        with pytest.raises(ValidationError):
            StatusHistoryCreate(new_status="does_not_exist")


class TestStatusHistoryResponse:
    """Tests for StatusHistoryResponse schema."""

    def test_from_data(self) -> None:
        resp = StatusHistoryResponse(
            id=1,
            job_id=10,
            old_status="applied",
            new_status="screening",
            changed_at=datetime.utcnow(),
            notes=None,
        )
        assert resp.job_id == 10


class TestEnumValues:
    """Verify all expected enum values exist."""

    def test_job_status_values(self) -> None:
        expected = {
            "applied", "screening", "phone_screen", "interview",
            "technical", "final", "offer", "rejected", "withdrawn", "ghosted",
        }
        assert {s.value for s in JobStatus} == expected

    def test_job_source_values(self) -> None:
        expected = {
            "company_website", "linkedin", "recruiter", "referral", "indeed", "other",
        }
        assert {s.value for s in JobSource} == expected

    def test_work_type_values(self) -> None:
        expected = {"remote", "hybrid", "onsite"}
        assert {w.value for w in WorkType} == expected
