"""
State definitions for LangGraph workflow
"""
import operator
from typing import TypedDict, Optional, List, Dict, Any, Literal, Annotated


SourceType = Literal["url", "local_file"]
InputMode = Literal["auto", "txt", "folder", "mixed"]
StageName = Literal["acquire", "convert", "ocr", "review"]
StageStatus = Literal["pending", "running", "completed", "failed", "skipped"]


class PaperStages(TypedDict):
    """Canonical per-paper stage state."""

    acquire: StageStatus
    convert: StageStatus
    ocr: StageStatus
    review: StageStatus


class ManuscriptSource(TypedDict, total=False):
    """A raw source discovered before it is merged into a batch."""

    source_type: SourceType
    source: str
    display_name: str
    filename: str
    md5: str
    file_size: int


class PaperRecord(TypedDict, total=False):
    """Canonical persisted record for one manuscript in manuscripts.json."""

    id: str
    source_type: SourceType
    source: str
    display_name: str
    url: str
    filename: str
    file_path: str
    md5: str
    file_size: int
    png_filename: str
    image_path: str
    ocr_content: str
    review: str
    stages: PaperStages
    status: str
    error_log: List[str]
    retry_count: int
    ocr_pages: int
    ocr_duration: float
    llm_tokens: Dict[str, int]
    llm_model: str


class PaperState(TypedDict, total=False):
    """State for processing a single paper"""

    # Input
    id: str
    source_type: SourceType
    source: str
    display_name: str
    url: str  # Backwards-compatible alias for URL sources; empty for local PDFs.
    filename: Optional[str]
    paper_id: int
    date_str: str

    # Processing state
    stages: PaperStages
    status: Literal[
        'pending',
        'in_progress',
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
    input_mode: InputMode
    refresh_inputs: bool
    manuscripts: List[PaperRecord]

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
