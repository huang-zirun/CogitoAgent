"""
Tests for workflow utilities, input collection, and source-aware batch logic.
"""

import json
import os
import shutil
import uuid
import zipfile
from pathlib import Path

import pytest
from agents.master_graph import master_graph
from core.state import PaperState, WorkflowState
from langgraph.graph.state import CompiledStateGraph


@pytest.fixture
def workspace_dir():
    base_dir = Path(__file__).resolve().parent / "_runtime_tmp"
    base_dir.mkdir(exist_ok=True)
    temp_dir = base_dir / f"case_{uuid.uuid4().hex}"
    os.makedirs(temp_dir, exist_ok=True)
    try:
        yield temp_dir
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


class TestGraphCompilation:
    def test_master_graph_is_compiled(self):
        assert isinstance(master_graph, CompiledStateGraph)


class TestUtilsAndSchema:
    def test_read_manuscripts_txt_explicit_path(self, workspace_dir):
        from utils import read_manuscripts_txt

        file_path = workspace_dir / "manuscripts.txt"
        file_path.write_text("https://a.com\n\nhttps://b.com\n", encoding="utf-8")
        assert read_manuscripts_txt(str(file_path)) == ["https://a.com", "https://b.com"]

    def test_load_manuscripts_json_missing_returns_v3(self, workspace_dir, monkeypatch):
        from utils import load_manuscripts_json

        monkeypatch.chdir(workspace_dir)
        assert load_manuscripts_json("260414") == {"schema_version": 3, "papers": []}

    def test_save_and_load_manuscripts_json_roundtrip(self, workspace_dir, monkeypatch):
        from utils import load_manuscripts_json, save_manuscripts_json

        monkeypatch.chdir(workspace_dir)
        payload = {
            "schema_version": 2,
            "papers": [
                {
                    "id": "paper_001",
                    "source_type": "url",
                    "source": "https://example.com/a.pdf",
                    "url": "https://example.com/a.pdf",
                    "display_name": "https://example.com/a.pdf",
                    "status": "pending",
                    "error_log": [],
                }
            ],
        }
        save_manuscripts_json(payload, "260414")
        loaded = load_manuscripts_json("260414")
        assert loaded["schema_version"] == 3
        assert loaded["papers"][0]["id"] == "paper_001"

    def test_load_v1_json_normalizes_to_v3(self, workspace_dir, monkeypatch):
        from utils import load_manuscripts_json

        monkeypatch.chdir(workspace_dir)
        date_dir = workspace_dir / "260414"
        date_dir.mkdir()
        v1 = {
            "links": ["https://example.com/a.pdf"],
            "files": {
                "https://example.com/a.pdf": {
                    "filename": "a.pdf",
                    "png_filename": "a.png",
                    "review": "Looks good.",
                }
            },
        }
        (date_dir / "manuscripts.json").write_text(
            json.dumps(v1, ensure_ascii=False),
            encoding="utf-8",
        )
        loaded = load_manuscripts_json("260414")
        assert loaded["schema_version"] == 3
        assert loaded["papers"][0]["source_type"] == "url"
        assert loaded["papers"][0]["review"] == "Looks good."
        assert loaded["papers"][0]["stages"]["review"] == "completed"


class TestInputService:
    def _workspace(self, workspace_dir: Path) -> Path:
        root = workspace_dir / "repo"
        child = root / "cogito_new"
        child.mkdir(parents=True)
        return child

    def test_auto_prefers_folder_over_stale_txt(self, workspace_dir, monkeypatch):
        from services.input_service import InputService

        child = self._workspace(workspace_dir)
        parent = child.parent
        (parent / "manuscripts.txt").write_text("https://old.example.com/paper.pdf\n", encoding="utf-8")
        manuscripts_dir = parent / "manuscripts"
        manuscripts_dir.mkdir()
        (manuscripts_dir / "today.pdf").write_bytes(b"%PDF-local")
        monkeypatch.chdir(child)

        sources = InputService().collect_sources("auto")
        assert len(sources) == 1
        assert sources[0]["source_type"] == "local_file"
        assert sources[0]["display_name"] == "today.pdf"

    def test_auto_uses_txt_when_folder_empty(self, workspace_dir, monkeypatch):
        from services.input_service import InputService

        child = self._workspace(workspace_dir)
        parent = child.parent
        (parent / "manuscripts.txt").write_text("https://new.example.com/paper.pdf\n", encoding="utf-8")
        (parent / "manuscripts").mkdir()
        monkeypatch.chdir(child)

        sources = InputService().collect_sources("auto")
        assert len(sources) == 1
        assert sources[0]["source_type"] == "url"

    def test_mixed_collects_url_and_local(self, workspace_dir, monkeypatch):
        from services.input_service import InputService

        child = self._workspace(workspace_dir)
        parent = child.parent
        (parent / "manuscripts.txt").write_text("https://new.example.com/paper.pdf\n", encoding="utf-8")
        manuscripts_dir = parent / "manuscripts"
        manuscripts_dir.mkdir()
        (manuscripts_dir / "today.pdf").write_bytes(b"%PDF-local")
        monkeypatch.chdir(child)

        sources = InputService().collect_sources("mixed")
        assert {item["source_type"] for item in sources} == {"url", "local_file"}

    def test_prepare_batch_copies_local_pdf(self, workspace_dir, monkeypatch):
        from services.input_service import InputService

        child = self._workspace(workspace_dir)
        parent = child.parent
        manuscripts_dir = parent / "manuscripts"
        manuscripts_dir.mkdir()
        (manuscripts_dir / "today.pdf").write_bytes(b"%PDF-local")
        monkeypatch.chdir(child)

        batch = InputService().prepare_batch("260414", input_mode="auto", refresh_inputs=False)
        assert len(batch["papers"]) == 1
        paper = batch["papers"][0]
        assert paper["source_type"] == "local_file"
        assert (child / "260414" / "today.pdf").exists()

    def test_prepare_batch_merges_new_inputs_when_not_refresh(self, workspace_dir, monkeypatch):
        """When refresh_inputs=False, existing papers are kept and new inputs are merged."""
        from services.input_service import InputService
        from utils import save_manuscripts_json

        child = self._workspace(workspace_dir)
        monkeypatch.chdir(child)
        existing = {
            "schema_version": 2,
            "papers": [
                {
                    "id": "paper_001",
                    "source_type": "url",
                    "source": "https://existing.example.com",
                    "url": "https://existing.example.com",
                    "display_name": "https://existing.example.com",
                    "status": "completed",
                    "error_log": [],
                    "review": "Old review",
                }
            ],
        }
        save_manuscripts_json(existing, "260414")
        (child.parent / "manuscripts.txt").write_text("https://new.example.com\n", encoding="utf-8")

        batch = InputService().prepare_batch("260414", input_mode="auto", refresh_inputs=False)
        # Should have both existing and new papers
        assert len(batch["papers"]) == 2
        sources = {p["source"] for p in batch["papers"]}
        assert "https://existing.example.com" in sources
        assert "https://new.example.com" in sources
        # Existing paper should retain its review
        existing_paper = next(p for p in batch["papers"] if p["source"] == "https://existing.example.com")
        assert existing_paper.get("review") == "Old review"

    def test_prepare_batch_refresh_clears_existing_and_adds_new(self, workspace_dir, monkeypatch):
        """When refresh_inputs=True, existing papers are cleared and only new inputs are kept."""
        from services.input_service import InputService
        from utils import save_manuscripts_json

        child = self._workspace(workspace_dir)
        monkeypatch.chdir(child)
        save_manuscripts_json(
            {
                "schema_version": 2,
                "papers": [
                    {
                        "id": "paper_001",
                        "source_type": "url",
                        "source": "https://existing.example.com",
                        "url": "https://existing.example.com",
                        "display_name": "https://existing.example.com",
                        "status": "completed",
                        "error_log": [],
                    }
                ],
            },
            "260414",
        )
        (child.parent / "manuscripts.txt").write_text("https://new.example.com\n", encoding="utf-8")

        batch = InputService().prepare_batch("260414", input_mode="mixed", refresh_inputs=True)
        # Should only have new paper, existing is cleared
        assert len(batch["papers"]) == 1
        assert batch["papers"][0]["source"] == "https://new.example.com"


class TestMasterNodes:
    def _base_state(self, date_str: str = "260414") -> WorkflowState:
        return {
            "date_str": date_str,
            "input_mode": "auto",
            "refresh_inputs": False,
            "manuscripts": [],
            "total_count": 0,
            "completed_count": 0,
            "failed_count": 0,
            "results": {},
            "paper_results": [],
            "status": "initializing",
            "errors": [],
        }

    def test_initialize_fails_with_no_inputs(self, monkeypatch):
        import agents.master_nodes as mn

        class FakeInputService:
            def prepare_batch(self, *args, **kwargs):
                return {"schema_version": 2, "papers": []}

        monkeypatch.setattr(mn, "InputService", lambda: FakeInputService())
        result = mn.initialize_node(self._base_state())
        assert result["status"] == "failed"

    def test_initialize_succeeds_with_local_paper(self, monkeypatch):
        import agents.master_nodes as mn

        class FakeInputService:
            def prepare_batch(self, *args, **kwargs):
                return {
                    "schema_version": 2,
                    "papers": [
                        {
                            "id": "paper_001",
                            "source_type": "local_file",
                            "source": "D:/repo/manuscripts/local.pdf",
                            "display_name": "local.pdf",
                            "filename": "local.pdf",
                            "file_path": "260414/local.pdf",
                            "status": "pending",
                            "error_log": [],
                        }
                    ],
                }

        monkeypatch.setattr(mn, "InputService", lambda: FakeInputService())
        result = mn.initialize_node(self._base_state())
        assert result["status"] == "processing"
        assert result["manuscripts"][0]["source_type"] == "local_file"

    def test_dispatch_payload_contains_source_fields(self):
        from agents.master_nodes import dispatch_papers

        state: WorkflowState = {
            **self._base_state(),
            "status": "processing",
            "manuscripts": [
                {
                    "id": "paper_001",
                    "source_type": "local_file",
                    "source": "D:/repo/manuscripts/local.pdf",
                    "display_name": "local.pdf",
                    "filename": "local.pdf",
                    "file_path": "260414/local.pdf",
                    "status": "pending",
                    "error_log": [],
                }
            ],
        }
        payload = dispatch_papers(state)[0].arg
        assert payload["source_type"] == "local_file"
        assert payload["display_name"] == "local.pdf"

    def test_aggregate_keys_results_by_id(self):
        from agents.master_nodes import aggregate_node

        paper: PaperState = {
            "id": "paper_001",
            "source_type": "url",
            "source": "https://example.com",
            "display_name": "https://example.com",
            "url": "https://example.com",
            "paper_id": 1,
            "date_str": "260414",
            "status": "completed",
            "error_log": [],
        }
        result = aggregate_node(
            {
                **self._base_state(),
                "status": "processing",
                "paper_results": [paper],
            }
        )
        assert "paper_001" in result["results"]


class TestNodes:
    @pytest.mark.asyncio
    async def test_download_node_reuses_local_pdf(self, workspace_dir):
        from agents.nodes import download_node

        pdf_path = workspace_dir / "local.pdf"
        pdf_path.write_bytes(b"%PDF-local")
        state: PaperState = {
            "id": "paper_001",
            "source_type": "local_file",
            "source": str(pdf_path),
            "display_name": "local.pdf",
            "url": "",
            "filename": "local.pdf",
            "paper_id": 1,
            "date_str": str(workspace_dir),
            "status": "pending",
            "file_path": str(pdf_path),
            "error_log": [],
        }
        result = await download_node(state)
        assert result["status"] == "downloaded"
        assert result["file_path"] == str(pdf_path)

    @pytest.mark.asyncio
    async def test_ocr_node_skips_when_review_exists(self, workspace_dir):
        from agents.nodes import ocr_node

        pdf_path = workspace_dir / "local.pdf"
        pdf_path.write_bytes(b"%PDF-local")
        state: PaperState = {
            "id": "paper_001",
            "source_type": "local_file",
            "source": str(pdf_path),
            "display_name": "local.pdf",
            "paper_id": 1,
            "date_str": str(workspace_dir),
            "status": "converted",
            "file_path": str(pdf_path),
            "review_content": "Already done.",
            "error_log": [],
        }
        result = await ocr_node(state)
        assert result["status"] == "completed"

    @pytest.mark.asyncio
    async def test_save_node_updates_paper_by_id(self, workspace_dir, monkeypatch):
        from agents.nodes import save_node
        from utils import load_manuscripts_json, save_manuscripts_json

        monkeypatch.chdir(workspace_dir)
        save_manuscripts_json(
            {
                "schema_version": 2,
                "papers": [
                    {
                        "id": "paper_001",
                        "source_type": "url",
                        "source": "https://example.com",
                        "url": "https://example.com",
                        "display_name": "https://example.com",
                        "status": "pending",
                        "error_log": [],
                    }
                ],
            },
            "260414",
        )
        state: PaperState = {
            "id": "paper_001",
            "source_type": "url",
            "source": "https://example.com",
            "url": "https://example.com",
            "display_name": "https://example.com",
            "paper_id": 1,
            "date_str": "260414",
            "status": "completed",
            "review_content": "Looks good.",
            "error_log": [],
        }
        result = await save_node(state)
        loaded = load_manuscripts_json("260414")
        assert result["status"] == "completed"
        assert loaded["papers"][0]["review"] == "Looks good."


class TestExportService:
    def test_local_export_uses_numbered_filename_heading_and_is_idempotent(self, workspace_dir):
        from services.export_service import ExportService, FILENAME_LABEL

        date_dir = workspace_dir / "260414"
        date_dir.mkdir()
        output_path = date_dir / "260414.docx"
        manuscripts_data = {
            "schema_version": 2,
            "papers": [
                {
                    "id": "paper_001",
                    "source_type": "local_file",
                    "source": str(workspace_dir / "manuscripts" / "local.pdf"),
                    "display_name": "local.pdf",
                    "filename": "local.pdf",
                    "review": "Line one.\nLine two.",
                    "status": "completed",
                    "error_log": [],
                }
            ],
        }

        service = ExportService()
        service.generate_docx(str(date_dir), manuscripts_data, str(output_path))
        with zipfile.ZipFile(output_path) as archive:
            first_xml = archive.read("word/document.xml").decode("utf-8")

        service.generate_docx(str(date_dir), manuscripts_data, str(output_path))
        with zipfile.ZipFile(output_path) as archive:
            second_xml = archive.read("word/document.xml").decode("utf-8")

        assert first_xml == second_xml
        assert "1. local.pdf" in second_xml
        assert f"{FILENAME_LABEL}local.pdf" not in second_xml
        assert str(workspace_dir / "manuscripts" / "local.pdf") not in second_xml

    def test_url_export_keeps_hyperlink_relationship(self, workspace_dir):
        from services.export_service import ExportService, FILENAME_LABEL

        date_dir = workspace_dir / "260414"
        date_dir.mkdir()
        output_path = date_dir / "260414.docx"
        manuscripts_data = {
            "schema_version": 2,
            "papers": [
                {
                    "id": "paper_001",
                    "source_type": "url",
                    "source": "https://example.com/paper",
                    "url": "https://example.com/paper",
                    "display_name": "https://example.com/paper",
                    "filename": "paper.pdf",
                    "review": "Nice work.",
                    "status": "completed",
                    "error_log": [],
                }
            ],
        }

        ExportService().generate_docx(str(date_dir), manuscripts_data, str(output_path))
        with zipfile.ZipFile(output_path) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
            rels = archive.read("word/_rels/document.xml.rels").decode("utf-8")
        assert "1. https://example.com/paper" in xml
        assert f"{FILENAME_LABEL}paper.pdf" in xml
        assert "https://example.com/paper" in rels

    def test_mixed_export_numbers_url_and_local_entries(self, workspace_dir):
        from services.export_service import ExportService, FILENAME_LABEL

        date_dir = workspace_dir / "260414"
        date_dir.mkdir()
        output_path = date_dir / "260414.docx"
        manuscripts_data = {
            "schema_version": 2,
            "papers": [
                {
                    "id": "paper_001",
                    "source_type": "url",
                    "source": "https://example.com/paper",
                    "url": "https://example.com/paper",
                    "display_name": "https://example.com/paper",
                    "filename": "paper.pdf",
                    "review": "Nice work.",
                    "status": "completed",
                    "error_log": [],
                },
                {
                    "id": "paper_002",
                    "source_type": "local_file",
                    "source": str(workspace_dir / "manuscripts" / "local.pdf"),
                    "display_name": "local.pdf",
                    "filename": "local.pdf",
                    "review": "Line one.\nLine two.",
                    "status": "completed",
                    "error_log": [],
                },
            ],
        }

        ExportService().generate_docx(str(date_dir), manuscripts_data, str(output_path))
        with zipfile.ZipFile(output_path) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
            rels = archive.read("word/_rels/document.xml.rels").decode("utf-8")

        assert "1. https://example.com/paper" in xml
        assert "2. local.pdf" in xml
        assert f"{FILENAME_LABEL}paper.pdf" in xml
        assert f"{FILENAME_LABEL}local.pdf" not in xml
        assert "https://example.com/paper" in rels
        assert str(workspace_dir / "manuscripts" / "local.pdf") not in xml
