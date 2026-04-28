"""
Paper Processing Subgraph
Defines the StateGraph for processing a single manuscript
"""
from typing import TypedDict, Annotated
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

from core.state import PaperState
from agents.nodes import (
    download_node,
    convert_node,
    ocr_node,
    review_node,
    save_node,
    route_after_download,
    route_after_convert,
    route_after_ocr,
    route_after_review
)
from core.utils import empty_paper_stages


def create_paper_graph():
    """
    Create the StateGraph for processing a single paper

    Flow:
    START -> download -> convert -> ocr -> review -> save -> END

    Each step has conditional routing for error handling
    """

    # Create the graph
    workflow = StateGraph(PaperState)

    # Add nodes
    workflow.add_node("download", download_node)
    workflow.add_node("convert", convert_node)
    workflow.add_node("ocr", ocr_node)
    workflow.add_node("review", review_node)
    workflow.add_node("save", save_node)

    # Set entry point
    workflow.set_entry_point("download")

    # Add conditional edges
    workflow.add_conditional_edges(
        "download",
        route_after_download,
        {
            "convert": "convert",
            "save": "save"  # Failed, skip to save
        }
    )

    workflow.add_conditional_edges(
        "convert",
        route_after_convert,
        {
            "ocr": "ocr",
            "save": "save"  # Failed, skip to save
        }
    )

    workflow.add_conditional_edges(
        "ocr",
        route_after_ocr,
        {
            "review": "review",
            "save": "save"  # Failed, skip to save
        }
    )

    workflow.add_conditional_edges(
        "review",
        route_after_review,
        {
            "save": "save"  # Always save after review
        }
    )

    # Save is the final node
    workflow.add_edge("save", END)

    # Compile the graph
    return workflow.compile()


# Create singleton instance
paper_graph = create_paper_graph()


async def process_paper(url: str, paper_id: int, date_str: str) -> PaperState:
    """
    Process a single paper through the entire workflow

    Args:
        url: Manuscript URL
        paper_id: Sequential paper ID
        date_str: Date string (YYMMDD)

    Returns:
        Final PaperState after processing
    """
    # Initialize state
    initial_state: PaperState = {
        'id': f'paper_{paper_id:03d}',
        'source_type': 'url',
        'source': url,
        'display_name': url,
        'url': url,
        'filename': None,
        'paper_id': paper_id,
        'date_str': date_str,
        'stages': empty_paper_stages(),
        'status': 'pending',
        'file_path': None,
        'file_md5': None,
        'file_size': None,
        'image_path': None,
        'ocr_content': None,
        'review_content': None,
        'retry_count': 0,
        'error_log': [],
        'duration': None,
        'ocr_pages': None,
        'ocr_duration': None,
        'llm_tokens': None,
        'llm_model': None
    }

    # Run the graph
    result = await paper_graph.ainvoke(initial_state)

    return result
