"""API endpoint tests for job CRUD operations."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import VALID_JOB_DATA, MINIMAL_JOB_DATA


class TestHealthAndRoot:
    """Test health check and root endpoints."""

    def test_health_check(self, client: TestClient) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"

    def test_root(self, client: TestClient) -> None:
        resp = client.get("/")
        assert resp.status_code == 200
        assert resp.json()["app"] == "JobFlowTrack"


class TestCreateJob:
    """Test POST /api/v1/jobs/ endpoint."""

    def test_create_full_job(self, client: TestClient) -> None:
        resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        assert resp.status_code == 201
        data = resp.json()
        assert data["company"] == "Acme Corp"
        assert data["position"] == "Security Architect"
        assert data["source"] == "linkedin"
        assert data["status"] == "applied"
        assert data["salary_min"] == 150000
        assert data["salary_max"] == 200000
        assert data["work_type"] == "remote"
        assert data["id"] is not None
        assert data["created_at"] is not None

    def test_create_minimal_job(self, client: TestClient) -> None:
        resp = client.post("/api/v1/jobs/", json=MINIMAL_JOB_DATA)
        assert resp.status_code == 201
        data = resp.json()
        assert data["company"] == "TechCo"
        assert data["status"] == "applied"
        assert data["salary_min"] is None

    def test_create_job_records_initial_status(self, client: TestClient) -> None:
        resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        assert resp.status_code == 201
        job_id = resp.json()["id"]

        # Check status history was created
        hist_resp = client.get(f"/api/v1/jobs/{job_id}/history")
        assert hist_resp.status_code == 200
        history = hist_resp.json()
        assert len(history) == 1
        assert history[0]["new_status"] == "applied"
        assert history[0]["old_status"] is None

    def test_create_job_missing_company(self, client: TestClient) -> None:
        data = {**MINIMAL_JOB_DATA}
        del data["company"]
        resp = client.post("/api/v1/jobs/", json=data)
        assert resp.status_code == 422

    def test_create_job_missing_position(self, client: TestClient) -> None:
        data = {**MINIMAL_JOB_DATA}
        del data["position"]
        resp = client.post("/api/v1/jobs/", json=data)
        assert resp.status_code == 422

    def test_create_job_invalid_source(self, client: TestClient) -> None:
        data = {**MINIMAL_JOB_DATA, "source": "twitter"}
        resp = client.post("/api/v1/jobs/", json=data)
        assert resp.status_code == 422

    def test_create_job_invalid_status(self, client: TestClient) -> None:
        data = {**MINIMAL_JOB_DATA, "status": "hired"}
        resp = client.post("/api/v1/jobs/", json=data)
        assert resp.status_code == 422

    def test_create_job_salary_max_lt_min(self, client: TestClient) -> None:
        data = {**MINIMAL_JOB_DATA, "salary_min": 200000, "salary_max": 100000}
        resp = client.post("/api/v1/jobs/", json=data)
        assert resp.status_code == 422

    def test_create_job_empty_company(self, client: TestClient) -> None:
        data = {**MINIMAL_JOB_DATA, "company": ""}
        resp = client.post("/api/v1/jobs/", json=data)
        assert resp.status_code == 422


class TestGetJob:
    """Test GET /api/v1/jobs/{id} endpoint."""

    def test_get_existing_job(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        resp = client.get(f"/api/v1/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["company"] == "Acme Corp"
        assert data["id"] == job_id

    def test_get_nonexistent_job(self, client: TestClient) -> None:
        resp = client.get("/api/v1/jobs/99999")
        assert resp.status_code == 404
        assert "not found" in resp.json()["detail"].lower()

    def test_get_job_includes_history(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        resp = client.get(f"/api/v1/jobs/{job_id}")
        data = resp.json()
        assert "status_history" in data
        assert len(data["status_history"]) >= 1


class TestListJobs:
    """Test GET /api/v1/jobs/ endpoint."""

    def test_list_empty(self, client: TestClient) -> None:
        resp = client.get("/api/v1/jobs/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0
        assert data["jobs"] == []

    def test_list_with_jobs(self, client: TestClient) -> None:
        client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        client.post("/api/v1/jobs/", json=MINIMAL_JOB_DATA)

        resp = client.get("/api/v1/jobs/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["jobs"]) == 2

    def test_filter_by_status(self, client: TestClient) -> None:
        client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        interview_job = {**MINIMAL_JOB_DATA, "status": "interview"}
        client.post("/api/v1/jobs/", json=interview_job)

        resp = client.get("/api/v1/jobs/", params={"status": "interview"})
        data = resp.json()
        assert data["total"] == 1
        assert data["jobs"][0]["status"] == "interview"

    def test_filter_by_source(self, client: TestClient) -> None:
        client.post("/api/v1/jobs/", json=VALID_JOB_DATA)  # linkedin
        client.post("/api/v1/jobs/", json=MINIMAL_JOB_DATA)  # company_website

        resp = client.get("/api/v1/jobs/", params={"source": "linkedin"})
        data = resp.json()
        assert data["total"] == 1
        assert data["jobs"][0]["source"] == "linkedin"

    def test_filter_by_company(self, client: TestClient) -> None:
        client.post("/api/v1/jobs/", json=VALID_JOB_DATA)  # Acme Corp
        client.post("/api/v1/jobs/", json=MINIMAL_JOB_DATA)  # TechCo

        resp = client.get("/api/v1/jobs/", params={"company": "acme"})
        data = resp.json()
        assert data["total"] == 1
        assert data["jobs"][0]["company"] == "Acme Corp"

    def test_pagination(self, client: TestClient) -> None:
        for i in range(5):
            data = {**MINIMAL_JOB_DATA, "company": f"Company {i}"}
            client.post("/api/v1/jobs/", json=data)

        resp = client.get("/api/v1/jobs/", params={"page": 1, "per_page": 2})
        data = resp.json()
        assert data["total"] == 5
        assert len(data["jobs"]) == 2
        assert data["page"] == 1
        assert data["per_page"] == 2

    def test_sort_by_company_asc(self, client: TestClient) -> None:
        client.post("/api/v1/jobs/", json={**MINIMAL_JOB_DATA, "company": "Zebra"})
        client.post("/api/v1/jobs/", json={**MINIMAL_JOB_DATA, "company": "Alpha"})

        resp = client.get("/api/v1/jobs/", params={"sort_by": "company", "sort_order": "asc"})
        data = resp.json()
        assert data["jobs"][0]["company"] == "Alpha"
        assert data["jobs"][1]["company"] == "Zebra"


class TestUpdateJob:
    """Test PUT /api/v1/jobs/{id} endpoint."""

    def test_update_status(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        resp = client.put(f"/api/v1/jobs/{job_id}", json={"status": "interview"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "interview"

    def test_update_records_status_history(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        client.put(f"/api/v1/jobs/{job_id}", json={"status": "screening"})

        hist_resp = client.get(f"/api/v1/jobs/{job_id}/history")
        history = hist_resp.json()
        # Should have 2: initial + update
        assert len(history) >= 2

    def test_update_partial_fields(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        resp = client.put(f"/api/v1/jobs/{job_id}", json={"notes": "Updated notes"})
        assert resp.status_code == 200
        assert resp.json()["notes"] == "Updated notes"
        assert resp.json()["company"] == "Acme Corp"  # unchanged

    def test_update_nonexistent(self, client: TestClient) -> None:
        resp = client.put("/api/v1/jobs/99999", json={"notes": "nope"})
        assert resp.status_code == 404

    def test_update_invalid_status(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        resp = client.put(f"/api/v1/jobs/{job_id}", json={"status": "invalid"})
        assert resp.status_code == 422


class TestDeleteJob:
    """Test DELETE /api/v1/jobs/{id} endpoint."""

    def test_delete_existing(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        resp = client.delete(f"/api/v1/jobs/{job_id}")
        assert resp.status_code == 204

        # Confirm it's gone
        get_resp = client.get(f"/api/v1/jobs/{job_id}")
        assert get_resp.status_code == 404

    def test_delete_nonexistent(self, client: TestClient) -> None:
        resp = client.delete("/api/v1/jobs/99999")
        assert resp.status_code == 404

    def test_delete_cascades_history(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        # Add status change
        client.post(f"/api/v1/jobs/{job_id}/status", json={"new_status": "interview"})

        # Delete job
        resp = client.delete(f"/api/v1/jobs/{job_id}")
        assert resp.status_code == 204

        # History should be gone too
        hist_resp = client.get(f"/api/v1/jobs/{job_id}/history")
        assert hist_resp.status_code == 404


class TestStatusEndpoint:
    """Test POST /api/v1/jobs/{id}/status endpoint."""

    def test_update_status_via_endpoint(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        resp = client.post(
            f"/api/v1/jobs/{job_id}/status",
            json={"new_status": "screening", "notes": "Recruiter call"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["old_status"] == "applied"
        assert data["new_status"] == "screening"
        assert data["notes"] == "Recruiter call"

    def test_status_nonexistent_job(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/jobs/99999/status",
            json={"new_status": "interview"},
        )
        assert resp.status_code == 404

    def test_status_invalid_value(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        resp = client.post(
            f"/api/v1/jobs/{job_id}/status",
            json={"new_status": "invalid"},
        )
        assert resp.status_code == 422


class TestStatusHistoryEndpoint:
    """Test GET /api/v1/jobs/{id}/history endpoint."""

    def test_get_history(self, client: TestClient) -> None:
        create_resp = client.post("/api/v1/jobs/", json=VALID_JOB_DATA)
        job_id = create_resp.json()["id"]

        # Add more statuses
        client.post(f"/api/v1/jobs/{job_id}/status", json={"new_status": "screening"})
        client.post(f"/api/v1/jobs/{job_id}/status", json={"new_status": "interview"})

        resp = client.get(f"/api/v1/jobs/{job_id}/history")
        assert resp.status_code == 200
        history = resp.json()
        assert len(history) == 3  # initial + 2 updates

    def test_history_nonexistent_job(self, client: TestClient) -> None:
        resp = client.get("/api/v1/jobs/99999/history")
        assert resp.status_code == 404
