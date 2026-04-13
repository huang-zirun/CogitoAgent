"""
State definitions for LangGraph workflow
"""
import operator
from typing import TypedDict, Optional, List, Dict, Any, Literal, Annotated


class PaperState(TypedDict):
    """State for processing a single paper"""

    # Input
    url: str
    paper_id: int
    date_str: str

    # Processing state
    status: Literal[
        'pending',
        'downloading',
        'downloaded',
        'converting',
        'converted',
        'extracting_text',
        'text_extracted',
        'reviewing',
        'completed',
        'failed'
    ]

    # Results
    file_path: Optional[str]
    file_md5: Optional[str]
    file_size: Optional[int]
    image_path: Optional[str]
    ocr_content: Optional[str]
    review_content: Optional[str]

    # Metadata
    retry_count: int
    error_log: List[str]
    duration: Optional[float]

    # API usage tracking
    ocr_pages: Optional[int]
    ocr_duration: Optional[float]
    llm_tokens: Optional[Dict[str, int]]
    llm_model: Optional[str]


class WorkflowState(TypedDict):
    """Global workflow state"""

    # Workflow metadata
    date_str: str
    manuscripts: List[str]  # List of URLs

    # Progress tracking
    total_count: int
    completed_count: int
    failed_count: int

    # Aggregated results by URL (populated by aggregate_node)
    results: Dict[str, PaperState]

    # Accumulated paper results from parallel fan-out branches.
    # operator.add is the reducer: each process_paper_node call appends
    # [PaperState] to this list, so all parallel results are collected here.
    paper_results: Annotated[List[PaperState], operator.add]

    # Workflow status
    status: Literal['initializing', 'processing', 'exporting', 'completed', 'failed']

    # Error tracking
    errors: List[str]


class DownloadResult(TypedDict):
    """Result from download service"""
    success: bool
    file_path: Optional[str]
    md5: Optional[str]
    size_bytes: Optional[int]
    duration: float
    retries_used: int
    error: Optional[str]


class OCRResult(TypedDict):
    """Result from OCR service"""
    success: bool
    content: Optional[str]
    pages: Optional[int]
    duration: float
    error: Optional[str]


class ReviewResult(TypedDict):
    """Result from LLM review service"""
    success: bool
    review: Optional[str]
    model: Optional[str]
    tokens: Optional[Dict[str, int]]
    duration: float
    error: Optional[str]
