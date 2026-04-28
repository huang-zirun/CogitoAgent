"""
Progress tracking system for workflow execution
Provides real-time visibility into processing status
Phase 5: Added activity log, reset(), and get_paper_status_list()
"""
import time
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime

from core.utils import derive_paper_status, empty_paper_stages, infer_paper_stages


@dataclass
class PaperProgress:
    """Progress information for a single paper"""
    paper_id: int
    url: str
    source: str = ""
    source_type: str = "url"
    display_name: str = ""
    status: str = 'pending'
    current_step: str = 'queued'
    stages: Dict[str, str] = field(default_factory=empty_paper_stages)
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    active_error: Optional[str] = None

    @property
    def duration(self) -> Optional[float]:
        if self.start_time is None:
            return None
        end = self.end_time or time.time()
        return end - self.start_time

    @property
    def duration_str(self) -> str:
        if self.duration is None:
            return "N/A"
        mins, secs = divmod(int(self.duration), 60)
        return f"{mins}m {secs}s" if mins > 0 else f"{secs}s"


@dataclass
class ActivityEntry:
    """A single activity log entry"""
    timestamp: str
    message: str
    level: str = "info"   # info | success | error | warning


@dataclass
class WorkflowProgress:
    """Overall workflow progress"""
    total_papers: int = 0
    completed: int = 0
    failed: int = 0
    in_progress: int = 0
    start_time: float = field(default_factory=time.time)
    papers: Dict[int, PaperProgress] = field(default_factory=dict)

    @property
    def pending(self) -> int:
        return self.total_papers - self.completed - self.failed - self.in_progress

    @property
    def completion_rate(self) -> float:
        if self.total_papers == 0:
            return 0.0
        return (self.completed / self.total_papers) * 100

    @property
    def elapsed_time(self) -> float:
        return time.time() - self.start_time

    @property
    def elapsed_time_str(self) -> str:
        mins, secs = divmod(int(self.elapsed_time), 60)
        hours, mins = divmod(mins, 60)
        if hours > 0:
            return f"{hours}h {mins}m {secs}s"
        elif mins > 0:
            return f"{mins}m {secs}s"
        else:
            return f"{secs}s"

    @property
    def eta_str(self) -> str:
        if self.completed == 0:
            return "Calculating..."
        avg_time_per_paper = self.elapsed_time / self.completed
        remaining = self.total_papers - self.completed - self.failed
        if remaining <= 0:
            return "Done"
        eta_seconds = avg_time_per_paper * remaining
        mins, secs = divmod(int(eta_seconds), 60)
        hours, mins = divmod(mins, 60)
        if hours > 0:
            return f"{hours}h {mins}m"
        elif mins > 0:
            return f"{mins}m {secs}s"
        else:
            return f"{secs}s"


class ProgressTracker:
    """
    Thread-safe progress tracker for the workflow.
    Singleton pattern ensures global visibility.
    Phase 5: Added activity log, reset(), get_paper_status_list().
    """

    _instance: Optional['ProgressTracker'] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, 'initialized'):
            self.progress = WorkflowProgress()
            self._activity_log: List[ActivityEntry] = []
            self._max_log: int = 100
            self.initialized = True

    # ── Lifecycle ─────────────────────────────────────────────────────────

    def initialize(self, total_papers: int, papers: List[object]):
        """Initialize tracker with paper list (call at workflow start)."""
        self.progress = WorkflowProgress(total_papers=total_papers)
        for i, item in enumerate(papers, start=1):
            if isinstance(item, dict):
                source_type = item.get("source_type", "url")
                source = item.get("source") or item.get("url", "")
                display_name = item.get("display_name") or item.get("filename") or source
                url = item.get("url") or (source if source_type == "url" else display_name)
                stages = infer_paper_stages(item)
                status = item.get("status") or derive_paper_status(stages)
                self.progress.papers[i] = PaperProgress(
                    paper_id=i,
                    url=url,
                    source=source,
                    source_type=source_type,
                    display_name=display_name,
                    stages=stages,
                    status=status,
                    active_error=(item.get("error_log") or [None])[-1] if status == "failed" else None,
                )
            else:
                self.progress.papers[i] = PaperProgress(
                    paper_id=i,
                    url=str(item),
                    source=str(item),
                    source_type="url",
                    display_name=str(item),
                )

    def reset(self):
        """Reset tracker for a fresh workflow run."""
        self.progress = WorkflowProgress()
        self._activity_log = []

    # ── Paper state ───────────────────────────────────────────────────────

    def start_paper(self, paper_id: int):
        """Mark paper as in-progress."""
        if paper_id in self.progress.papers:
            paper = self.progress.papers[paper_id]
            paper.status = 'in_progress'
            paper.start_time = time.time()
            paper.active_error = None
            self.progress.in_progress += 1

    def update_step(self, paper_id: int, step: str):
        """Update the current processing step shown for a paper."""
        if paper_id in self.progress.papers:
            self.progress.papers[paper_id].current_step = step

    def update_stage(self, paper_id: int, stage: str, value: str):
        """Update one canonical stage and refresh coarse status."""
        if paper_id not in self.progress.papers:
            return
        paper = self.progress.papers[paper_id]
        paper.stages[stage] = value
        paper.status = derive_paper_status(paper.stages)

    def apply_state(self, paper_id: int, state: dict):
        """Merge canonical paper state into the live tracker."""
        if paper_id not in self.progress.papers:
            return
        paper = self.progress.papers[paper_id]
        if state.get("stages"):
            paper.stages = dict(state["stages"])
        if state.get("status"):
            paper.status = state["status"]
        else:
            paper.status = derive_paper_status(paper.stages)
        if state.get("display_name"):
            paper.display_name = state["display_name"]
        if state.get("source") is not None:
            paper.source = state["source"]
        if state.get("url") is not None:
            paper.url = state["url"] or paper.url
        if paper.status == "failed" and state.get("error_log"):
            paper.active_error = state["error_log"][-1]
        elif paper.status != "failed":
            paper.active_error = None

    def complete_paper(self, paper_id: int, success: bool = True,
                       error: Optional[str] = None):
        """
        Mark paper as completed or failed.
        Idempotent – safe to call multiple times.
        """
        if paper_id not in self.progress.papers:
            return
        paper = self.progress.papers[paper_id]
        if paper.end_time is not None:
            return  # already finalised
        paper.end_time = time.time()
        if success:
            paper.status = 'completed'
        else:
            paper.status = 'failed'
        paper.active_error = None if success else error
        self.progress.in_progress = max(0, self.progress.in_progress - 1)
        if success:
            self.progress.completed += 1
        else:
            self.progress.failed += 1

    # ── Activity log ──────────────────────────────────────────────────────

    def log(self, message: str, level: str = "info"):
        """
        Append an entry to the rolling activity log.
        level: 'info' | 'success' | 'error' | 'warning'
        """
        entry = ActivityEntry(
            timestamp=datetime.now().strftime("%H:%M:%S"),
            message=message,
            level=level,
        )
        self._activity_log.append(entry)
        # Keep only the most recent entries
        if len(self._activity_log) > self._max_log:
            self._activity_log = self._activity_log[-self._max_log:]

    def get_activity_log(self) -> List[dict]:
        """Return the activity log as a list of plain dicts (JSON-safe)."""
        return [
            {"timestamp": e.timestamp, "message": e.message, "level": e.level}
            for e in self._activity_log
        ]

    # ── Serialisation helpers ─────────────────────────────────────────────

    def get_paper_status_list(self) -> List[dict]:
        """Return a list of paper status dicts for API/SSE serialisation."""
        return [
            {
                "paper_id":         paper.paper_id,
                "url":              paper.url,
                "source":           paper.source,
                "source_type":      paper.source_type,
                "display_name":     paper.display_name or paper.url,
                "status":           paper.status,
                "current_step":     paper.current_step,
                "stages":           dict(paper.stages),
                "duration_str":     paper.duration_str,
                "duration_seconds": paper.duration,
                "active_error":     paper.active_error,
                "error":            paper.active_error,
            }
            for paper in self.progress.papers.values()
        ]

    # ── Console helpers ───────────────────────────────────────────────────

    def get_summary(self) -> str:
        p = self.progress
        return (
            f"Progress: {p.completed + p.failed}/{p.total_papers} "
            f"(ok {p.completed} | failed {p.failed} | "
            f"running {p.in_progress} | pending {p.pending}) "
            f"| {p.completion_rate:.1f}% "
            f"| Elapsed: {p.elapsed_time_str} | ETA: {p.eta_str}"
        )

    def print_summary(self):
        print(f"\n{self.get_summary()}")

    def print_detailed(self):
        print("\n" + "=" * 80)
        print("DETAILED PROGRESS")
        print("=" * 80)
        for paper_id in sorted(self.progress.papers.keys()):
            paper = self.progress.papers[paper_id]
            icon = {
                'pending': '[ ]',
                'in_progress': '[~]',
                'completed': '[OK]',
                'failed': '[X]',
            }.get(paper.status, '[?]')
            url_short = paper.url[:60] + "..." if len(paper.url) > 60 else paper.url
            print(f"{icon} Paper {paper_id:2d} | {paper.status:11s} | "
                  f"{paper.current_step:18s} | {paper.duration_str:8s} | {url_short}")
            if paper.active_error:
                print(f"              Error: {paper.active_error}")
        print("=" * 80)
        print(self.get_summary())
        print("=" * 80 + "\n")


# Global singleton
progress_tracker = ProgressTracker()
