"""
Input collection service for URL and local PDF manuscripts.
"""

import os
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from core.config import config
from core.state import InputMode, ManuscriptSource, PaperRecord
from core.utils import (
    calculate_md5,
    empty_manuscripts_data,
    ensure_dir,
    load_manuscripts_json,
    next_paper_id,
    normalize_manuscripts_data,
    read_manuscripts_txt,
    save_manuscripts_json,
)


class InputService:
    """Collect inputs and merge them into the date batch directory."""

    def resolve_manuscripts_dir(self) -> Optional[Path]:
        """Resolve the manuscripts directory from CWD or its parent."""
        candidates = [
            Path(config.manuscripts_dir),
            Path("..") / config.manuscripts_dir,
        ]
        existing = [path for path in candidates if path.exists() and path.is_dir()]
        if not existing:
            return None

        for path in existing:
            if any(item.is_file() and item.suffix.lower() == ".pdf" for item in path.iterdir()):
                return path
        return existing[0]

    def list_local_pdfs(self) -> List[Path]:
        """List local PDF inputs in the resolved manuscripts directory."""
        base_dir = self.resolve_manuscripts_dir()
        if not base_dir:
            return []
        return sorted(
            [item for item in base_dir.iterdir() if item.is_file() and item.suffix.lower() == ".pdf"],
            key=lambda path: path.name.lower(),
        )

    def _normalize_url(self, url: str) -> str:
        return url.strip()

    def collect_sources(self, input_mode: InputMode = "auto") -> List[ManuscriptSource]:
        """Collect source-aware inputs according to the requested mode."""
        local_pdfs = self.list_local_pdfs()
        urls = [self._normalize_url(url) for url in read_manuscripts_txt()]

        use_locals = bool(local_pdfs)
        if input_mode == "txt":
            use_locals = False
        elif input_mode == "folder":
            urls = []
            use_locals = True
        elif input_mode == "mixed":
            use_locals = True
        elif input_mode == "auto" and use_locals:
            urls = []

        sources: List[ManuscriptSource] = []
        seen_urls = set()
        seen_md5 = set()

        for url in urls:
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            sources.append(
                {
                    "source_type": "url",
                    "source": url,
                    "display_name": url,
                    "filename": "",
                }
            )

        if use_locals:
            for pdf_path in local_pdfs:
                md5 = calculate_md5(pdf_path)
                if md5 in seen_md5:
                    continue
                seen_md5.add(md5)
                sources.append(
                    {
                        "source_type": "local_file",
                        "source": str(pdf_path.resolve()),
                        "display_name": pdf_path.name,
                        "filename": pdf_path.name,
                        "md5": md5,
                        "file_size": pdf_path.stat().st_size,
                    }
                )

        return sources

    def has_available_inputs(
        self,
        date_str: str,
        input_mode: InputMode = "auto",
        refresh_inputs: bool = False,
    ) -> bool:
        """Return whether the run can start from batch state or fresh inputs."""
        existing = load_manuscripts_json(date_str)
        if existing.get("papers") and not refresh_inputs:
            return True
        return bool(self.collect_sources(input_mode))

    def preview_sources(self, input_mode: InputMode = "auto") -> Dict[str, object]:
        """Preview currently discoverable inputs without mutating the batch."""
        sources = self.collect_sources(input_mode)
        return {
            "input_mode": input_mode,
            "papers": sources,
            "count": len(sources),
            "source_counts": {
                "url": sum(1 for item in sources if item["source_type"] == "url"),
                "local_file": sum(1 for item in sources if item["source_type"] == "local_file"),
            },
            "manuscripts": [item["display_name"] for item in sources],
        }

    def _build_local_filename(self, original_name: str, md5: str, date_dir: Path) -> str:
        candidate = original_name
        target = date_dir / candidate
        if not target.exists():
            return candidate
        if calculate_md5(target) == md5:
            return candidate

        stem = Path(original_name).stem
        suffix = Path(original_name).suffix
        candidate = f"{stem}_{md5[:8]}{suffix}"
        target = date_dir / candidate
        if not target.exists():
            return candidate

        index = 2
        while True:
            candidate = f"{stem}_{md5[:8]}_{index}{suffix}"
            target = date_dir / candidate
            if not target.exists():
                return candidate
            if calculate_md5(target) == md5:
                return candidate
            index += 1

    def _existing_url_sources(self, papers: List[PaperRecord]) -> set:
        return {
            paper.get("source", "").strip()
            for paper in papers
            if paper.get("source_type") == "url"
        }

    def _existing_local_md5(self, papers: List[PaperRecord]) -> set:
        return {
            paper.get("md5")
            for paper in papers
            if paper.get("source_type") == "local_file" and paper.get("md5")
        }

    def prepare_batch(
        self,
        date_str: str,
        input_mode: InputMode = "auto",
        refresh_inputs: bool = False,
    ) -> Dict[str, object]:
        """
        Prepare the batch state for this run.

        If a v2 manuscripts.json already exists and refresh_inputs is false,
        the existing batch is reused and new inputs are incrementally merged.
        """
        ensure_dir(date_str)
        existing = load_manuscripts_json(date_str)
        papers: List[PaperRecord] = list(existing.get("papers", []))

        # When refresh_inputs is True, start with empty papers list
        if refresh_inputs:
            papers = []

        # Always collect sources and merge incrementally
        sources = self.collect_sources(input_mode)
        if not sources and not papers:
            return empty_manuscripts_data()

        date_dir = Path(date_str)
        seen_urls = self._existing_url_sources(papers)
        seen_md5 = self._existing_local_md5(papers)

        for source in sources:
            source_type = source["source_type"]
            if source_type == "url":
                url = source["source"]
                if url in seen_urls:
                    continue
                papers.append(
                    {
                        "id": next_paper_id(papers),
                        "source_type": "url",
                        "source": url,
                        "url": url,
                        "display_name": source["display_name"],
                        "status": "pending",
                        "error_log": [],
                    }
                )
                seen_urls.add(url)
                continue

            md5 = source["md5"]
            if md5 in seen_md5:
                continue

            source_path = Path(source["source"])
            filename = self._build_local_filename(source_path.name, md5, date_dir)
            dest_path = date_dir / filename
            if not dest_path.exists():
                shutil.copy2(source_path, dest_path)

            papers.append(
                {
                    "id": next_paper_id(papers),
                    "source_type": "local_file",
                    "source": str(source_path.resolve()),
                    "display_name": source["display_name"],
                    "filename": filename,
                    "file_path": str(dest_path),
                    "md5": md5,
                    "file_size": source.get("file_size", dest_path.stat().st_size),
                    "status": "pending",
                    "error_log": [],
                }
            )
            seen_md5.add(md5)

        batch = normalize_manuscripts_data(
            {"schema_version": 2, "papers": papers},
            date_str,
        )
        save_manuscripts_json(batch, date_str)
        return batch
