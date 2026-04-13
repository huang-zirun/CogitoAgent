"""
Tests for workflow utilities, graph structure, and node/routing functions.
All external services (Selenium, OCR API, LLM API) are mocked where needed.
"""

import json
import time
from pathlib import Path

import pytest
from agents.master_graph import master_graph
from agents.paper_graph import paper_graph
from core.state import PaperState, WorkflowState
from langgraph.graph.state import CompiledStateGraph

# ════════════════════════════════════════════════════════════════════════════
# Graph compilation
# ════════════════════════════════════════════════════════════════════════════


class TestGraphCompilation:
    def test_paper_graph_is_compiled(self):
        assert isinstance(paper_graph, CompiledStateGraph)

    def test_paper_graph_has_required_nodes(self):
        nodes = set(paper_graph.get_graph().nodes.keys())
        assert {"download", "convert", "ocr", "review", "save"}.issubset(nodes)

    def test_paper_graph_has_start_and_end(self):
        nodes = set(paper_graph.get_graph().nodes.keys())
        assert "__start__" in nodes
        assert "__end__" in nodes

    def test_master_graph_is_compiled(self):
        assert isinstance(master_graph, CompiledStateGraph)

    def test_master_graph_has_required_nodes(self):
        nodes = set(master_graph.get_graph().nodes.keys())
        assert {"initialize", "process_paper", "aggregate", "export"}.issubset(nodes)

    def test_master_graph_has_start_and_end(self):
        nodes = set(master_graph.get_graph().nodes.keys())
        assert "__start__" in nodes
        assert "__end__" in nodes

    def test_master_graph_node_count(self):
        # initialize, process_paper, aggregate, export + __start__, __end__
        nodes = list(master_graph.get_graph().nodes.keys())
        assert len(nodes) >= 6


# ════════════════════════════════════════════════════════════════════════════
# State schemas
# ════════════════════════════════════════════════════════════════════════════


class TestPaperState:
    def _make(self, **overrides) -> PaperState:
        base: PaperState = {
            "url": "https://example.com/paper.pdf",
            "paper_id": 1,
            "date_str": "260322",
            "status": "pending",
            "file_path": None,
            "file_md5": None,
            "file_size": None,
            "image_path": None,
            "ocr_content": None,
            "review_content": None,
            "retry_count": 0,
            "error_log": [],
            "duration": None,
            "ocr_pages": None,
            "ocr_duration": None,
            "llm_tokens": None,
            "llm_model": None,
        }
        base.update(overrides)
        return base

    def test_valid_state_creation(self):
        s = self._make()
        assert s["status"] == "pending"
        assert s["paper_id"] == 1

    def test_error_log_is_list(self):
        s = self._make(status="failed", error_log=["err1", "err2"])
        assert isinstance(s["error_log"], list)
        assert len(s["error_log"]) == 2

    def test_optional_fields_default_none(self):
        s = self._make()
        for field in (
            "file_path",
            "file_md5",
            "file_size",
            "image_path",
            "ocr_content",
            "review_content",
            "duration",
            "ocr_pages",
            "ocr_duration",
            "llm_tokens",
            "llm_model",
        ):
            assert s[field] is None, f"{field!r} should default to None"

    def test_all_status_literals_are_valid(self):
        valid = {
            "pending",
            "downloading",
            "downloaded",
            "converting",
            "converted",
            "extracting_text",
            "text_extracted",
            "reviewing",
            "completed",
            "failed",
        }
        for status in valid:
            s = self._make(status=status)
            assert s["status"] == status


class TestWorkflowState:
    def _make(self, **overrides) -> WorkflowState:
        base: WorkflowState = {
            "date_str": "260322",
            "manuscripts": [],
            "total_count": 0,
            "completed_count": 0,
            "failed_count": 0,
            "results": {},
            "paper_results": [],
            "status": "initializing",
            "errors": [],
        }
        base.update(overrides)
        return base

    def test_valid_state_creation(self):
        s = self._make()
        assert s["status"] == "initializing"
        assert s["date_str"] == "260322"

    def test_manuscripts_defaults_to_empty_list(self):
        s = self._make()
        assert s["manuscripts"] == []

    def test_all_status_literals_are_valid(self):
        for status in (
            "initializing",
            "processing",
            "exporting",
            "completed",
            "failed",
        ):
            s = self._make(status=status)
            assert s["status"] == status


# ════════════════════════════════════════════════════════════════════════════
# Utility functions
# ════════════════════════════════════════════════════════════════════════════


class TestUtils:
    def test_get_date_string_format(self):
        import re

        from utils import get_date_string

        date_str = get_date_string()
        assert re.match(r"^\d{6}$", date_str), f"Bad format: {date_str!r}"

    def test_read_manuscripts_txt_explicit_path(self, tmp_path):
        from utils import read_manuscripts_txt

        f = tmp_path / "test.txt"
        f.write_text("https://url1.com\nhttps://url2.com\nhttps://url3.com\n")
        links = read_manuscripts_txt(str(f))
        assert links == ["https://url1.com", "https://url2.com", "https://url3.com"]

    def test_read_manuscripts_txt_strips_blank_lines(self, tmp_path):
        from utils import read_manuscripts_txt

        f = tmp_path / "m.txt"
        f.write_text("\n  \nhttps://ok.com\n   \n")
        assert read_manuscripts_txt(str(f)) == ["https://ok.com"]

    def test_read_manuscripts_txt_missing_file_returns_empty(self):
        from utils import read_manuscripts_txt

        assert read_manuscripts_txt("/nonexistent/path/nope.txt") == []

    def test_read_manuscripts_txt_parent_dir_fallback(self, tmp_path, monkeypatch):
        """
        When manuscripts.txt is absent from CWD, the parent directory is checked.
        """
        from utils import read_manuscripts_txt

        # Place manuscripts.txt in the parent of the sub-directory
        (tmp_path / "manuscripts.txt").write_text("https://parent.com\n")
        child = tmp_path / "sub"
        child.mkdir()
        monkeypatch.chdir(child)  # CWD = child/  (no manuscripts.txt here)

        links = read_manuscripts_txt()
        assert "https://parent.com" in links

    def test_read_manuscripts_txt_prefers_cwd(self, tmp_path, monkeypatch):
        """
        When manuscripts.txt exists in CWD, it is used (parent is not consulted).
        """
        from utils import read_manuscripts_txt

        (tmp_path / "manuscripts.txt").write_text("https://cwd.com\n")
        parent = tmp_path.parent
        (parent / "manuscripts.txt").write_text("https://parent.com\n")
        monkeypatch.chdir(tmp_path)

        links = read_manuscripts_txt()
        assert "https://cwd.com" in links
        assert "https://parent.com" not in links

    def test_initialize_project_creates_directory(self, tmp_path, monkeypatch):
        from utils import initialize_project

        monkeypatch.chdir(tmp_path)
        initialize_project("990101", ["https://example.com/paper.pdf"])
        assert (tmp_path / "990101").is_dir()

    def test_initialize_project_creates_json(self, tmp_path, monkeypatch):
        from utils import initialize_project

        monkeypatch.chdir(tmp_path)
        initialize_project("990102", ["https://example.com/paper.pdf"])
        json_path = tmp_path / "990102" / "manuscripts.json"
        assert json_path.exists()
        data = json.loads(json_path.read_text(encoding="utf-8"))
        assert "links" in data
        assert "files" in data
        assert "https://example.com/paper.pdf" in data["links"]

    def test_initialize_project_creates_docx(self, tmp_path, monkeypatch):
        from utils import initialize_project

        monkeypatch.chdir(tmp_path)
        initialize_project("990103", ["https://example.com/paper.pdf"])
        assert (tmp_path / "990103" / "990103.docx").exists()

    def test_initialize_project_deduplicates_links(self, tmp_path, monkeypatch):
        from utils import initialize_project, load_manuscripts_json

        monkeypatch.chdir(tmp_path)
        url = "https://example.com/same.pdf"
        initialize_project("990104", [url])
        initialize_project("990104", [url])  # second call with same URL
        data = load_manuscripts_json("990104")
        assert data["links"].count(url) == 1  # must not be duplicated

    def test_load_manuscripts_json_missing_returns_empty(self, tmp_path, monkeypatch):
        from utils import load_manuscripts_json

        monkeypatch.chdir(tmp_path)
        data = load_manuscripts_json("nonexistent_date")
        assert data == {"links": [], "files": {}}

    def test_save_and_load_manuscripts_json_roundtrip(self, tmp_path, monkeypatch):
        from utils import load_manuscripts_json, save_manuscripts_json

        monkeypatch.chdir(tmp_path)
        date_str = "990105"
        (tmp_path / date_str).mkdir()
        payload = {"links": ["https://a.com", "https://b.com"], "files": {}}
        save_manuscripts_json(payload, date_str)
        loaded = load_manuscripts_json(date_str)
        assert loaded["links"] == ["https://a.com", "https://b.com"]


# ════════════════════════════════════════════════════════════════════════════
# initialize_node
# ════════════════════════════════════════════════════════════════════════════


class TestInitializeNode:
    def _base_state(self, date_str: str = "999001") -> WorkflowState:
        return {
            "date_str": date_str,
            "manuscripts": [],
            "total_count": 0,
            "completed_count": 0,
            "failed_count": 0,
            "results": {},
            "paper_results": [],
            "status": "initializing",
            "errors": [],
        }

    def test_fails_gracefully_with_no_manuscripts(self, monkeypatch):
        import agents.master_nodes as mn

        monkeypatch.setattr(mn, "read_manuscripts_txt", lambda: [])
        result = mn.initialize_node(self._base_state())
        assert result["status"] == "failed"
        assert len(result["errors"]) > 0

    def test_succeeds_with_manuscripts(self, tmp_path, monkeypatch):
        import agents.master_nodes as mn

        monkeypatch.chdir(tmp_path)
        links = ["https://example.com/p1.pdf", "https://example.com/p2.pdf"]
        monkeypatch.setattr(mn, "read_manuscripts_txt", lambda: links)
        result = mn.initialize_node(self._base_state())
        assert result["status"] == "processing"
        assert result["total_count"] == 2
        assert result["manuscripts"] == links
        assert result["completed_count"] == 0
        assert result["failed_count"] == 0

    def test_sets_paper_results_empty_list(self, tmp_path, monkeypatch):
        import agents.master_nodes as mn

        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(
            mn,
            "read_manuscripts_txt",
            lambda: ["https://example.com/p.pdf"],
        )
        result = mn.initialize_node(self._base_state())
        assert result["paper_results"] == []

    def test_handles_exception_gracefully(self, monkeypatch):
        import agents.master_nodes as mn

        def raise_exc():
            raise OSError("disk full")

        monkeypatch.setattr(mn, "read_manuscripts_txt", raise_exc)
        result = mn.initialize_node(self._base_state())
        assert result["status"] == "failed"
        assert any("disk full" in e for e in result["errors"])


# ════════════════════════════════════════════════════════════════════════════
# Routing / edge functions
# ════════════════════════════════════════════════════════════════════════════


class TestDispatchPapers:
    def _processing_state(self, manuscripts: list) -> WorkflowState:
        return {
            "date_str": "260322",
            "manuscripts": manuscripts,
            "total_count": len(manuscripts),
            "completed_count": 0,
            "failed_count": 0,
            "results": {},
            "paper_results": [],
            "status": "processing",
            "errors": [],
        }

    def _failed_state(self) -> WorkflowState:
        return {
            "date_str": "260322",
            "manuscripts": [],
            "total_count": 0,
            "completed_count": 0,
            "failed_count": 0,
            "results": {},
            "paper_results": [],
            "status": "failed",
            "errors": [],
        }

    def test_returns_end_on_failed_status(self):
        from agents.master_nodes import dispatch_papers
        from langgraph.constants import END

        assert dispatch_papers(self._failed_state()) is END

    def test_returns_send_list_for_processing_status(self):
        from agents.master_nodes import dispatch_papers
        from langgraph.constants import Send

        result = dispatch_papers(
            self._processing_state(["https://a.com", "https://b.com"])
        )
        assert isinstance(result, list)
        assert len(result) == 2
        assert all(isinstance(s, Send) for s in result)

    def test_send_count_matches_manuscripts(self):
        from agents.master_nodes import dispatch_papers

        urls = [f"https://example.com/p{i}.pdf" for i in range(5)]
        result = dispatch_papers(self._processing_state(urls))
        assert len(result) == 5

    def test_send_targets_process_paper_node(self):
        from agents.master_nodes import dispatch_papers

        result = dispatch_papers(self._processing_state(["https://example.com/p1.pdf"]))
        # Each Send should target "process_paper"
        assert result[0].node == "process_paper"

    def test_send_payload_has_required_fields(self):
        from agents.master_nodes import dispatch_papers

        result = dispatch_papers(self._processing_state(["https://example.com/p1.pdf"]))
        payload = result[0].arg
        required = {"url", "paper_id", "date_str", "status", "error_log"}
        assert required.issubset(set(payload.keys()))

    def test_send_paper_ids_start_at_one(self):
        from agents.master_nodes import dispatch_papers

        urls = ["https://a.com", "https://b.com", "https://c.com"]
        result = dispatch_papers(self._processing_state(urls))
        ids = [s.arg["paper_id"] for s in result]
        assert ids == [1, 2, 3]


class TestRouteAfterAggregate:
    def _state(self, status: str) -> WorkflowState:
        return {
            "date_str": "260322",
            "manuscripts": [],
            "total_count": 0,
            "completed_count": 0,
            "failed_count": 0,
            "results": {},
            "paper_results": [],
            "status": status,
            "errors": [],
        }

    def test_returns_export_when_exporting(self):
        from agents.master_nodes import route_after_aggregate

        assert route_after_aggregate(self._state("exporting")) == "export"

    def test_returns_end_when_failed(self):
        from agents.master_nodes import route_after_aggregate
        from langgraph.constants import END

        assert route_after_aggregate(self._state("failed")) is END

    def test_returns_end_for_unknown_status(self):
        from agents.master_nodes import route_after_aggregate
        from langgraph.constants import END

        assert route_after_aggregate(self._state("initializing")) is END


class TestPaperRouting:
    def _paper(self, status: str, **kwargs) -> PaperState:
        base: PaperState = {
            "url": "https://example.com/p.pdf",
            "paper_id": 1,
            "date_str": "260322",
            "status": status,
            "file_path": None,
            "file_md5": None,
            "file_size": None,
            "image_path": None,
            "ocr_content": None,
            "review_content": None,
            "retry_count": 0,
            "error_log": [],
            "duration": None,
            "ocr_pages": None,
            "ocr_duration": None,
            "llm_tokens": None,
            "llm_model": None,
        }
        base.update(kwargs)
        return base

    def test_route_after_download_success(self):
        from agents.nodes import route_after_download

        s = self._paper(
            "downloaded", file_path="/tmp/p.pdf", file_md5="abc", file_size=1000
        )
        assert route_after_download(s) == "convert"

    def test_route_after_download_failure(self):
        from agents.nodes import route_after_download

        assert route_after_download(self._paper("failed")) == "save"

    def test_route_after_convert_success(self):
        from agents.nodes import route_after_convert

        s = self._paper("converted", image_path="/tmp/p.png")
        assert route_after_convert(s) == "ocr"

    def test_route_after_convert_failure(self):
        from agents.nodes import route_after_convert

        assert route_after_convert(self._paper("failed")) == "save"

    def test_route_after_ocr_success(self):
        from agents.nodes import route_after_ocr

        s = self._paper("text_extracted", ocr_content="some text")
        assert route_after_ocr(s) == "review"

    def test_route_after_ocr_failure(self):
        from agents.nodes import route_after_ocr

        assert route_after_ocr(self._paper("failed")) == "save"

    def test_route_after_review_always_save(self):
        from agents.nodes import route_after_review

        assert route_after_review(self._paper("completed")) == "save"
        assert route_after_review(self._paper("failed")) == "save"


# ════════════════════════════════════════════════════════════════════════════
# aggregate_node
# ════════════════════════════════════════════════════════════════════════════


class TestAggregateNode:
    def _paper_state(self, paper_id: int, url: str, status: str) -> PaperState:
        return {
            "url": url,
            "paper_id": paper_id,
            "date_str": "260322",
            "status": status,
            "file_path": None,
            "file_md5": None,
            "file_size": None,
            "image_path": None,
            "ocr_content": None,
            "review_content": None,
            "retry_count": 0,
            "error_log": [],
            "duration": None,
            "ocr_pages": None,
            "ocr_duration": None,
            "llm_tokens": None,
            "llm_model": None,
        }

    def _wf_state(self, paper_results: list) -> WorkflowState:
        return {
            "date_str": "260322",
            "manuscripts": [],
            "total_count": len(paper_results),
            "completed_count": 0,
            "failed_count": 0,
            "results": {},
            "paper_results": paper_results,
            "status": "processing",
            "errors": [],
        }

    def test_counts_completed_papers(self):
        from agents.master_nodes import aggregate_node

        papers = [
            self._paper_state(1, "https://a.com", "completed"),
            self._paper_state(2, "https://b.com", "completed"),
            self._paper_state(3, "https://c.com", "failed"),
        ]
        result = aggregate_node(self._wf_state(papers))
        assert result["completed_count"] == 2
        assert result["failed_count"] == 1

    def test_sets_status_to_exporting(self):
        from agents.master_nodes import aggregate_node

        papers = [self._paper_state(1, "https://a.com", "completed")]
        result = aggregate_node(self._wf_state(papers))
        assert result["status"] == "exporting"

    def test_builds_results_dict_keyed_by_url(self):
        from agents.master_nodes import aggregate_node

        papers = [
            self._paper_state(1, "https://a.com", "completed"),
            self._paper_state(2, "https://b.com", "failed"),
        ]
        result = aggregate_node(self._wf_state(papers))
        assert "https://a.com" in result["results"]
        assert "https://b.com" in result["results"]

    def test_handles_empty_paper_results(self):
        from agents.master_nodes import aggregate_node

        result = aggregate_node(self._wf_state([]))
        assert result["completed_count"] == 0
        assert result["failed_count"] == 0
        assert result["status"] == "exporting"
