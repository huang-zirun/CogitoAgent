"""
OCR service for extracting text from PDFs using PaddleOCR VL API.
"""

import base64
import os
import re
import time
from pathlib import Path
from typing import Dict, List

import requests

from core.concurrency import ocr_retry_strategy
from core.config import config
from core.state import OCRResult
from services.http_client import request as outbound_request, resolve_outbound_route


class OCRService:
    """Service for extracting text from PDFs using PaddleOCR VL API."""

    def __init__(self):
        self.api_url = config.ocr_api_url
        self.api_token = config.ocr_api_token
        self.timeout = config.ocr_timeout
        self.save_images = config.ocr_save_images

    def truncate_after_references(self, text: str) -> str:
        """Truncate text after a References-style section header."""
        pattern = r"(?im)^#{0,6}\s*(references|bibliography|reference)\s*$"
        match = re.search(pattern, text)
        if match:
            matched_text = match.group().strip()
            print(f"Detected reference marker: '{matched_text}', truncating...")
            return text[:match.start()]
        return text

    def _save_ocr_images(self, layout_results: List[Dict], output_dir: str) -> int:
        """Save extracted OCR images when enabled."""
        if not self.save_images:
            return 0

        Path(output_dir).mkdir(parents=True, exist_ok=True)
        images_saved = 0

        for page_idx, res in enumerate(layout_results):
            markdown_data = res.get("markdown", {})
            images = markdown_data.get("images", {})

            for img_path, img_url in images.items():
                try:
                    full_img_path = os.path.join(output_dir, img_path)
                    os.makedirs(os.path.dirname(full_img_path), exist_ok=True)

                    img_response = outbound_request("GET", img_url, timeout=30)
                    if img_response.status_code == 200:
                        with open(full_img_path, "wb") as img_file:
                            img_file.write(img_response.content)
                        images_saved += 1
                        print(f"  [OCR] Saved image: {img_path}")
                except Exception as exc:
                    print(f"  [OCR] Failed to save image {img_path}: {exc}")

            output_images = res.get("outputImages", {})
            for img_name, img_url in output_images.items():
                try:
                    img_response = outbound_request("GET", img_url, timeout=30)
                    if img_response.status_code == 200:
                        filename = os.path.join(output_dir, f"{img_name}_page{page_idx}.jpg")
                        with open(filename, "wb") as file_handle:
                            file_handle.write(img_response.content)
                        images_saved += 1
                        print(f"  [OCR] Saved output image: {filename}")
                except Exception as exc:
                    print(f"  [OCR] Failed to save output image {img_name}: {exc}")

        return images_saved

    async def extract_text_async(self, pdf_path: str, truncate_refs: bool = True) -> OCRResult:
        """Async version with retry logic."""
        return await ocr_retry_strategy.execute(self._extract_text_impl, pdf_path, truncate_refs)

    def _extract_text_impl(self, pdf_path: str, truncate_refs: bool = True) -> OCRResult:
        """Internal implementation for the retry wrapper."""
        return self.extract_text(pdf_path, truncate_refs)

    def extract_text(self, pdf_path: str, truncate_refs: bool = True) -> OCRResult:
        """Extract text from a PDF using PaddleOCR VL API."""
        if not self.api_token:
            return OCRResult(
                success=False,
                content=None,
                pages=None,
                duration=0.0,
                error="OCR_API_TOKEN not configured",
            )

        start_time = time.time()

        try:
            with open(pdf_path, "rb") as file_handle:
                file_data = base64.b64encode(file_handle.read()).decode("ascii")

            headers = {
                "Authorization": f"token {self.api_token}",
                "Content-Type": "application/json",
            }
            payload = {
                "file": file_data,
                "fileType": 0,
                "useDocOrientationClassify": False,
                "useDocUnwarping": False,
                "useChartRecognition": False,
            }

            print(f"  [OCR] Calling PaddleOCR VL API for: {os.path.basename(pdf_path)}")
            response = outbound_request(
                "POST",
                self.api_url,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            duration = time.time() - start_time

            if response.status_code != 200:
                return OCRResult(
                    success=False,
                    content=None,
                    pages=None,
                    duration=duration,
                    error=f"API returned {response.status_code}: {response.text[:200]}",
                )

            result = response.json()
            if "result" not in result:
                return OCRResult(
                    success=False,
                    content=None,
                    pages=None,
                    duration=duration,
                    error=f"Invalid API response format: {result}",
                )

            layout_results = result["result"].get("layoutParsingResults", [])
            if not layout_results:
                return OCRResult(
                    success=False,
                    content=None,
                    pages=0,
                    duration=duration,
                    error="No layout parsing results from API",
                )

            all_markdown = []
            for index, res in enumerate(layout_results):
                page_text = res.get("markdown", {}).get("text", "")
                if page_text:
                    all_markdown.append(f"## Page {index + 1}\n\n{page_text}")

            if not all_markdown:
                return OCRResult(
                    success=False,
                    content=None,
                    pages=len(layout_results),
                    duration=duration,
                    error="No text extracted from PDF",
                )

            markdown_content = "\n\n---\n\n".join(all_markdown)
            if truncate_refs:
                markdown_content = self.truncate_after_references(markdown_content)

            images_saved = 0
            if self.save_images:
                output_dir = os.path.join(
                    os.path.dirname(pdf_path),
                    "ocr_images",
                    os.path.splitext(os.path.basename(pdf_path))[0],
                )
                images_saved = self._save_ocr_images(layout_results, output_dir)

            print(f"  [OCR] Extracted {len(layout_results)} pages, {images_saved} images saved")
            return OCRResult(
                success=True,
                content=markdown_content,
                pages=len(layout_results),
                duration=duration,
                error=None,
            )

        except requests.Timeout:
            duration = time.time() - start_time
            return OCRResult(
                success=False,
                content=None,
                pages=None,
                duration=duration,
                error=f"OCR API timeout after {self.timeout}s",
            )
        except Exception as exc:
            duration = time.time() - start_time
            route = resolve_outbound_route(self.api_url)
            return OCRResult(
                success=False,
                content=None,
                pages=None,
                duration=duration,
                error=f"OCR extraction failed ({route.describe()}): {exc}",
            )
