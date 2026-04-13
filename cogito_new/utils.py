"""
Utility functions for the agent system
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from core.config import config
from filelock import FileLock


def get_date_string() -> str:
    """Get current date string in YYMMDD format"""
    return datetime.now().strftime(config.date_format)


def read_manuscripts_txt(file_path: str = None) -> List[str]:
    """
    Read manuscript URLs from text file.

    Resolution order when no explicit path is given:
      1. Current working directory  (e.g. cogito_new/manuscripts.txt)
      2. Parent directory           (e.g. Cogito/manuscripts.txt)
    This lets users run `python server.py` or `python main.py` from inside
    cogito_new/ while keeping manuscripts.txt in the parent Cogito/ folder.

    Args:
        file_path: Explicit path to manuscripts.txt; if omitted the two-step
                   search above is used.

    Returns:
        List of non-empty URLs, one per line.
    """
    if file_path is None:
        cwd_path = config.manuscripts_txt  # "manuscripts.txt"
        parent_path = os.path.join("..", config.manuscripts_txt)  # "../manuscripts.txt"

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
        links = [line.strip() for line in f if line.strip()]

    return links


def load_manuscripts_json(date_str: str) -> Dict[str, Any]:
    """
    Load manuscripts.json from date directory

    Args:
        date_str: Date string (YYMMDD)

    Returns:
        Dictionary with 'links' and 'files' keys
    """
    json_path = os.path.join(date_str, config.manuscripts_json)

    if not os.path.exists(json_path):
        return {"links": [], "files": {}}

    with open(json_path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_manuscripts_json(data: Dict[str, Any], date_str: str):
    """
    Save manuscripts.json to date directory (thread-safe)

    Args:
        data: Dictionary to save
        date_str: Date string (YYMMDD)
    """
    json_path = os.path.join(date_str, config.manuscripts_json)
    lock_path = json_path + ".lock"

    # Ensure directory exists
    Path(date_str).mkdir(parents=True, exist_ok=True)

    with FileLock(lock_path, timeout=10):
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)


def initialize_project(date_str: str, links: List[str]) -> Dict[str, Any]:
    """
    Initialize project structure for a new batch

    Creates:
    - Date directory
    - manuscripts.json
    - Empty .docx file

    Args:
        date_str: Date string (YYMMDD)
        links: List of manuscript URLs

    Returns:
        Initialized manuscripts data
    """
    # Create date directory
    date_dir = Path(date_str)
    date_dir.mkdir(parents=True, exist_ok=True)

    # Initialize or load manuscripts.json
    manuscripts_data = load_manuscripts_json(date_str)

    # Add new links (avoid duplicates)
    existing_links = manuscripts_data.get("links", [])
    for link in links:
        if link not in existing_links:
            existing_links.append(link)

    manuscripts_data["links"] = existing_links

    if "files" not in manuscripts_data:
        manuscripts_data["files"] = {}

    # Save to disk
    save_manuscripts_json(manuscripts_data, date_str)

    # Create empty docx if doesn't exist
    from docx import Document

    docx_path = date_dir / f"{date_str}.docx"
    if not docx_path.exists():
        doc = Document()
        doc.save(str(docx_path))

    return manuscripts_data


def ensure_dir(dir_path: str):
    """Ensure directory exists"""
    Path(dir_path).mkdir(parents=True, exist_ok=True)
