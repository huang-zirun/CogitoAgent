"""
Master Orchestration Graph — Phase 3 Implementation
====================================================

Architecture: LangGraph Map-Reduce (fan-out / fan-in)

    START
      ↓
    initialize          ← read manuscripts.txt, create project structure
      ↓  (conditional edge — dispatch_papers routing fn)
    process_paper ×N    ← each paper runs through the full paper_graph in parallel
      ↓  (fan-in via operator.add reducer on WorkflowState.paper_results)
    aggregate           ← count completed / failed, build results dict
      ↓  (conditional edge — route_after_aggregate)
    export              ← generate final .docx
      ↓
    END

Key design decisions (Phase 3):
  • `dispatch_papers` is a *conditional-edge routing function*, NOT a node.
    LangGraph only allows Send objects to be returned from edge routing
    functions; returning them from a regular node is invalid.
  • `process_paper_node` is a thin async wrapper node.  Each Send invocation
    from dispatch_papers lands here with a PaperState-shaped dict.  The node
    delegates to the compiled paper_graph and returns the result as
    {"paper_results": [<PaperState>]} so that the operator.add reducer in
    WorkflowState accumulates all parallel results into a single list.
  • `WorkflowState.paper_results` carries an `Annotated[List[PaperState],
    operator.add]` type annotation (see core/state.py) which is the reducer
    LangGraph uses to merge updates from every parallel branch.
  • The compiled paper_graph singleton is imported here but only *invoked*
    inside process_paper_node — it is never added as a subgraph node to the
    master workflow.  This avoids the PaperState ↔ WorkflowState type
    mismatch that would occur when embedding a compiled subgraph directly.
"""

from langgraph.graph import StateGraph, END

from core.state import WorkflowState
from agents.master_nodes import (
    initialize_node,
    process_paper_node,
    aggregate_node,
    export_node,
    dispatch_papers,
    route_after_aggregate,
)


# ---------------------------------------------------------------------------
# Graph factory
# ---------------------------------------------------------------------------

def create_master_graph():
    """
    Build and compile the master orchestration StateGraph.

    Returns:
        A compiled LangGraph graph that accepts WorkflowState.
    """
    workflow = StateGraph(WorkflowState)

    # ── Nodes ──────────────────────────────────────────────────────────────
    workflow.add_node("initialize",     initialize_node)
    workflow.add_node("process_paper",  process_paper_node)   # fan-out target
    workflow.add_node("aggregate",      aggregate_node)        # fan-in collector
    workflow.add_node("export",         export_node)

    # ── Entry point ────────────────────────────────────────────────────────
    workflow.set_entry_point("initialize")

    # ── Fan-out edge ───────────────────────────────────────────────────────
    # dispatch_papers returns either:
    #   • [Send("process_paper", <PaperState>), ...]  — one per manuscript
    #   • END                                         — nothing to process
    workflow.add_conditional_edges(
        "initialize",
        dispatch_papers,
        ["process_paper", END],   # exhaustive list of possible destinations
    )

    # ── Fan-in edge ────────────────────────────────────────────────────────
    # When ALL parallel process_paper tasks finish, LangGraph automatically
    # triggers the aggregate node exactly once with all accumulated results.
    workflow.add_edge("process_paper", "aggregate")

    # ── Post-aggregate routing ─────────────────────────────────────────────
    workflow.add_conditional_edges(
        "aggregate",
        route_after_aggregate,
        {"export": "export", END: END},
    )

    # ── Terminal edge ──────────────────────────────────────────────────────
    workflow.add_edge("export", END)

    return workflow.compile()


# ---------------------------------------------------------------------------
# Module-level singleton (compiled once at import time)
# ---------------------------------------------------------------------------

master_graph = create_master_graph()


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

async def run_workflow(
    date_str: str,
    input_mode: str = "auto",
    refresh_inputs: bool = False,
) -> WorkflowState:
    """
    Execute the complete peer-review workflow for today's batch.

    Args:
        date_str: Date string in YYMMDD format (e.g. "250115").

    Returns:
        Final WorkflowState containing per-paper results, counts, and status.
    """
    initial_state: WorkflowState = {
        "date_str":        date_str,
        "input_mode":      input_mode,
        "refresh_inputs":  refresh_inputs,
        "manuscripts":     [],
        "total_count":     0,
        "completed_count": 0,
        "failed_count":    0,
        "results":         {},
        "paper_results":   [],   # Annotated[List[PaperState], operator.add]
        "status":          "initializing",
        "errors":          [],
    }

    result: WorkflowState = await master_graph.ainvoke(initial_state)
    return result
