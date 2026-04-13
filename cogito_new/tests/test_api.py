"""
Tests for FastAPI REST API endpoints.
Uses Starlette's synchronous TestClient — no running server required.
"""

import pytest
from starlette.testclient import TestClient
from web.api import app, workflow_manager

client = TestClient(app)


# ════════════════════════════════════════════════════════════════════════════
# Health
# ════════════════════════════════════════════════════════════════════════════


class TestHealth:
    def test_returns_200(self):
        assert client.get("/api/health").status_code == 200

    def test_status_is_healthy(self):
        assert client.get("/api/health").json()["status"] == "healthy"

    def test_has_timestamp(self):
        assert "timestamp" in client.get("/api/health").json()

    def test_has_version(self):
        assert client.get("/api/health").json()["version"] == "2.0.0"


# ════════════════════════════════════════════════════════════════════════════
# Dashboard HTML
# ════════════════════════════════════════════════════════════════════════════


class TestRoot:
    def test_returns_200(self):
        assert client.get("/").status_code == 200

    def test_content_type_is_html(self):
        ct = client.get("/").headers.get("content-type", "")
        assert "text/html" in ct

    def test_contains_cogito_title(self):
        assert "Cogito" in client.get("/").text


# ════════════════════════════════════════════════════════════════════════════
# Config
# ════════════════════════════════════════════════════════════════════════════


class TestConfig:
    def test_returns_200(self):
        assert client.get("/api/config").status_code == 200

    def test_has_required_fields(self):
        data = client.get("/api/config").json()
        required = {
            "ai_provider",
            "model",
            "max_concurrent_downloads",
            "max_concurrent_ocr",
            "max_concurrent_llm",
        }
        assert required.issubset(set(data.keys()))

    def test_ai_provider_is_valid(self):
        provider = client.get("/api/config").json()["ai_provider"]
        assert provider in ("openrouter", "dashscope", "deepseek")

    def test_concurrency_values_are_positive(self):
        data = client.get("/api/config").json()
        assert data["max_concurrent_downloads"] >= 1
        assert data["max_concurrent_ocr"] >= 1
        assert data["max_concurrent_llm"] >= 1

    def test_model_is_non_empty_string(self):
        model = client.get("/api/config").json()["model"]
        assert isinstance(model, str) and len(model) > 0

    def test_has_ocr_timeout(self):
        assert "ocr_timeout" in client.get("/api/config").json()

    def test_has_max_retries(self):
        assert "max_retries" in client.get("/api/config").json()

    def test_has_headless_flag(self):
        data = client.get("/api/config").json()
        assert "headless" in data
        assert isinstance(data["headless"], bool)


# ════════════════════════════════════════════════════════════════════════════
# Workflow status
# ════════════════════════════════════════════════════════════════════════════


class TestWorkflowStatus:
    def test_returns_200(self):
        assert client.get("/api/workflow/status").status_code == 200

    def test_has_top_level_keys(self):
        data = client.get("/api/workflow/status").json()
        required = {"is_running", "progress", "concurrency", "papers", "activity_log"}
        assert required.issubset(set(data.keys()))

    def test_not_running_initially(self):
        assert client.get("/api/workflow/status").json()["is_running"] is False

    def test_progress_structure(self):
        progress = client.get("/api/workflow/status").json()["progress"]
        required = {
            "total",
            "completed",
            "failed",
            "in_progress",
            "pending",
            "completion_rate",
            "elapsed_time",
            "eta",
        }
        assert required.issubset(set(progress.keys()))

    def test_progress_values_are_non_negative(self):
        p = client.get("/api/workflow/status").json()["progress"]
        assert p["total"] >= 0
        assert p["completed"] >= 0
        assert p["failed"] >= 0
        assert p["in_progress"] >= 0
        assert p["pending"] >= 0

    def test_completion_rate_between_0_and_100(self):
        rate = client.get("/api/workflow/status").json()["progress"]["completion_rate"]
        assert 0.0 <= rate <= 100.0

    def test_concurrency_structure(self):
        con = client.get("/api/workflow/status").json()["concurrency"]
        required = {
            "download_in_use",
            "download_max",
            "ocr_in_use",
            "ocr_max",
            "llm_in_use",
            "llm_max",
        }
        assert required.issubset(set(con.keys()))

    def test_concurrency_in_use_non_negative(self):
        con = client.get("/api/workflow/status").json()["concurrency"]
        assert con["download_in_use"] >= 0
        assert con["ocr_in_use"] >= 0
        assert con["llm_in_use"] >= 0

    def test_concurrency_max_positive(self):
        con = client.get("/api/workflow/status").json()["concurrency"]
        assert con["download_max"] >= 1
        assert con["ocr_max"] >= 1
        assert con["llm_max"] >= 1

    def test_papers_is_list(self):
        assert isinstance(client.get("/api/workflow/status").json()["papers"], list)

    def test_activity_log_is_list(self):
        assert isinstance(
            client.get("/api/workflow/status").json()["activity_log"], list
        )

    def test_date_str_is_none_or_string(self):
        date_str = client.get("/api/workflow/status").json().get("date_str")
        assert date_str is None or isinstance(date_str, str)


# ════════════════════════════════════════════════════════════════════════════
# Manuscripts
# ════════════════════════════════════════════════════════════════════════════


class TestManuscripts:
    def test_returns_200(self):
        assert client.get("/api/manuscripts").status_code == 200

    def test_has_manuscripts_key(self):
        assert "manuscripts" in client.get("/api/manuscripts").json()

    def test_has_count_key(self):
        assert "count" in client.get("/api/manuscripts").json()

    def test_count_matches_list_length(self):
        data = client.get("/api/manuscripts").json()
        assert data["count"] == len(data["manuscripts"])

    def test_manuscripts_is_list(self):
        assert isinstance(client.get("/api/manuscripts").json()["manuscripts"], list)

    def test_manuscripts_are_strings(self):
        items = client.get("/api/manuscripts").json()["manuscripts"]
        for item in items:
            assert isinstance(item, str)


# ════════════════════════════════════════════════════════════════════════════
# Output
# ════════════════════════════════════════════════════════════════════════════


class TestOutput:
    def test_returns_200(self):
        assert client.get("/api/output").status_code == 200

    def test_has_required_keys(self):
        data = client.get("/api/output").json()
        assert "date_str" in data
        assert "files" in data
        assert "pdf_count" in data
        assert "png_count" in data

    def test_files_is_list(self):
        assert isinstance(client.get("/api/output").json()["files"], list)

    def test_pdf_count_non_negative(self):
        assert client.get("/api/output").json()["pdf_count"] >= 0

    def test_png_count_non_negative(self):
        assert client.get("/api/output").json()["png_count"] >= 0


# ════════════════════════════════════════════════════════════════════════════
# Workflow control
# ════════════════════════════════════════════════════════════════════════════


class TestWorkflowControl:
    def test_stop_when_not_running_returns_400(self):
        resp = client.post("/api/workflow/stop")
        assert resp.status_code == 400

    def test_stop_error_has_detail(self):
        assert "detail" in client.post("/api/workflow/stop").json()

    def test_start_with_no_manuscripts_returns_400(self, monkeypatch):
        import web.api as api_mod

        monkeypatch.setattr(api_mod, "read_manuscripts_txt", lambda: [])
        resp = client.post("/api/workflow/start", json={})
        assert resp.status_code == 400

    def test_start_error_mentions_manuscripts(self, monkeypatch):
        import web.api as api_mod

        monkeypatch.setattr(api_mod, "read_manuscripts_txt", lambda: [])
        detail = client.post("/api/workflow/start", json={}).json()["detail"]
        assert "manuscript" in detail.lower()

    def test_start_accepts_custom_date_str(self, monkeypatch):
        """
        Providing a custom date_str is accepted by the API.
        We mock run_workflow to avoid actually running the pipeline.
        """
        import asyncio

        import web.api as api_mod

        monkeypatch.setattr(
            api_mod, "read_manuscripts_txt", lambda: ["https://example.com/p.pdf"]
        )

        # Patch run_workflow so no real work happens
        async def fake_run(date_str):
            await asyncio.sleep(0)  # yield control briefly
            return {
                "status": "completed",
                "completed_count": 1,
                "failed_count": 0,
                "total_count": 1,
                "date_str": date_str,
                "manuscripts": [],
                "results": {},
                "paper_results": [],
                "errors": [],
            }

        monkeypatch.setattr(api_mod, "run_workflow", fake_run)

        # Reset manager state so we can start
        api_mod.workflow_manager.is_running = False

        resp = client.post("/api/workflow/start", json={"date_str": "991231"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "started"
        assert data["date_str"] == "991231"

        # Clean up background task
        if api_mod.workflow_manager.current_task:
            api_mod.workflow_manager.current_task.cancel()
        api_mod.workflow_manager.is_running = False


# ════════════════════════════════════════════════════════════════════════════
# SSE event stream (basic connectivity only — no long-running generator test)
# ════════════════════════════════════════════════════════════════════════════


class TestEventStream:
    def test_sse_route_is_registered(self):
        """
        Verify /api/events is a registered route in the FastAPI app.
        We intentionally avoid opening a real streaming connection here
        because the SSE generator is infinite and would block the test.
        """
        route_paths = [r.path for r in app.routes if hasattr(r, "path")]
        assert "/api/events" in route_paths

    def test_sse_route_accepts_get(self):
        """The /api/events route only accepts GET requests."""
        get_routes = [
            r
            for r in app.routes
            if hasattr(r, "path")
            and r.path == "/api/events"
            and hasattr(r, "methods")
            and r.methods
        ]
        assert len(get_routes) >= 1
        assert "GET" in get_routes[0].methods
