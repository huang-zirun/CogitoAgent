"""
Tests for FastAPI REST API endpoints.
"""

import asyncio

from starlette.testclient import TestClient

from web.api import app

client = TestClient(app)


class TestHealth:
    def test_returns_200(self):
        assert client.get("/api/health").status_code == 200


class TestManuscriptsPreview:
    def test_returns_source_aware_preview(self, monkeypatch):
        import web.api as api_mod

        class FakeInputService:
            def preview_sources(self, input_mode="auto"):
                return {
                    "input_mode": input_mode,
                    "papers": [
                        {"source_type": "local_file", "display_name": "local.pdf", "source": "D:/x/local.pdf"}
                    ],
                    "count": 1,
                    "source_counts": {"url": 0, "local_file": 1},
                    "manuscripts": ["local.pdf"],
                }

        monkeypatch.setattr(api_mod, "InputService", lambda: FakeInputService())
        resp = client.get("/api/manuscripts?input_mode=mixed")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 1
        assert data["input_mode"] == "mixed"
        assert data["papers"][0]["source_type"] == "local_file"
        assert data["manuscripts"] == ["local.pdf"]


class TestWorkflowControl:
    def test_start_returns_400_without_inputs(self, monkeypatch):
        import web.api as api_mod

        class FakeInputService:
            def has_available_inputs(self, *args, **kwargs):
                return False

        monkeypatch.setattr(api_mod, "InputService", lambda: FakeInputService())
        resp = client.post("/api/workflow/start", json={})
        assert resp.status_code == 400

    def test_start_accepts_input_mode_and_refresh(self, monkeypatch):
        import web.api as api_mod

        class FakeInputService:
            def has_available_inputs(self, *args, **kwargs):
                return True

        async def fake_run(date_str, input_mode="auto", refresh_inputs=False):
            await asyncio.sleep(0)
            return {
                "status": "completed",
                "completed_count": 1,
                "failed_count": 0,
                "total_count": 1,
                "date_str": date_str,
                "input_mode": input_mode,
                "refresh_inputs": refresh_inputs,
                "manuscripts": [],
                "results": {},
                "paper_results": [],
                "errors": [],
            }

        monkeypatch.setattr(api_mod, "InputService", lambda: FakeInputService())
        monkeypatch.setattr(api_mod, "run_workflow", fake_run)
        api_mod.workflow_manager.is_running = False

        resp = client.post(
            "/api/workflow/start",
            json={"date_str": "260414", "input_mode": "mixed", "refresh_inputs": True},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["input_mode"] == "mixed"
        assert data["refresh_inputs"] is True

        if api_mod.workflow_manager.current_task:
            api_mod.workflow_manager.current_task.cancel()
        api_mod.workflow_manager.is_running = False


class TestOutput:
    def test_returns_200(self):
        assert client.get("/api/output").status_code == 200
