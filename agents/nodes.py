"""
LangGraph node functions for the paper processing workflow.
"""

import asyncio
import os
from pathlib import Path
from typing import Any, Dict

from core.concurrency import concurrency_manager
from core.progress import progress_tracker
from core.state import PaperState
from services import DownloadService, LLMService, OCRService
from utils import calculate_md5, update_manuscripts_json, upsert_paper_from_state


def _resolved_file_path(state: PaperState) -> str:
    file_path = state.get("file_path")
    if file_path:
        return file_path
    filename = state.get("filename")
    if filename:
        return os.path.join(state["date_str"], filename)
    return ""


def _resolved_image_path(state: PaperState) -> str:
    image_path = state.get("image_path")
    if image_path:
        return image_path
    filename = state.get("filename")
    if filename:
        stem = os.path.splitext(os.path.basename(filename))[0]
        return os.path.join(state["date_str"], f"{stem}.png")
    return ""


async def download_node(state: PaperState) -> Dict[str, Any]:
    """
    Acquire the PDF for a paper.

    URL inputs are downloaded; local inputs reuse the PDF copied into the batch.
    Existing files are treated as already acquired to support retries.
    """
    source_type = state.get("source_type", "url")
    source = state.get("source") or state.get("url", "")
    paper_id = state["paper_id"]

    progress_tracker.update_step(paper_id, "downloading")

    file_path = _resolved_file_path(state)
    if file_path and os.path.exists(file_path):
        return {
            "status": "downloaded",
            "file_path": file_path,
            "filename": os.path.basename(file_path),
            "file_md5": state.get("file_md5") or calculate_md5(file_path),
            "file_size": state.get("file_size") or os.path.getsize(file_path),
        }

    if source_type == "local_file":
        error_msg = "Local PDF is missing from the batch directory"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }

    try:
        async with concurrency_manager.acquire_download():
            service = DownloadService()
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                service.download_with_retry,
                source,
                state["date_str"],
            )

        if result["success"]:
            return {
                "status": "downloaded",
                "file_path": result["file_path"],
                "filename": os.path.basename(result["file_path"]),
                "file_md5": result["md5"],
                "file_size": result["size_bytes"],
            }

        error_msg = f"Download failed: {result['error']}"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }

    except Exception as exc:
        error_msg = f"Download node exception: {exc}"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }


async def convert_node(state: PaperState) -> Dict[str, Any]:
    """
    Convert PDF first page to PNG image.
    """
    from pdf2image import convert_from_path

    paper_id = state["paper_id"]
    progress_tracker.update_step(paper_id, "converting")

    file_path = _resolved_file_path(state)
    if not file_path or not os.path.exists(file_path):
        error_msg = "Cannot convert: PDF file not found"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }

    image_path = _resolved_image_path(state)
    if image_path and os.path.exists(image_path):
        return {
            "status": "converted",
            "image_path": image_path,
        }

    try:
        loop = asyncio.get_running_loop()
        images = await loop.run_in_executor(
            None,
            convert_from_path,
            file_path,
            200,
            None,
            1,
            1,
        )

        if not images:
            error_msg = "No images extracted from PDF"
            return {
                "status": "failed",
                "error_log": state.get("error_log", []) + [error_msg],
            }

        ensure_path = Path(state["date_str"])
        ensure_path.mkdir(parents=True, exist_ok=True)
        image_path = _resolved_image_path(state)
        await loop.run_in_executor(None, images[0].save, image_path, "PNG")
        progress_tracker.update_step(paper_id, "converted")
        return {
            "status": "converted",
            "image_path": image_path,
        }

    except Exception as exc:
        error_msg = f"Conversion failed: {exc}"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }


async def ocr_node(state: PaperState) -> Dict[str, Any]:
    """
    Extract text from PDF using OCR.

    Existing review content means OCR/LLM work has already completed in a
    previous run, so the graph can skip directly to save.
    """
    paper_id = state["paper_id"]
    progress_tracker.update_step(paper_id, "extracting_text")

    if state.get("review_content"):
        progress_tracker.update_step(paper_id, "completed")
        return {"status": "completed"}

    if state.get("ocr_content"):
        progress_tracker.update_step(paper_id, "text_extracted")
        return {
            "status": "text_extracted",
            "ocr_content": state["ocr_content"],
            "ocr_pages": state.get("ocr_pages"),
            "ocr_duration": state.get("ocr_duration"),
        }

    file_path = _resolved_file_path(state)
    if not file_path or not os.path.exists(file_path):
        error_msg = "Cannot extract text: PDF file not found"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }

    try:
        async with concurrency_manager.acquire_ocr():
            service = OCRService()
            result = await service.extract_text_async(file_path, truncate_refs=True)

        if result["success"]:
            progress_tracker.update_step(paper_id, "text_extracted")
            return {
                "status": "text_extracted",
                "ocr_content": result["content"],
                "ocr_pages": result["pages"],
                "ocr_duration": result["duration"],
            }

        error_msg = f"OCR failed: {result['error']}"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }

    except Exception as exc:
        error_msg = f"OCR node exception: {exc}"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }


async def review_node(state: PaperState) -> Dict[str, Any]:
    """
    Generate AI review from OCR content.
    """
    paper_id = state["paper_id"]
    progress_tracker.update_step(paper_id, "reviewing")

    if state.get("review_content"):
        progress_tracker.update_step(paper_id, "completed")
        return {"status": "completed", "review_content": state["review_content"]}

    ocr_content = state.get("ocr_content")
    if not ocr_content:
        error_msg = "Cannot review: No OCR content available"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }

    try:
        async with concurrency_manager.acquire_llm():
            service = LLMService()
            result = await service.generate_review_async(ocr_content)

        if result["success"]:
            progress_tracker.update_step(paper_id, "completed")
            return {
                "status": "completed",
                "review_content": result["review"],
                "llm_tokens": result["tokens"],
                "llm_model": result["model"],
            }

        error_msg = f"Review generation failed: {result['error']}"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }

    except Exception as exc:
        error_msg = f"Review node exception: {exc}"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }


async def save_node(state: PaperState) -> Dict[str, Any]:
    """
    Persist the current PaperState to manuscripts.json.
    """
    date_str = state["date_str"]
    paper_id = state["paper_id"]
    progress_tracker.update_step(paper_id, "saving")

    try:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            update_manuscripts_json,
            date_str,
            lambda data: upsert_paper_from_state(data, state),
        )
        return {"status": state.get("status", "completed")}

    except Exception as exc:
        error_msg = f"Save failed: {exc}"
        return {
            "status": "failed",
            "error_log": state.get("error_log", []) + [error_msg],
        }


def should_retry_download(state: PaperState) -> str:
    """Decide if download should be retried."""
    if state["status"] == "downloaded":
        return "convert"

    retry_count = state.get("retry_count", 0)
    max_retries = 3

    if retry_count < max_retries:
        return "retry_download"
    return "failed"


def route_after_download(state: PaperState) -> str:
    """Route after PDF acquisition completes."""
    if state["status"] == "downloaded":
        return "convert"
    return "save"


def route_after_convert(state: PaperState) -> str:
    """Route after image conversion."""
    if state["status"] == "converted":
        return "ocr"
    return "save"


def route_after_ocr(state: PaperState) -> str:
    """Route after OCR extraction."""
    if state["status"] == "text_extracted":
        return "review"
    return "save"


def route_after_review(state: PaperState) -> str:
    """Route after review generation."""
    return "save"
