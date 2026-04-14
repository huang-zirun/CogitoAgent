"""
FastAPI backend for Cogito Agent System.
Provides REST API and Server-Sent Events for real-time monitoring.

Phase 5 improvements:
  - Fan-out SSE: each browser tab gets its own asyncio.Queue.
  - _publish_event uses put_nowait (non-blocking for publisher).
  - SSE generator: 1-second periodic status updates + explicit lifecycle events.
  - Fixed FileResponse path resolution (uses Path(__file__).parent).
  - New endpoints: /api/config, /api/output.
  - progress_tracker.reset() called before each new workflow run.
  - Activity log included in every status update.
"""

import asyncio
import json
import os
from pathlib import Path
from typing import List, Optional
from datetime import datetime

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from core.config import config
from core.progress import progress_tracker
from core.concurrency import concurrency_manager
from agents import run_workflow
from services import InputService
from utils import get_date_string


def _build_allowed_origins() -> List[str]:
    """Return the browser origins allowed to call the API."""
    raw_origins = os.environ.get("COGITO_CORS_ORIGINS", "").strip()
    if raw_origins:
        return [origin.strip().rstrip("/") for origin in raw_origins.split(",") if origin.strip()]

    port = os.environ.get("COGITO_PORT", "9999").strip() or "9999"
    return [
        f"http://127.0.0.1:{port}",
        f"http://localhost:{port}",
    ]

# 鈹€鈹€ Paths 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
_HERE = Path(__file__).parent                        # 鈥?web/
_TEMPLATES = _HERE / "templates"


# 鈹€鈹€ WorkflowManager 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

class WorkflowManager:
    """Manages the current workflow execution and SSE fan-out."""

    def __init__(self):
        self.is_running:   bool               = False
        self.current_task: Optional[asyncio.Task] = None
        self.date_str:     Optional[str]      = None
        self.input_mode:   str                = "auto"
        self.refresh_inputs: bool             = False
        self.last_result:  Optional[dict]     = None
        self._subscribers: List[asyncio.Queue] = []

    # 鈹€鈹€ SSE fan-out 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

    def subscribe(self) -> asyncio.Queue:
        """Create and register a new per-client event queue."""
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        try:
            self._subscribers.remove(q)
        except ValueError:
            pass

    def _publish_event(self, event: dict) -> None:
        """
        Non-blocking fan-out: push *event* to every subscriber queue.
        If a queue is full, the event is silently dropped for that subscriber.
        """
        for q in list(self._subscribers):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    # 鈹€鈹€ Workflow control 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

    async def start_workflow(
        self,
        date_str: str,
        input_mode: str = "auto",
        refresh_inputs: bool = False,
    ) -> dict:
        if self.is_running:
            raise HTTPException(status_code=400, detail="Workflow already running")

        # Reset tracker so the new run starts with a clean slate
        progress_tracker.reset()
        progress_tracker.log(f"Dashboard: workflow started ({date_str})", "info")

        self.is_running  = True
        self.date_str    = date_str
        self.input_mode = input_mode
        self.refresh_inputs = refresh_inputs
        self.last_result = None
        self.current_task = asyncio.create_task(self._run_workflow())
        return {
            "status": "started",
            "date_str": date_str,
            "input_mode": input_mode,
            "refresh_inputs": refresh_inputs,
        }

    async def _run_workflow(self) -> None:
        self._publish_event({
            "type":      "workflow_started",
            "date_str":  self.date_str,
            "timestamp": datetime.now().isoformat(),
        })
        try:
            result = await run_workflow(
                self.date_str,
                input_mode=self.input_mode,
                refresh_inputs=self.refresh_inputs,
            )
            self.last_result = result

            self._publish_event({
                "type":            "workflow_completed",
                "status":          result.get("status"),
                "completed_count": result.get("completed_count", 0),
                "failed_count":    result.get("failed_count", 0),
                "total_count":     result.get("total_count", 0),
                "date_str":        result.get("date_str"),
                "timestamp":       datetime.now().isoformat(),
            })
            progress_tracker.log("Workflow finished successfully", "success")

        except asyncio.CancelledError:
            progress_tracker.log("Workflow was stopped by user", "warning")
            self._publish_event({
                "type":      "workflow_stopped",
                "timestamp": datetime.now().isoformat(),
            })

        except Exception as exc:
            progress_tracker.log(f"Workflow crashed: {exc}", "error")
            self._publish_event({
                "type":      "workflow_error",
                "error":     str(exc),
                "timestamp": datetime.now().isoformat(),
            })

        finally:
            self.is_running = False

    def stop_workflow(self) -> None:
        if self.current_task and not self.current_task.done():
            self.current_task.cancel()
        self.is_running = False

    # 鈹€鈹€ Status snapshot 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

    def get_status(self) -> dict:
        p   = progress_tracker.progress
        con = concurrency_manager.get_status()
        return {
            "is_running": self.is_running,
            "date_str":   self.date_str,
            "input_mode": self.input_mode,
            "progress": {
                "total":           p.total_papers,
                "completed":       p.completed,
                "failed":          p.failed,
                "in_progress":     p.in_progress,
                "pending":         p.pending,
                "completion_rate": p.completion_rate,
                "elapsed_time":    p.elapsed_time_str,
                "eta":             p.eta_str,
            },
            "concurrency": con,
            "papers":       progress_tracker.get_paper_status_list(),
            "activity_log": progress_tracker.get_activity_log(),
        }


# 鈹€鈹€ App & middleware 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

workflow_manager = WorkflowManager()

app = FastAPI(
    title="Cogito Agent System",
    description="Automated Peer Review System with LangGraph",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_build_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


# 鈹€鈹€ Request models 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

class StartWorkflowRequest(BaseModel):
    date_str: Optional[str] = None
    input_mode: str = "auto"
    refresh_inputs: bool = False


# 鈹€鈹€ Routes 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

@app.get("/")
async def root():
    """Serve the dashboard HTML."""
    return FileResponse(str(_TEMPLATES / "index.html"))


# 鈹€鈹€ Workflow control 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

@app.post("/api/workflow/start")
async def start_workflow(request: StartWorkflowRequest):
    date_str = request.date_str or get_date_string()
    input_service = InputService()
    if not input_service.has_available_inputs(
        date_str,
        input_mode=request.input_mode,
        refresh_inputs=request.refresh_inputs,
    ):
        raise HTTPException(
            status_code=400,
            detail="No manuscripts found in the selected inputs or existing batch",
        )
    return await workflow_manager.start_workflow(
        date_str,
        input_mode=request.input_mode,
        refresh_inputs=request.refresh_inputs,
    )


@app.get("/api/workflow/status")
async def get_status():
    return workflow_manager.get_status()


@app.post("/api/workflow/stop")
async def stop_workflow():
    if not workflow_manager.is_running:
        raise HTTPException(status_code=400, detail="No workflow currently running")
    workflow_manager.stop_workflow()
    return {"status": "stopped"}


# 鈹€鈹€ SSE stream 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

@app.get("/api/events")
async def event_stream(request: Request):
    """
    Server-Sent Events endpoint.
    Each client gets its own asyncio.Queue (fan-out pattern).
    Sends a status snapshot every second; explicit lifecycle events are
    pushed immediately when they occur.
    """
    q = workflow_manager.subscribe()

    async def generator():
        try:
            # 鈹€鈹€ Initial snapshot 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€
            status = workflow_manager.get_status()
            yield f"data: {json.dumps({'type': 'status', 'data': status})}\n\n"

            while True:
                if await request.is_disconnected():
                    break
                try:
                    # Wait up to 1 second for an explicit event
                    event = await asyncio.wait_for(q.get(), timeout=1.0)
                    yield f"data: {json.dumps(event)}\n\n"

                    # After each explicit event, also send a fresh status snapshot
                    status = workflow_manager.get_status()
                    yield f"data: {json.dumps({'type': 'status', 'data': status})}\n\n"

                except asyncio.TimeoutError:
                    # 1-second tick: send periodic status update
                    status = workflow_manager.get_status()
                    yield f"data: {json.dumps({'type': 'status', 'data': status})}\n\n"

                except asyncio.CancelledError:
                    break

        except (asyncio.CancelledError, GeneratorExit):
            pass
        finally:
            workflow_manager.unsubscribe(q)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection":    "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# 鈹€鈹€ Manuscripts 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

@app.get("/api/manuscripts")
async def list_manuscripts(input_mode: str = Query("auto")):
    preview = InputService().preview_sources(input_mode)
    return preview


# 鈹€鈹€ Configuration 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

@app.get("/api/config")
async def get_config():
    """Return the current runtime configuration (safe subset)."""
    model_map = {
        "openrouter": config.openrouter_model,
        "dashscope":  config.dashscope_model,
        "deepseek":   config.deepseek_model,
    }
    return {
        "ai_provider":              config.ai_provider,
        "model":                    model_map.get(config.ai_provider, "unknown"),
        "max_concurrent_downloads": config.max_concurrent_downloads,
        "max_concurrent_ocr":       config.max_concurrent_ocr,
        "max_concurrent_llm":       config.max_concurrent_llm,
        "ocr_timeout":              config.ocr_timeout,
        "max_retries":              config.max_retries,
        "headless":                 config.headless,
    }


# 鈹€鈹€ Output files 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

@app.get("/api/output")
async def get_output():
    """Return info about output files for the most recent (or current) run."""
    date_str = workflow_manager.date_str
    if not date_str:
        return {"date_str": None, "files": [], "pdf_count": 0, "png_count": 0}

    date_dir = Path(date_str)
    if not date_dir.exists():
        return {"date_str": date_str, "files": [], "pdf_count": 0, "png_count": 0}

    files = []
    for name, ftype in [(f"{date_str}.docx", "docx"), ("manuscripts.json", "json")]:
        p = date_dir / name
        if p.exists():
            files.append({
                "name":       p.name,
                "type":       ftype,
                "size_bytes": p.stat().st_size,
            })

    pdf_count = len(list(date_dir.glob("*.pdf")))
    png_count = len(list(date_dir.glob("*.png")))

    return {
        "date_str":  date_str,
        "files":     files,
        "pdf_count": pdf_count,
        "png_count": png_count,
    }


# 鈹€鈹€ Health 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

@app.get("/api/health")
async def health_check():
    return {
        "status":    "healthy",
        "version":   "2.0.0",
        "timestamp": datetime.now().isoformat(),
    }

