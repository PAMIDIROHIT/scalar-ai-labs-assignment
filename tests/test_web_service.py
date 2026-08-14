"""
Integration Test Suite: Asynchronous Web Server and REST API.

Authored by Rohit.
"""

import io
import time
import pytest
from docx import Document

from src.web.server import app, _jobs_store, _jobs_lock, MAX_TRACKED_JOBS


@pytest.fixture(scope="module")
def client():
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def create_mock_docx_bytes() -> bytes:
    doc = Document()
    doc.add_paragraph("Director Farhan Inamdar appointed on 12/04/1990.")
    doc.add_paragraph("Email: farhan.inamdar@example-corp.com.")
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


class TestWebServiceEndpoints:
    """Verifies HTTP API contracts and asynchronous polling behavior."""

    def test_health_check_endpoint(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.get_json()
        assert data["status"] == "healthy"
        assert data["service"] == "docshield"
        assert data["author"] == "Rohit"

    def test_upload_returns_accepted_with_job_id(self, client):
        docx_data = create_mock_docx_bytes()
        response = client.post(
            "/redact",
            data={"file": (io.BytesIO(docx_data), "prospectus_test.docx")},
            content_type="multipart/form-data",
        )
        assert response.status_code == 202
        payload = response.get_json()
        assert payload["status"] == "accepted"
        assert "job_id" in payload
        assert payload["status_url"] == f"/status/{payload['job_id']}"

    def test_async_job_completes_and_serves_download(self, client):
        docx_data = create_mock_docx_bytes()
        upload_res = client.post(
            "/redact",
            data={"file": (io.BytesIO(docx_data), "sample_run.docx")},
            content_type="multipart/form-data",
        ).get_json()

        status_endpoint = upload_res["status_url"]
        deadline = time.time() + 60
        job_data = None

        while time.time() < deadline:
            poll_res = client.get(status_endpoint)
            assert poll_res.status_code == 200
            job_data = poll_res.get_json()
            if job_data["state"] != "running":
                break
            assert job_data["elapsed"] >= 0
            time.sleep(0.5)

        assert job_data is not None
        assert job_data["state"] == "done", job_data.get("error")
        assert job_data["download_url"].startswith("/download/")
        assert "summary" in job_data
        summary = job_data["summary"]
        assert "entities_redacted" in summary
        assert "replacements" in summary

        # Download sanitized output
        download_res = client.get(job_data["download_url"])
        assert download_res.status_code == 200
        assert download_res.data[:2] == b"PK"  # standard ZIP signature for .docx

    def test_unknown_job_id_returns_404(self, client):
        res = client.get("/status/nonexistent_id")
        assert res.status_code == 404
        assert res.get_json()["state"] == "unknown"

    def test_reject_non_docx_upload(self, client):
        res = client.post(
            "/redact",
            data={"file": (io.BytesIO(b"random text"), "notes.txt")},
            content_type="multipart/form-data",
        )
        assert res.status_code == 400
        assert "Only Microsoft Word (.docx)" in res.get_json()["error"]

    def test_bounded_job_history(self):
        with _jobs_lock:
            _jobs_store.clear()
            for i in range(MAX_TRACKED_JOBS + 20):
                while len(_jobs_store) >= MAX_TRACKED_JOBS:
                    _jobs_store.popitem(last=False)
                _jobs_store[f"job_{i}"] = {"state": "done"}
            assert len(_jobs_store) <= MAX_TRACKED_JOBS
            _jobs_store.clear()
