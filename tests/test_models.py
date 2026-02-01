"""Unit tests for SQLAlchemy ORM models."""

from datetime import date, datetime

from sqlalchemy.orm import Session

from db.models import Job, StatusHistory, ATSScore, Resume, Email, Draft, Contact, job_contacts_table


class TestJobModel:
    """Tests for the Job model."""

    def test_create_job(self, db_session: Session) -> None:
        job = Job(
            company="Acme Corp",
            position="Security Engineer",
            source="linkedin",
            date_applied=date(2026, 1, 15),
        )
        db_session.add(job)
        db_session.commit()

        assert job.id is not None
        assert job.company == "Acme Corp"
        assert job.position == "Security Engineer"
        assert job.source == "linkedin"
        assert job.status == "applied"  # default
        assert job.created_at is not None

    def test_create_job_full_fields(self, db_session: Session) -> None:
        job = Job(
            company="BigTech",
            position="Cloud Architect",
            job_url="https://bigtech.com/jobs/1",
            source="company_website",
            source_detail="Applied via careers page",
            status="screening",
            date_applied=date(2026, 1, 10),
            salary_min=180000,
            salary_max=250000,
            location="San Francisco, CA",
            work_type="hybrid",
            notes="On-site 3 days/week",
            jd_text="Full job description here...",
            jd_file_path="/jds/bigtech_cloud_arch.pdf",
            resume_used="Cloud_Architect_v1",
            cover_letter="Dear Hiring Manager...",
        )
        db_session.add(job)
        db_session.commit()

        assert job.id is not None
        assert job.salary_min == 180000
        assert job.salary_max == 250000
        assert job.work_type == "hybrid"
        assert job.jd_text.startswith("Full job")

    def test_read_job(self, db_session: Session) -> None:
        job = Job(company="ReadTest", position="Tester", source="indeed", date_applied=date(2026, 1, 1))
        db_session.add(job)
        db_session.commit()

        fetched = db_session.query(Job).filter(Job.company == "ReadTest").first()
        assert fetched is not None
        assert fetched.position == "Tester"

    def test_update_job(self, db_session: Session) -> None:
        job = Job(company="UpdateCo", position="Dev", source="other", date_applied=date(2026, 1, 5))
        db_session.add(job)
        db_session.commit()

        job.status = "interview"
        job.notes = "Went well"
        db_session.commit()

        fetched = db_session.query(Job).filter(Job.id == job.id).first()
        assert fetched.status == "interview"
        assert fetched.notes == "Went well"

    def test_delete_job(self, db_session: Session) -> None:
        job = Job(company="DeleteCo", position="Gone", source="recruiter", date_applied=date(2026, 1, 3))
        db_session.add(job)
        db_session.commit()
        job_id = job.id

        db_session.delete(job)
        db_session.commit()

        assert db_session.query(Job).filter(Job.id == job_id).first() is None

    def test_job_status_default(self, db_session: Session) -> None:
        job = Job(company="Defaults", position="Test", source="other", date_applied=date(2026, 1, 1))
        db_session.add(job)
        db_session.commit()
        assert job.status == "applied"

    def test_job_nullable_fields(self, db_session: Session) -> None:
        job = Job(company="Minimal", position="Entry", source="other", date_applied=date(2026, 1, 1))
        db_session.add(job)
        db_session.commit()

        assert job.job_url is None
        assert job.salary_min is None
        assert job.salary_max is None
        assert job.work_type is None
        assert job.notes is None
        assert job.jd_text is None


class TestStatusHistoryModel:
    """Tests for the StatusHistory model."""

    def test_create_status_history(self, db_session: Session) -> None:
        job = Job(company="StatusCo", position="Test", source="other", date_applied=date(2026, 1, 1))
        db_session.add(job)
        db_session.commit()

        history = StatusHistory(
            job_id=job.id,
            old_status="applied",
            new_status="screening",
            notes="Initial call scheduled",
        )
        db_session.add(history)
        db_session.commit()

        assert history.id is not None
        assert history.old_status == "applied"
        assert history.new_status == "screening"
        assert history.changed_at is not None

    def test_cascade_delete(self, db_session: Session) -> None:
        job = Job(company="CascadeCo", position="Test", source="other", date_applied=date(2026, 1, 1))
        db_session.add(job)
        db_session.commit()

        history = StatusHistory(job_id=job.id, old_status=None, new_status="applied")
        db_session.add(history)
        db_session.commit()
        history_id = history.id

        db_session.delete(job)
        db_session.commit()

        assert db_session.query(StatusHistory).filter(StatusHistory.id == history_id).first() is None

    def test_job_relationship(self, db_session: Session) -> None:
        job = Job(company="RelCo", position="Test", source="other", date_applied=date(2026, 1, 1))
        db_session.add(job)
        db_session.commit()

        h1 = StatusHistory(job_id=job.id, old_status=None, new_status="applied")
        h2 = StatusHistory(job_id=job.id, old_status="applied", new_status="interview")
        db_session.add_all([h1, h2])
        db_session.commit()

        db_session.refresh(job)
        assert len(job.status_history) == 2


class TestATSScoreModel:
    """Tests for the ATSScore model."""

    def test_create_ats_score(self, db_session: Session) -> None:
        job = Job(company="ScoreCo", position="Test", source="other", date_applied=date(2026, 1, 1))
        db_session.add(job)
        db_session.commit()

        score = ATSScore(
            job_id=job.id,
            resume_path="/resumes/test.pdf",
            overall_score=85.5,
            keyword_score=90.0,
            format_score=80.0,
            skills_matched='["Python", "AWS"]',
            skills_missing='["Kubernetes"]',
        )
        db_session.add(score)
        db_session.commit()

        assert score.id is not None
        assert score.overall_score == 85.5


class TestResumeModel:
    """Tests for the Resume model."""

    def test_create_resume(self, db_session: Session) -> None:
        resume = Resume(
            name="Security_Architect_v3",
            file_path="/resumes/sec_arch_v3.pdf",
            is_master=True,
        )
        db_session.add(resume)
        db_session.commit()

        assert resume.id is not None
        assert resume.is_master is True

    def test_resume_default_not_master(self, db_session: Session) -> None:
        resume = Resume(name="Test", file_path="/test.pdf")
        db_session.add(resume)
        db_session.commit()
        assert resume.is_master is False


class TestEmailModel:
    """Tests for the Email model."""

    def test_create_email(self, db_session: Session) -> None:
        email = Email(
            message_id="msg_001",
            from_address="recruiter@bigco.com",
            from_name="Jane Recruiter",
            subject="Interview Invitation",
            received_at=datetime(2026, 1, 20, 14, 30),
            email_type="interview_invite",
        )
        db_session.add(email)
        db_session.commit()

        assert email.id is not None
        assert email.is_read is False
        assert email.notified is False


class TestDraftModel:
    """Tests for the Draft model."""

    def test_create_draft(self, db_session: Session) -> None:
        email = Email(
            message_id="msg_draft_001",
            from_address="hr@co.com",
            received_at=datetime(2026, 1, 22, 10, 0),
        )
        db_session.add(email)
        db_session.commit()

        draft = Draft(
            email_id=email.id,
            draft_text="Thank you for reaching out...",
            status="pending",
        )
        db_session.add(draft)
        db_session.commit()

        assert draft.id is not None
        assert draft.status == "pending"


class TestContactModel:
    """Tests for the Contact model and job_contacts relationship."""

    def test_create_contact(self, db_session: Session) -> None:
        contact = Contact(
            name="John Recruiter",
            email="john@staffing.com",
            company="StaffingCo",
            role="recruiter",
            linkedin="https://linkedin.com/in/john",
        )
        db_session.add(contact)
        db_session.commit()

        assert contact.id is not None
        assert contact.role == "recruiter"

    def test_job_contact_association(self, db_session: Session) -> None:
        job = Job(company="AssocCo", position="Test", source="recruiter", date_applied=date(2026, 1, 1))
        contact = Contact(name="Bob", email="bob@agency.com", role="recruiter")
        db_session.add_all([job, contact])
        db_session.commit()

        # Associate via the relationship
        job.contacts.append(contact)
        db_session.commit()

        db_session.refresh(job)
        assert len(job.contacts) == 1
        assert job.contacts[0].name == "Bob"

        db_session.refresh(contact)
        assert len(contact.jobs) == 1
