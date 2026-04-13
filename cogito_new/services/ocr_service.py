"""
OCR Service for extracting text from PDFs using PaddleOCR VL API
Updated to use new API format with image extraction support
Includes retry logic with exponential backoff
"""
import base64
import time
import re
import os
from typing import Optional, Dict, List
import requests
import asyncio
from pathlib import Path

from core.config import config
from core.state import OCRResult
from core.concurrency import ocr_retry_strategy


class OCRService:
    """Service for extracting text from PDFs using PaddleOCR VL API"""

    def __init__(self):
        self.api_url = config.ocr_api_url
        self.api_token = config.ocr_api_token
        self.timeout = config.ocr_timeout
        self.save_images = config.ocr_save_images

    def truncate_after_references(self, text: str) -> str:
        """
        Truncate text after References section

        Detects common reference section headers (References, Bibliography, etc.)
        and returns content before that marker.
        """
        # Regex pattern to match reference section headers at line start
        # (?im) - i: case insensitive, m: multiline mode
        pattern = r'(?im)^#{0,6}\s*(references|bibliography|参考文献|reference)\s*$'

        match = re.search(pattern, text)
        if match:
            matched_text = match.group().strip()
            print(f"Detected reference marker: '{matched_text}', truncating...")
            return text[:match.start()]

        return text

    def _save_ocr_images(self, layout_results: List[Dict], output_dir: str) -> int:
        """
        Save extracted images from OCR results

        Args:
            layout_results: List of layout parsing results from API
            output_dir: Directory to save images

        Returns:
            Number of images saved
        """
        if not self.save_images:
            return 0

        # Create output directory
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        images_saved = 0

        for page_idx, res in enumerate(layout_results):
            # Save markdown embedded images
            markdown_data = res.get("markdown", {})
            images = markdown_data.get("images", {})

            for img_path, img_url in images.items():
                try:
                    full_img_path = os.path.join(output_dir, img_path)
                    os.makedirs(os.path.dirname(full_img_path), exist_ok=True)

                    img_response = requests.get(img_url, timeout=30)
                    if img_response.status_code == 200:
                        with open(full_img_path, "wb") as img_file:
                            img_file.write(img_response.content)
                        images_saved += 1
                        print(f"  [OCR] Saved image: {img_path}")
                except Exception as e:
                    print(f"  [OCR] Failed to save image {img_path}: {e}")

            # Save output images (layout analysis results)
            output_images = res.get("outputImages", {})
            for img_name, img_url in output_images.items():
                try:
                    img_response = requests.get(img_url, timeout=30)
                    if img_response.status_code == 200:
                        filename = os.path.join(output_dir, f"{img_name}_page{page_idx}.jpg")
                        with open(filename, "wb") as f:
                            f.write(img_response.content)
                        images_saved += 1
                        print(f"  [OCR] Saved output image: {filename}")
                except Exception as e:
                    print(f"  [OCR] Failed to save output image {img_name}: {e}")

        return images_saved

    async def extract_text_async(self, pdf_path: str, truncate_refs: bool = True) -> OCRResult:
        """
        Async version with retry logic
        """
        return await ocr_retry_strategy.execute(
            self._extract_text_impl,
            pdf_path,
            truncate_refs
        )

    def _extract_text_impl(self, pdf_path: str, truncate_refs: bool = True) -> OCRResult:
        """Internal implementation (for retry wrapper)"""
        return self.extract_text(pdf_path, truncate_refs)

    def extract_text(self, pdf_path: str, truncate_refs: bool = True) -> OCRResult:
        """
        Extract text from PDF using PaddleOCR VL API

        Args:
            pdf_path: Path to PDF file
            truncate_refs: Whether to truncate content after References section

        Returns:
            OCRResult with extracted content and metadata
        """
        if not self.api_token:
            return OCRResult(
                success=False,
                content=None,
                pages=None,
                duration=0.0,
                error="OCR_API_TOKEN not configured"
            )

        start_time = time.time()

        try:
            # Read file and encode to base64
            with open(pdf_path, "rb") as f:
                file_bytes = f.read()
                file_data = base64.b64encode(file_bytes).decode("ascii")

            # Set request headers
            headers = {
                "Authorization": f"token {self.api_token}",
                "Content-Type": "application/json"
            }

            # Build payload (new API format)
            required_payload = {
                "file": file_data,
                "fileType": 0,  # 0 for PDF, 1 for images
            }

            optional_payload = {
                "useDocOrientationClassify": False,
                "useDocUnwarping": False,
                "useChartRecognition": False,
            }

            payload = {**required_payload, **optional_payload}

            print(f"  [OCR] Calling PaddleOCR VL API for: {os.path.basename(pdf_path)}")

            # Make API call
            response = requests.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=self.timeout
            )

            duration = time.time() - start_time

            if response.status_code != 200:
                return OCRResult(
                    success=False,
                    content=None,
                    pages=None,
                    duration=duration,
                    error=f"API returned {response.status_code}: {response.text}"
                )

            result = response.json()

            if "result" not in result:
                return OCRResult(
                    success=False,
                    content=None,
                    pages=None,
                    duration=duration,
                    error=f"Invalid API response format: {result}"
                )

            # Extract layout parsing results (new format)
            layout_results = result["result"].get("layoutParsingResults", [])

            if not layout_results:
                return OCRResult(
                    success=False,
                    content=None,
                    pages=0,
                    duration=duration,
                    error="No layout parsing results from API"
                )

            # Extract markdown text from all pages
            all_markdown = []
            for i, res in enumerate(layout_results):
                markdown_data = res.get("markdown", {})
                page_text = markdown_data.get("text", "")
                if page_text:
                    all_markdown.append(f"## Page {i+1}\n\n{page_text}")

            if not all_markdown:
                return OCRResult(
                    success=False,
                    content=None,
                    pages=len(layout_results),
                    duration=duration,
                    error="No text extracted from PDF"
                )

            # Combine all pages
            markdown_content = "\n\n---\n\n".join(all_markdown)

            # Optionally truncate after references
            if truncate_refs:
                markdown_content = self.truncate_after_references(markdown_content)

            # Save extracted images if enabled
            images_saved = 0
            if self.save_images:
                # Create output directory next to PDF
                output_dir = os.path.join(
                    os.path.dirname(pdf_path),
                    "ocr_images",
                    os.path.splitext(os.path.basename(pdf_path))[0]
                )
                images_saved = self._save_ocr_images(layout_results, output_dir)

            print(f"  [OCR] ✅ Extracted {len(layout_results)} pages, {images_saved} images saved")

            return OCRResult(
                success=True,
                content=markdown_content,
                pages=len(layout_results),
                duration=duration,
                error=None
            )

        except requests.Timeout:
            duration = time.time() - start_time
            return OCRResult(
                success=False,
                content=None,
                pages=None,
                duration=duration,
                error=f"OCR API timeout after {self.timeout}s"
            )

        except Exception as e:
            duration = time.time() - start_time
            return OCRResult(
                success=False,
                content=None,
                pages=None,
                duration=duration,
                error=f"OCR extraction failed: {str(e)}"
            )
