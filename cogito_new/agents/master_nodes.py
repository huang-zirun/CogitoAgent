"""
Master-level nodes for the orchestration graph.

Phase 3: Fan-out/fan-in via LangGraph Send API.
Phase 4: Centralised completion tracking; PaperState.duration populated.
Phase 5: Activity log integration via progress_tracker.log().
"""

import os
import asyncio
import time
from typing import Any, Dict, List

from langgraph.constants import Send, END

from core.state import PaperState, WorkflowState
from core.progress import progress_tracker
from services import ExportService
from utils import (
    initialize_project,
    load_manuscripts_json,
    read_manuscripts_txt,
)
from agents.paper_graph import paper_graph


# ---------------------------------------------------------------------------
# initialize_node
# ---------------------------------------------------------------------------

def initialize_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Read manuscripts.txt, create the date directory and manuscripts.json,
    initialise the progress tracker, and populate WorkflowState.manuscripts.
    """
    print("\n[Initialize] Starting workflow initialization...")

    try:
        links = read_manuscripts_txt()

        if not links:
            msg = "No manuscript links found in manuscripts.txt"
            print(f"[Initialize] ❌ {msg}")
            progress_tracker.log(f"❌ Initialization failed: {msg}", "error")
            return {
                "status": "failed",
                "errors": state.get("errors", []) + [msg],
                "manuscripts": [],
                "total_count": 0,
                "paper_results": [],
            }

        date_str = state["date_str"]
        initialize_project(date_str, links)

        print(f"[Initialize] ✅ Found {len(links)} manuscript(s)")
        print(f"[Initialize] ✅ Created directory: {date_str}/")

        progress_tracker.initialize(len(links), links)
        progress_tracker.log(
            f"Workflow started — {len(links)} paper(s) queued for processing", "info"
        )

        return {
            "status": "processing",
            "manuscripts": links,
            "total_count": len(links),
            "completed_count": 0,
            "failed_count": 0,
            "results": {},
            "paper_results": [],
        }

    except Exception as exc:
        error_msg = f"Initialization failed: {exc}"
        print(f"[Initialize] ❌ {error_msg}")
        progress_tracker.log(f"❌ {error_msg}", "error")
        return {
            "status": "failed",
            "errors": state.get("errors", []) + [error_msg],
            "manuscripts": [],
            "total_count": 0,
            "paper_results": [],
        }


# ---------------------------------------------------------------------------
# process_paper_node  (fan-out target)
# ---------------------------------------------------------------------------

async def process_paper_node(state: PaperState) -> Dict[str, Any]:
    """
    Wrapper node executed once per paper via the Send API.

    Receives a PaperState-shaped dict, runs the compiled paper_graph,
    then returns {"paper_results": [<final PaperState>]} so that the
    operator.add reducer accumulates all parallel results.
    """
    paper_id: int = state["paper_id"]
    url: str      = state["url"]
    start_time    = time.time()

    progress_tracker.start_paper(paper_id)
    progress_tracker.log(f"Paper {paper_id}: processing started", "info")

    try:
        result: PaperState = await paper_graph.ainvoke(state)

        duration     = time.time() - start_time
        final_result = {**result, "duration": duration}

        status  = final_result.get("status", "unknown")
        success = (status == "completed")
        error_msg = None
        if not success and final_result.get("error_log"):
            error_msg = final_result["error_log"][-1]

        progress_tracker.complete_paper(paper_id, success=success, error=error_msg)

        if success:
            progress_tracker.log(
                f"Paper {paper_id}: completed ✅ ({duration:.1f}s)", "success"
            )
        else:
            short_err = (error_msg or "unknown error")[:80]
            progress_tracker.log(
                f"Paper {paper_id}: failed ❌ — {short_err}", "error"
            )

        icon      = "✅" if success else "❌"
        short_url = url[:70] + ("..." if len(url) > 70 else "")
        print(f"  [Paper {paper_id}] {icon} {status.upper()} ({duration:.1f}s): {short_url}")

        return {"paper_results": [final_result]}

    except Exception as exc:
        duration  = time.time() - start_time
        error_msg = f"Paper {paper_id} raised unhandled exception: {exc}"
        print(f"  [Paper {paper_id}] ❌ Exception after {duration:.1f}s: {exc}")

        failed_state: PaperState = {
            **state,
            "status":    "failed",
            "duration":  duration,
            "error_log": list(state.get("error_log", [])) + [error_msg],
        }

        progress_tracker.complete_paper(paper_id, success=False, error=error_msg)
        progress_tracker.log(
            f"Paper {paper_id}: crashed ❌ — {str(exc)[:80]}", "error"
        )

        return {"paper_results": [failed_state]}


# ---------------------------------------------------------------------------
# aggregate_node
# ---------------------------------------------------------------------------

def aggregate_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Fan-in node: collects all PaperState results accumulated via operator.add
    and produces summary counts + a URL-keyed results dict for the export node.
    """
    print("\n[Aggregate] Collecting results from parallel tasks...")

    paper_results: List[PaperState] = state.get("paper_results", [])

    completed = 0
    failed    = 0
    results: Dict[str, Any] = {}

    for paper_state in paper_results:
        url    = paper_state.get("url", "")
        status = paper_state.get("status", "failed")
        if status == "completed":
            completed += 1
        else:
            failed += 1
        results[url] = paper_state

    print(f"[Aggregate] ✅ Completed : {completed}")
    print(f"[Aggregate] ❌ Failed    : {failed}")

    progress_tracker.log(
        f"All papers processed — {completed} succeeded, {failed} failed", "info"
    )
    progress_tracker.print_summary()

    return {
        "status":          "exporting",
        "completed_count": completed,
        "failed_count":    failed,
        "results":         results,
    }


# ---------------------------------------------------------------------------
# export_node
# ---------------------------------------------------------------------------

def export_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Read manuscripts.json (written incrementally by save_node) and render
    the final Word document.
    """
    print("\n[Export] Generating Word document...")
    progress_tracker.log("Generating Word document…", "info")

    date_str = state["date_str"]

    try:
        manuscripts_data = load_manuscripts_json(date_str)
        export_service   = ExportService()
        docx_path        = export_service.generate_docx(date_str, manuscripts_data)
        print(f"[Export] ✅ Document generated: {docx_path}")
        progress_tracker.log(f"✅ Word document saved: {docx_path}", "success")
        return {"status": "completed"}

    except Exception as exc:
        error_msg = f"Export failed: {exc}"
        print(f"[Export] ❌ {error_msg}")
        progress_tracker.log(f"❌ Export failed: {exc}", "error")
        return {
            "status": "failed",
            "errors": state.get("errors", []) + [error_msg],
        }


# ---------------------------------------------------------------------------
# Routing / edge functions
# ---------------------------------------------------------------------------

def dispatch_papers(state: WorkflowState):
    """
    Conditional-edge routing function called after initialize_node.

    Returns a list of Send objects (one per manuscript) to trigger parallel
    execution of process_paper_node, or END if initialization failed.
    """
    if state["status"] != "processing":
        print("[Dispatch] Initialization failed — ending workflow.")
        return END

    manuscripts: List[str] = state["manuscripts"]
    date_str:    str        = state["date_str"]

    print(f"\n[Dispatch] Fanning out {len(manuscripts)} paper(s) for parallel processing…")

    sends = []
    for paper_id, url in enumerate(manuscripts, start=1):
        initial_paper_state: PaperState = {
            "url":            url,
            "paper_id":       paper_id,
            "date_str":       date_str,
            "status":         "pending",
            "file_path":      None,
            "file_md5":       None,
            "file_size":      None,
            "image_path":     None,
            "ocr_content":    None,
            "review_content": None,
            "retry_count":    0,
            "error_log":      [],
            "duration":       None,
            "ocr_pages":      None,
            "ocr_duration":   None,
            "llm_tokens":     None,
            "llm_model":      None,
        }
        sends.append(Send("process_paper", initial_paper_state))

    return sends


def route_after_aggregate(state: WorkflowState) -> str:
    """Route after aggregation: export if there is anything to export."""
    if state["status"] == "exporting":
        return "export"
    return END
