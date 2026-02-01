"""Analytics endpoints — real metrics from job application data."""

from datetime import datetime, timedelta, date
from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, case
from sqlalchemy.orm import Session

from db.database import get_db
from db.models import Job, Email, StatusHistory, ATSScore

router = APIRouter(prefix="/analytics", tags=["analytics"])


# ── Status pipeline order for funnel ─────────────────────────────────────

STATUS_PIPELINE = [
    "applied", "screening", "phone_screen", "interview",
    "technical", "final", "offer",
]
TERMINAL_STATUSES = ["rejected", "withdrawn", "ghosted"]


@router.get("/summary")
def get_summary(db: Session = Depends(get_db)) -> dict:
    """Get key metric cards: total apps, response rate, avg days per stage."""
    total_apps = db.query(Job).count()

    # Response rate: jobs that progressed beyond "applied"
    responded = db.query(Job).filter(Job.status != "applied").count()
    response_rate = round((responded / total_apps * 100), 1) if total_apps > 0 else 0.0

    # Jobs with offers
    offers = db.query(Job).filter(Job.status == "offer").count()

    # Active applications (not terminal)
    active = db.query(Job).filter(
        Job.status.notin_(TERMINAL_STATUSES)
    ).count()

    # Average days per stage (from status_history)
    avg_days_per_stage = _calc_avg_days_per_stage(db)

    return {
        "total_applications": total_apps,
        "response_rate": response_rate,
        "offers": offers,
        "active_applications": active,
        "avg_days_per_stage": avg_days_per_stage,
    }


@router.get("/applications-per-week")
def applications_per_week(
    weeks: int = Query(12, ge=1, le=52, description="Number of weeks to look back"),
    db: Session = Depends(get_db),
) -> dict:
    """Applications submitted per week for bar chart."""
    cutoff = date.today() - timedelta(weeks=weeks)
    jobs = (
        db.query(Job)
        .filter(Job.date_applied >= cutoff)
        .all()
    )

    # Group by ISO week
    weekly: dict[str, int] = defaultdict(int)
    for job in jobs:
        d = job.date_applied
        if isinstance(d, datetime):
            d = d.date()
        # Week label: "YYYY-WNN"
        iso = d.isocalendar()
        week_label = f"{iso[0]}-W{iso[1]:02d}"
        weekly[week_label] += 1

    # Sort by week
    sorted_weeks = sorted(weekly.items())

    return {
        "weeks": [w[0] for w in sorted_weeks],
        "counts": [w[1] for w in sorted_weeks],
    }


@router.get("/status-funnel")
def status_funnel(db: Session = Depends(get_db)) -> dict:
    """Status funnel — how many jobs reached each pipeline stage."""
    funnel: dict[str, int] = {}

    for status in STATUS_PIPELINE:
        # Count jobs that have ever been in this status (via status_history)
        count = (
            db.query(StatusHistory)
            .filter(StatusHistory.new_status == status)
            .distinct(StatusHistory.job_id)
            .count()
        )
        funnel[status] = count

    # Also add terminal statuses
    for status in TERMINAL_STATUSES:
        count = db.query(Job).filter(Job.status == status).count()
        funnel[status] = count

    return {"funnel": funnel}


@router.get("/source-effectiveness")
def source_effectiveness(db: Session = Depends(get_db)) -> dict:
    """Which application sources get the best response rates."""
    sources = (
        db.query(
            Job.source,
            func.count(Job.id).label("total"),
        )
        .group_by(Job.source)
        .all()
    )

    result = []
    for source, total in sources:
        responded = (
            db.query(Job)
            .filter(Job.source == source, Job.status != "applied")
            .count()
        )
        rate = round((responded / total * 100), 1) if total > 0 else 0.0
        result.append({
            "source": source,
            "total": total,
            "responded": responded,
            "response_rate": rate,
        })

    return {"sources": result}


@router.get("/response-rate-over-time")
def response_rate_over_time(
    weeks: int = Query(12, ge=1, le=52, description="Number of weeks to look back"),
    db: Session = Depends(get_db),
) -> dict:
    """Response rate per week over time."""
    cutoff = date.today() - timedelta(weeks=weeks)
    jobs = (
        db.query(Job)
        .filter(Job.date_applied >= cutoff)
        .all()
    )

    # Group by week
    weekly_total: dict[str, int] = defaultdict(int)
    weekly_responded: dict[str, int] = defaultdict(int)

    for job in jobs:
        d = job.date_applied
        if isinstance(d, datetime):
            d = d.date()
        iso = d.isocalendar()
        week_label = f"{iso[0]}-W{iso[1]:02d}"
        weekly_total[week_label] += 1
        if job.status != "applied":
            weekly_responded[week_label] += 1

    sorted_weeks = sorted(weekly_total.keys())
    rates = []
    for w in sorted_weeks:
        total = weekly_total[w]
        responded = weekly_responded.get(w, 0)
        rate = round((responded / total * 100), 1) if total > 0 else 0.0
        rates.append(rate)

    return {
        "weeks": sorted_weeks,
        "rates": rates,
    }


@router.get("/follow-up-needed")
def follow_up_needed(
    stale_days: int = Query(7, ge=1, le=90, description="Days without activity to flag"),
    db: Session = Depends(get_db),
) -> dict:
    """Get jobs that need follow-up — stale in applied/screening with no recent email."""
    cutoff = datetime.utcnow() - timedelta(days=stale_days)

    # Jobs in applied or screening status
    stale_jobs = (
        db.query(Job)
        .filter(
            Job.status.in_(["applied", "screening"]),
            Job.date_applied <= cutoff.date(),
        )
        .all()
    )

    needs_follow_up = []
    for job in stale_jobs:
        # Check for recent email activity
        latest_email = (
            db.query(Email)
            .filter(Email.job_id == job.id)
            .order_by(Email.received_at.desc())
            .first()
        )

        has_recent_email = False
        if latest_email and latest_email.received_at:
            # Handle both timezone-aware and naive datetimes
            email_time = latest_email.received_at
            if email_time.tzinfo is not None:
                email_time = email_time.replace(tzinfo=None)
            has_recent_email = email_time > cutoff

        if not has_recent_email:
            days_since = (date.today() - job.date_applied).days if isinstance(job.date_applied, date) else stale_days
            needs_follow_up.append({
                "job_id": job.id,
                "company": job.company,
                "position": job.position,
                "status": job.status,
                "date_applied": str(job.date_applied),
                "days_since_applied": days_since,
                "last_email_date": str(latest_email.received_at) if latest_email else None,
            })

    return {
        "stale_days": stale_days,
        "count": len(needs_follow_up),
        "jobs": needs_follow_up,
    }


def _calc_avg_days_per_stage(db: Session) -> dict[str, float]:
    """Calculate average days spent in each pipeline stage."""
    result = {}

    for i, status in enumerate(STATUS_PIPELINE[:-1]):
        next_status = STATUS_PIPELINE[i + 1]

        # Find transitions from status → next_status
        transitions = (
            db.query(StatusHistory)
            .filter(
                StatusHistory.old_status == status,
                StatusHistory.new_status == next_status,
            )
            .all()
        )

        if not transitions:
            continue

        days_list = []
        for t in transitions:
            # Find when the job entered the previous status
            entered = (
                db.query(StatusHistory)
                .filter(
                    StatusHistory.job_id == t.job_id,
                    StatusHistory.new_status == status,
                )
                .order_by(StatusHistory.changed_at.desc())
                .first()
            )
            if entered and entered.changed_at and t.changed_at:
                delta = (t.changed_at - entered.changed_at).total_seconds() / 86400
                days_list.append(round(delta, 1))

        if days_list:
            result[status] = round(sum(days_list) / len(days_list), 1)

    return result
