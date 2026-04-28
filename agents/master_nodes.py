"""
Master-level nodes for the orchestration graph.
"""

import time
from typing import Any, Dict, List

from langgraph.constants import END, Send

from agents.paper_graph import paper_graph
from core.progress import progress_tracker
from core.state import PaperRecord, PaperState, WorkflowState
from services import ExportService, InputService
from core.utils import derive_paper_status, load_manuscripts_json, paper_record_to_state


def initialize_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Prepare the batch state, initialise progress tracking, and expose the
    canonical paper list to the workflow.
    """
    print("\n[Initialize] Starting workflow initialization...")

    try:
        date_str = state["date_str"]
        input_mode = state.get("input_mode", "auto")
        refresh_inputs = state.get("refresh_inputs", False)

        input_service = InputService()
        manuscripts_data = input_service.prepare_batch(
            date_str,
            input_mode=input_mode,
            refresh_inputs=refresh_inputs,
        )
        papers: List[PaperRecord] = manuscripts_data.get("papers", [])

        if not papers:
            msg = "No manuscripts found in the selected inputs or existing batch"
            print(f"[Initialize] X {msg}")
            progress_tracker.log(f"Initialization failed: {msg}", "error")
            return {
                "status": "failed",
                "errors": state.get("errors", []) + [msg],
                "manuscripts": [],
                "total_count": 0,
                "paper_results": [],
            }

        print(f"[Initialize] Found {len(papers)} manuscript(s)")
        print(f"[Initialize] Created directory: {date_str}/")

        progress_tracker.initialize(len(papers), papers)
        progress_tracker.log(
            f"Workflow started - {len(papers)} paper(s) queued for processing",
            "info",
        )

        return {
            "status": "processing",
            "manuscripts": papers,
            "total_count": len(papers),
            "completed_count": 0,
            "failed_count": 0,
            "results": {},
            "paper_results": [],
        }

    except Exception as exc:
        error_msg = f"Initialization failed: {exc}"
        print(f"[Initialize] X {error_msg}")
        progress_tracker.log(error_msg, "error")
        return {
            "status": "failed",
            "errors": state.get("errors", []) + [error_msg],
            "manuscripts": [],
            "total_count": 0,
            "paper_results": [],
        }


async def process_paper_node(state: PaperState) -> Dict[str, Any]:
    """
    Wrapper node executed once per paper via the Send API.
    """
    paper_id: int = state["paper_id"]
    display_name = state.get("display_name") or state.get("source") or state.get("url", "")
    start_time = time.time()

    progress_tracker.start_paper(paper_id)
    progress_tracker.log(f"Paper {paper_id}: processing started ({display_name})", "info")

    try:
        result: PaperState = await paper_graph.ainvoke(state)

        duration = time.time() - start_time
        final_result = {**result, "duration": duration}

        stages = final_result.get("stages")
        status = derive_paper_status(stages) if stages else final_result.get("status", "unknown")
        success = status == "completed"
        error_msg = None
        if not success and final_result.get("error_log"):
            error_msg = final_result["error_log"][-1]

        progress_tracker.complete_paper(paper_id, success=success, error=error_msg)
        progress_tracker.apply_state(paper_id, {**final_result, "status": status})
        final_result["status"] = status

        if success:
            progress_tracker.log(
                f"Paper {paper_id}: completed ({duration:.1f}s)",
                "success",
            )
        else:
            short_err = (error_msg or "unknown error")[:80]
            progress_tracker.log(
                f"Paper {paper_id}: failed - {short_err}",
                "error",
            )

        short_name = display_name[:70] + ("..." if len(display_name) > 70 else "")
        print(f"  [Paper {paper_id}] {status.upper()} ({duration:.1f}s): {short_name}")

        return {"paper_results": [final_result]}

    except Exception as exc:
        duration = time.time() - start_time
        error_msg = f"Paper {paper_id} raised unhandled exception: {exc}"
        print(f"  [Paper {paper_id}] Exception after {duration:.1f}s: {exc}")

        failed_state: PaperState = {
            **state,
            "status": "failed",
            "duration": duration,
            "error_log": list(state.get("error_log", [])) + [error_msg],
        }

        progress_tracker.complete_paper(paper_id, success=False, error=error_msg)
        progress_tracker.log(
            f"Paper {paper_id}: crashed - {str(exc)[:80]}",
            "error",
        )

        return {"paper_results": [failed_state]}


def aggregate_node(state: WorkflowState) -> Dict[str, Any]:
    """Collect final PaperState results and build summary counts."""
    print("\n[Aggregate] Collecting results from parallel tasks...")

    paper_results: List[PaperState] = state.get("paper_results", [])

    completed = 0
    failed = 0
    results: Dict[str, Any] = {}

    for paper_state in paper_results:
        paper_key = paper_state.get("id") or f"paper_{paper_state.get('paper_id', 0):03d}"
        status = paper_state.get("status", "failed")
        if status == "completed":
            completed += 1
        else:
            failed += 1
        results[paper_key] = paper_state

    print(f"[Aggregate] Completed : {completed}")
    print(f"[Aggregate] Failed    : {failed}")

    progress_tracker.log(
        f"All papers processed - {completed} succeeded, {failed} failed",
        "info",
    )
    progress_tracker.print_summary()

    return {
        "status": "exporting",
        "completed_count": completed,
        "failed_count": failed,
        "results": results,
    }


def export_node(state: WorkflowState) -> Dict[str, Any]:
    """Read manuscripts.json and render the final Word document."""
    print("\n[Export] Generating Word document...")
    progress_tracker.log("Generating Word document...", "info")

    date_str = state["date_str"]

    try:
        manuscripts_data = load_manuscripts_json(date_str)
        export_service = ExportService()
        docx_path = export_service.generate_docx(date_str, manuscripts_data)
        print(f"[Export] Document generated: {docx_path}")
        progress_tracker.log(f"Word document saved: {docx_path}", "success")
        return {"status": "completed"}

    except Exception as exc:
        error_msg = f"Export failed: {exc}"
        print(f"[Export] X {error_msg}")
        progress_tracker.log(error_msg, "error")
        return {
            "status": "failed",
            "errors": state.get("errors", []) + [error_msg],
        }


def dispatch_papers(state: WorkflowState):
    """Fan out one Send payload per manuscript."""
    if state["status"] != "processing":
        print("[Dispatch] Initialization failed - ending workflow.")
        return END

    manuscripts: List[PaperRecord] = state["manuscripts"]
    date_str: str = state["date_str"]

    print(f"\n[Dispatch] Fanning out {len(manuscripts)} paper(s) for parallel processing...")

    sends = []
    for paper_id, paper in enumerate(manuscripts, start=1):
        sends.append(Send("process_paper", paper_record_to_state(paper, paper_id, date_str)))

    return sends


def route_after_aggregate(state: WorkflowState) -> str:
    """Route after aggregation: export if there is anything to export."""
    if state["status"] == "exporting":
        return "export"
    return END
