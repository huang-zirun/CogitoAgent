"""
Export Service for generating Word documents with reviews.
"""

import os
from typing import Any, Dict, Optional, Tuple

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from PIL import Image

A4_CONTENT_WIDTH_INCHES = 6.2
FILENAME_LABEL = "\u6587\u6863\u540d\uff1a"


class ExportService:
    """Service for generating Word documents with manuscript reviews."""

    def add_hyperlink(self, paragraph, text: str, url: str):
        """Add hyperlink to paragraph."""
        part = paragraph.part
        r_id = part.relate_to(
            url,
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
            is_external=True,
        )

        hyperlink = OxmlElement("w:hyperlink")
        hyperlink.set(qn("r:id"), r_id)

        new_run = OxmlElement("w:r")
        r_pr = OxmlElement("w:rPr")

        r_fonts = OxmlElement("w:rFonts")
        r_fonts.set(qn("w:ascii"), "Times New Roman")
        r_fonts.set(qn("w:hAnsi"), "Times New Roman")
        r_fonts.set(qn("w:eastAsia"), "\u5b8b\u4f53")
        r_pr.append(r_fonts)

        size = OxmlElement("w:sz")
        size.set(qn("w:val"), "24")
        r_pr.append(size)
        size_cs = OxmlElement("w:szCs")
        size_cs.set(qn("w:val"), "24")
        r_pr.append(size_cs)

        color = OxmlElement("w:color")
        color.set(qn("w:val"), "0000FF")
        r_pr.append(color)

        underline = OxmlElement("w:u")
        underline.set(qn("w:val"), "single")
        r_pr.append(underline)

        new_run.append(r_pr)

        text_elem = OxmlElement("w:t")
        text_elem.text = text
        new_run.append(text_elem)

        hyperlink.append(new_run)
        paragraph._p.append(hyperlink)
        return hyperlink

    def set_paragraph_format(
        self,
        paragraph,
        font_name: str = "Times New Roman",
        font_size: int = 12,
        line_spacing: float = 1.0,
    ):
        """Set paragraph formatting."""
        run = paragraph.runs[0] if paragraph.runs else paragraph.add_run()
        run.font.name = font_name
        run.font.size = Pt(font_size)
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "\u5b8b\u4f53")

        paragraph.paragraph_format.line_spacing = line_spacing
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT

    def _set_paragraph_layout(self, paragraph):
        """Apply shared paragraph spacing and alignment."""
        paragraph.paragraph_format.line_spacing = 1.0
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT

    def _add_filename_paragraph(self, doc: Document, filename: str):
        paragraph = doc.add_paragraph(f"{FILENAME_LABEL}{filename}")
        self.set_paragraph_format(paragraph)

    def _resolve_primary_heading(
        self,
        index: int,
        paper: Dict[str, Any],
    ) -> Tuple[str, Optional[str]]:
        """Build the numbered heading for a paper entry."""
        source_type = paper.get("source_type", "url")
        filename = (
            paper.get("filename")
            or paper.get("display_name")
            or "unknown.pdf"
        )

        if source_type == "url":
            source = (
                paper.get("source")
                or paper.get("url")
                or paper.get("display_name")
                or filename
            )
            return f"{index}. {source}", source

        return f"{index}. 文档名：{filename}", None

    def _add_primary_heading(
        self,
        doc: Document,
        index: int,
        paper: Dict[str, Any],
    ):
        """Render the numbered entry heading for any source type."""
        heading_text, hyperlink_url = self._resolve_primary_heading(index, paper)
        paragraph = doc.add_paragraph()

        if hyperlink_url:
            self.add_hyperlink(paragraph, heading_text, hyperlink_url)
            self._set_paragraph_layout(paragraph)
            return

        paragraph.add_run(heading_text)
        self.set_paragraph_format(paragraph)

    def _add_source_metadata(self, doc: Document, paper: Dict[str, Any]):
        """Render source-specific secondary metadata lines."""
        if paper.get("source_type", "url") != "url":
            return

        filename = paper.get("filename")
        if filename:
            self._add_filename_paragraph(doc, filename)

    def _add_image(self, doc: Document, date_dir: str, png_filename: str):
        png_path = os.path.join(date_dir, png_filename)
        if not os.path.exists(png_path):
            return

        with Image.open(png_path) as img:
            orig_width, orig_height = img.size
            aspect_ratio = orig_height / orig_width if orig_width else 1.0
            new_width = A4_CONTENT_WIDTH_INCHES
            new_height = new_width * aspect_ratio

        paragraph = doc.add_paragraph()
        run = paragraph.add_run()
        run.add_picture(
            png_path,
            width=Inches(new_width),
            height=Inches(new_height),
        )
        self._set_paragraph_layout(paragraph)

    def _add_review(self, doc: Document, review: str):
        lines = [line for line in review.splitlines() if line.strip()]
        if not lines:
            lines = ["No review available."]
        for line in lines:
            paragraph = doc.add_paragraph(line)
            self.set_paragraph_format(paragraph)

    def add_paper_to_document(
        self,
        doc: Document,
        index: int,
        paper: Dict[str, Any],
        date_dir: str,
        add_page_break: bool = True,
    ):
        """Add a single paper's review to the document."""
        self._add_primary_heading(doc, index, paper)
        self._add_source_metadata(doc, paper)

        png_filename = paper.get("png_filename")
        if png_filename:
            self._add_image(doc, date_dir, png_filename)

        self._add_review(doc, paper.get("review", ""))

        if add_page_break:
            doc.add_page_break()

    def generate_docx(
        self,
        date_str: str,
        manuscripts_data: Dict[str, Any],
        output_path: str = None,
    ) -> str:
        """
        Generate Word document with all reviews.
        """
        date_dir = date_str
        if output_path is None:
            output_path = os.path.join(date_dir, f"{date_str}.docx")

        papers = manuscripts_data.get("papers", [])
        doc = Document()

        for index, paper in enumerate(papers, start=1):
            self.add_paper_to_document(
                doc,
                index,
                paper,
                date_dir,
                add_page_break=index < len(papers),
            )

        doc.save(output_path)
        return output_path
