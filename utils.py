"""
Utility functions for the agent system.

This module owns the persisted batch state contract.  Runtime inputs may come
from URLs or local PDFs, but processing resumes from manuscripts.json.
"""

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, MutableMapping, Union

from core.config import config
from core.state import PaperRecord, PaperState, PaperStages, StageStatus
from filelock import FileLock


SCHEMA_VERSION = 3
STAGE_ORDER = ("acquire", "convert", "ocr", "review")


def get_date_string() -> str:
    """Get current date string in YYMMDD format."""
    return datetime.now().strftime(config.date_format)


def read_manuscripts_txt(file_path: str = None) -> List[str]:
    """
    Read manuscript URLs from text file.

    Resolution order when no explicit path is given:
      1. Current working directory  (canonical root location)
      2. Parent directory           (legacy compatibility fallback)
    """
    if file_path is None:
        cwd_path = config.manuscripts_txt
        parent_path = os.path.join("..", config.manuscripts_txt)

        if os.path.exists(cwd_path):
            file_path = cwd_path
        elif os.path.exists(parent_path):
            file_path = parent_path
            print(
                f"[Utils] manuscripts.txt not found in CWD, using: {os.path.abspath(parent_path)}"
            )
        else:
            return []
    elif not os.path.exists(file_path):
        return []

    with open(file_path, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def ensure_dir(dir_path: Union[str, Path]):
    """Ensure directory exists."""
    Path(dir_path).mkdir(parents=True, exist_ok=True)


def calculate_md5(file_path: Union[str, Path]) -> str:
    """Calculate MD5 for a file."""
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()


def empty_manuscripts_data() -> Dict[str, Any]:
    """Return a fresh v2 manuscripts.json payload."""
    return {"schema_version": SCHEMA_VERSION, "papers": []}


def empty_paper_stages() -> PaperStages:
    """Return a fresh pending stage map."""
    return {
        "acquire": "pending",
        "convert": "pending",
        "ocr": "pending",
        "review": "pending",
    }


def derive_paper_status(stages: PaperStages) -> str:
    """Derive the coarse paper status from canonical stage state."""
    values = list(stages.values())
    if any(value == "failed" for value in values):
        return "failed"
    if stages["review"] == "completed":
        return "completed"
    if any(value == "running" for value in values):
        return "in_progress"
    if any(value in {"completed", "skipped"} for value in values):
        return "in_progress"
    return "pending"


def infer_paper_stages(paper: Dict[str, Any]) -> PaperStages:
    """Infer canonical stage state from legacy persisted fields."""
    raw = paper.get("stages") or {}
    stages = empty_paper_stages()

    for stage in STAGE_ORDER:
        value = raw.get(stage)
        if value in {"pending", "running", "completed", "failed", "skipped"}:
            stages[stage] = value

    has_file = bool(
        paper.get("file_path")
        or paper.get("filename")
        or paper.get("md5")
        or paper.get("file_size")
        or paper.get("source_type") == "local_file"
    )
    has_image = bool(paper.get("image_path") or paper.get("png_filename"))
    has_ocr = bool(paper.get("ocr_content"))
    has_review = bool(paper.get("review") or paper.get("review_content"))

    if stages["acquire"] == "pending" and (has_file or has_image or has_ocr or has_review):
        stages["acquire"] = "completed"
    if stages["convert"] == "pending":
        if has_image:
            stages["convert"] = "completed"
        elif has_ocr or has_review:
            stages["convert"] = "skipped"
    if stages["ocr"] == "pending":
        if has_ocr:
            stages["ocr"] = "completed"
        elif has_review:
            stages["ocr"] = "skipped"
    if stages["review"] == "pending" and has_review:
        stages["review"] = "completed"

    if paper.get("status") == "failed":
        if stages["review"] in {"pending", "running"} and stages["ocr"] in {"completed", "skipped"}:
            stages["review"] = "failed"
        elif stages["ocr"] in {"pending", "running"} and stages["convert"] in {"completed", "skipped"}:
            stages["ocr"] = "failed"
        elif stages["convert"] in {"pending", "running"} and stages["acquire"] == "completed":
            stages["convert"] = "failed"
        elif stages["acquire"] in {"pending", "running"}:
            stages["acquire"] = "failed"

    return stages


def _set_if_present(target: MutableMapping[str, Any], key: str, value: Any) -> None:
    if value is not None:
        target[key] = value


def _paper_id(index: int) -> str:
    return f"paper_{index:03d}"


def next_paper_id(papers: Iterable[PaperRecord]) -> str:
    """Return the next stable paper_NNN id for a paper list."""
    max_seen = 0
    for paper in papers:
        match = re.match(r"^paper_(\d+)$", str(paper.get("id", "")))
        if match:
            max_seen = max(max_seen, int(match.group(1)))
    return _paper_id(max_seen + 1)


def _normalize_paper_record(
    paper: Dict[str, Any],
    index: int,
    date_str: str = None,
) -> PaperRecord:
    source_type = paper.get("source_type") or ("url" if paper.get("url") else "local_file")
    source = paper.get("source") or paper.get("url") or paper.get("file_path") or ""
    url = paper.get("url") or (source if source_type == "url" else "")
    filename = paper.get("filename")
    file_path = paper.get("file_path")

    if not file_path and filename and date_str:
        file_path = os.path.join(date_str, filename)

    image_path = paper.get("image_path")
    png_filename = paper.get("png_filename")
    if not image_path and png_filename and date_str:
        image_path = os.path.join(date_str, png_filename)
    if not png_filename and image_path:
        png_filename = os.path.basename(image_path)

    display_name = (
        paper.get("display_name")
        or (source if source_type == "url" else filename)
        or os.path.basename(source)
        or _paper_id(index)
    )
    stages = infer_paper_stages(paper)

    normalized: PaperRecord = {
        "id": paper.get("id") or _paper_id(index),
        "source_type": source_type,
        "source": source,
        "display_name": display_name,
        "stages": stages,
        "status": derive_paper_status(stages),
        "error_log": list(paper.get("error_log", [])),
    }
    if source_type == "url":
        normalized["url"] = url or source

    _set_if_present(normalized, "filename", filename)
    _set_if_present(normalized, "file_path", file_path)
    _set_if_present(normalized, "md5", paper.get("md5") or paper.get("file_md5"))
    _set_if_present(normalized, "file_size", paper.get("file_size"))
    _set_if_present(normalized, "png_filename", png_filename)
    _set_if_present(normalized, "image_path", image_path)
    _set_if_present(normalized, "ocr_content", paper.get("ocr_content"))
    _set_if_present(normalized, "review", paper.get("review") or paper.get("review_content"))
    _set_if_present(normalized, "retry_count", paper.get("retry_count"))
    _set_if_present(normalized, "ocr_pages", paper.get("ocr_pages"))
    _set_if_present(normalized, "ocr_duration", paper.get("ocr_duration"))
    _set_if_present(normalized, "llm_tokens", paper.get("llm_tokens"))
    _set_if_present(normalized, "llm_model", paper.get("llm_model"))
    return normalized


def _status_from_v1_info(info: Dict[str, Any]) -> str:
    if info.get("status"):
        return info["status"]
    if info.get("review"):
        return "completed"
    if info.get("png_filename"):
        return "converted"
    if info.get("filename"):
        return "downloaded"
    return "pending"


def normalize_manuscripts_data(data: Dict[str, Any], date_str: str = None) -> Dict[str, Any]:
    """Normalize v1 or partial v2 manuscripts data to the v2 shape."""
    if not data:
        return empty_manuscripts_data()

    if "papers" in data:
        papers = [
            _normalize_paper_record(paper, index, date_str)
            for index, paper in enumerate(data.get("papers", []), start=1)
        ]
        return {"schema_version": SCHEMA_VERSION, "papers": papers}

    papers: List[PaperRecord] = []
    files_info = data.get("files", {})
    links = list(data.get("links", []))

    for index, link in enumerate(links, start=1):
        info = files_info.get(link, {})
        paper: Dict[str, Any] = {
            "id": _paper_id(index),
            "source_type": "url",
            "source": link,
            "url": link,
            "display_name": link,
            "status": _status_from_v1_info(info),
            "error_log": info.get("error_log", []),
        }
        for old_key, new_key in (
            ("filename", "filename"),
            ("md5", "md5"),
            ("png_filename", "png_filename"),
            ("review", "review"),
        ):
            if old_key in info:
                paper[new_key] = info[old_key]
        papers.append(_normalize_paper_record(paper, index, date_str))

    return {"schema_version": SCHEMA_VERSION, "papers": papers}


def load_manuscripts_json(date_str: str) -> Dict[str, Any]:
    """Load and normalize manuscripts.json from the date directory."""
    json_path = os.path.join(date_str, config.manuscripts_json)

    if not os.path.exists(json_path):
        return empty_manuscripts_data()

    with open(json_path, "r", encoding="utf-8") as f:
        return normalize_manuscripts_data(json.load(f), date_str)


def save_manuscripts_json(data: Dict[str, Any], date_str: str):
    """Save normalized manuscripts.json to date directory (thread-safe)."""
    json_path = os.path.join(date_str, config.manuscripts_json)
    lock_path = json_path + ".lock"

    Path(date_str).mkdir(parents=True, exist_ok=True)
    normalized = normalize_manuscripts_data(data, date_str)

    with FileLock(lock_path, timeout=10):
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(normalized, f, ensure_ascii=False, indent=2)


def update_manuscripts_json(
    date_str: str,
    updater: Callable[[Dict[str, Any]], Dict[str, Any]],
) -> Dict[str, Any]:
    """Load, update, normalize, and save manuscripts.json under one lock."""
    json_path = os.path.join(date_str, config.manuscripts_json)
    lock_path = json_path + ".lock"
    Path(date_str).mkdir(parents=True, exist_ok=True)

    with FileLock(lock_path, timeout=10):
        if os.path.exists(json_path):
            with open(json_path, "r", encoding="utf-8") as f:
                data = normalize_manuscripts_data(json.load(f), date_str)
        else:
            data = empty_manuscripts_data()

        updated = normalize_manuscripts_data(updater(data), date_str)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(updated, f, ensure_ascii=False, indent=2)
        return updated


def initialize_project(date_str: str, papers: List[Union[PaperRecord, str]]) -> Dict[str, Any]:
    """
    Initialize project structure for a batch.

    Accepts canonical PaperRecord values.  A list of strings is still accepted
    as URL inputs for compatibility with older unit tests and scripts.
    """
    date_dir = Path(date_str)
    date_dir.mkdir(parents=True, exist_ok=True)

    records: List[PaperRecord] = []
    for item in papers:
        if isinstance(item, str):
            records.append(
                {
                    "id": "",
                    "source_type": "url",
                    "source": item,
                    "url": item,
                    "display_name": item,
                    "status": "pending",
                    "error_log": [],
                }
            )
        else:
            records.append(item)

    def _merge(data: Dict[str, Any]) -> Dict[str, Any]:
        existing = data.get("papers", [])
        url_keys = {
            p.get("source", "").strip()
            for p in existing
            if p.get("source_type") == "url"
        }
        md5_keys = {
            p.get("md5")
            for p in existing
            if p.get("source_type") == "local_file" and p.get("md5")
        }
        for record in records:
            source_type = record.get("source_type", "url")
            if source_type == "url":
                source = record.get("source") or record.get("url", "")
                if source in url_keys:
                    continue
                record["id"] = record.get("id") or next_paper_id(existing)
                existing.append(record)
                url_keys.add(source)
            else:
                md5 = record.get("md5")
                if md5 and md5 in md5_keys:
                    continue
                record["id"] = record.get("id") or next_paper_id(existing)
                existing.append(record)
                if md5:
                    md5_keys.add(md5)
        data["papers"] = existing
        return data

    return update_manuscripts_json(date_str, _merge)


def paper_record_to_state(paper: PaperRecord, paper_id: int, date_str: str) -> PaperState:
    """Convert a persisted paper record into the runtime PaperState."""
    source_type = paper.get("source_type", "url")
    source = paper.get("source") or paper.get("url", "")
    filename = paper.get("filename")
    file_path = paper.get("file_path")
    if not file_path and filename:
        file_path = os.path.join(date_str, filename)

    image_path = paper.get("image_path")
    png_filename = paper.get("png_filename")
    if not image_path and png_filename:
        image_path = os.path.join(date_str, png_filename)
    stages = infer_paper_stages(paper)

    state: PaperState = {
        "id": paper.get("id") or _paper_id(paper_id),
        "source_type": source_type,
        "source": source,
        "display_name": paper.get("display_name") or source or filename or _paper_id(paper_id),
        "url": paper.get("url") or (source if source_type == "url" else ""),
        "filename": filename,
        "paper_id": paper_id,
        "date_str": date_str,
        "stages": stages,
        "status": paper.get("status") or derive_paper_status(stages),
        "file_path": file_path,
        "file_md5": paper.get("md5"),
        "file_size": paper.get("file_size"),
        "image_path": image_path,
        "ocr_content": paper.get("ocr_content"),
        "review_content": paper.get("review"),
        "retry_count": paper.get("retry_count", 0),
        "error_log": list(paper.get("error_log", [])),
        "duration": None,
        "ocr_pages": paper.get("ocr_pages"),
        "ocr_duration": paper.get("ocr_duration"),
        "llm_tokens": paper.get("llm_tokens"),
        "llm_model": paper.get("llm_model"),
    }
    return state


def upsert_paper_from_state(data: Dict[str, Any], state: PaperState) -> Dict[str, Any]:
    """Merge a runtime PaperState back into canonical manuscripts data."""
    data = normalize_manuscripts_data(data, state.get("date_str"))
    papers: List[PaperRecord] = data.setdefault("papers", [])
    paper_id = state.get("id")

    target = None
    if paper_id:
        target = next((paper for paper in papers if paper.get("id") == paper_id), None)

    if target is None:
        source = state.get("source") or state.get("url", "")
        source_type = state.get("source_type", "url")
        target = next(
            (
                paper
                for paper in papers
                if paper.get("source_type") == source_type and paper.get("source") == source
            ),
            None,
        )

    if target is None:
        target = {
            "id": paper_id or next_paper_id(papers),
            "source_type": state.get("source_type", "url"),
            "source": state.get("source") or state.get("url", ""),
            "display_name": state.get("display_name") or state.get("source") or "",
            "stages": empty_paper_stages(),
            "status": "pending",
            "error_log": [],
        }
        papers.append(target)

    source_type = state.get("source_type", target.get("source_type", "url"))
    source = state.get("source") or state.get("url") or target.get("source", "")
    target["source_type"] = source_type
    target["source"] = source
    target["display_name"] = state.get("display_name") or target.get("display_name") or source
    if source_type == "url":
        target["url"] = state.get("url") or source
    else:
        target.pop("url", None)

    file_path = state.get("file_path")
    if file_path:
        target["file_path"] = file_path
        target["filename"] = os.path.basename(file_path)
    elif state.get("filename"):
        target["filename"] = state["filename"]

    image_path = state.get("image_path")
    if image_path:
        target["image_path"] = image_path
        target["png_filename"] = os.path.basename(image_path)

    mappings = (
        ("file_md5", "md5"),
        ("file_size", "file_size"),
        ("ocr_content", "ocr_content"),
        ("review_content", "review"),
        ("retry_count", "retry_count"),
        ("ocr_pages", "ocr_pages"),
        ("ocr_duration", "ocr_duration"),
        ("llm_tokens", "llm_tokens"),
        ("llm_model", "llm_model"),
    )
    for state_key, record_key in mappings:
        if state.get(state_key) is not None:
            target[record_key] = state[state_key]

    stages = state.get("stages") or infer_paper_stages(target)
    target["stages"] = stages
    target["status"] = derive_paper_status(stages)
    if state.get("error_log"):
        target["error_log"] = list(state["error_log"])

    data["papers"] = papers
    return data
