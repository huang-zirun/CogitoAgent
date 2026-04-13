"""
Export Service for generating Word documents with reviews
Refactored from module5_docx_export.py
"""
import os
from pathlib import Path
from typing import List, Dict, Any
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from PIL import Image

# A4 content width: 8.27" - 2" margins = 6.27", leave margin -> 6.2"
A4_CONTENT_WIDTH_INCHES = 6.2


class ExportService:
    """Service for generating Word documents with manuscript reviews"""

    def add_hyperlink(self, paragraph, text: str, url: str):
        """Add hyperlink to paragraph"""
        part = paragraph.part
        r_id = part.relate_to(
            url,
            'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink',
            is_external=True
        )

        hyperlink = OxmlElement('w:hyperlink')
        hyperlink.set(qn('r:id'), r_id)

        new_run = OxmlElement('w:r')
        rPr = OxmlElement('w:rPr')

        # Font settings
        rFonts = OxmlElement('w:rFonts')
        rFonts.set(qn('w:ascii'), 'Times New Roman')
        rFonts.set(qn('w:hAnsi'), 'Times New Roman')
        rFonts.set(qn('w:eastAsia'), '宋体')
        rPr.append(rFonts)

        # Font size (12pt = 24 half-points)
        sz = OxmlElement('w:sz')
        sz.set(qn('w:val'), '24')
        rPr.append(sz)
        szCs = OxmlElement('w:szCs')
        szCs.set(qn('w:val'), '24')
        rPr.append(szCs)

        # Blue color
        color = OxmlElement('w:color')
        color.set(qn('w:val'), '0000FF')
        rPr.append(color)

        # Underline
        u = OxmlElement('w:u')
        u.set(qn('w:val'), 'single')
        rPr.append(u)

        new_run.append(rPr)

        # Add text
        text_elem = OxmlElement('w:t')
        text_elem.text = text
        new_run.append(text_elem)

        hyperlink.append(new_run)
        paragraph._p.append(hyperlink)

        return hyperlink

    def set_paragraph_format(self, paragraph, font_name: str = 'Times New Roman',
                           font_size: int = 12, line_spacing: float = 1.0):
        """Set paragraph formatting"""
        # Font
        run = paragraph.runs[0] if paragraph.runs else paragraph.add_run()
        run.font.name = font_name
        run.font.size = Pt(font_size)
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

        # Line spacing
        paragraph.paragraph_format.line_spacing = line_spacing
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)

    def add_paper_to_document(self, doc: Document, index: int, url: str,
                             file_info: Dict[str, Any], date_dir: str):
        """Add a single paper's review to the document"""

        # 1. Add hyperlinked title
        p_title = doc.add_paragraph()
        self.add_hyperlink(p_title, f"{index}. ", url)
        p_title.paragraph_format.line_spacing = 1.0
        p_title.paragraph_format.space_before = Pt(0)
        p_title.paragraph_format.space_after = Pt(0)

        # 2. Add filename
        filename = file_info.get('filename', 'unknown.pdf')
        p_filename = doc.add_paragraph(filename)
        self.set_paragraph_format(p_filename)

        # 3. Add PNG image if exists
        png_filename = file_info.get('png_filename')
        if png_filename:
            png_path = os.path.join(date_dir, png_filename)
            if os.path.exists(png_path):
                # Calculate image dimensions
                with Image.open(png_path) as img:
                    orig_width, orig_height = img.size
                    aspect_ratio = orig_height / orig_width
                    new_width = A4_CONTENT_WIDTH_INCHES
                    new_height = new_width * aspect_ratio

                # Add image
                p_img = doc.add_paragraph()
                run = p_img.add_run()
                run.add_picture(png_path, width=Inches(new_width), height=Inches(new_height))
                p_img.paragraph_format.line_spacing = 1.0
                p_img.paragraph_format.space_before = Pt(0)
                p_img.paragraph_format.space_after = Pt(0)

        # 4. Add review text
        review = file_info.get('review', 'No review available.')
        p_review = doc.add_paragraph(review)
        self.set_paragraph_format(p_review)

        # 5. Add page break
        doc.add_page_break()

    def generate_docx(self, date_str: str, manuscripts_data: Dict[str, Any],
                     output_path: str = None) -> str:
        """
        Generate Word document with all reviews

        Args:
            date_str: Date string (YYMMDD format)
            manuscripts_data: Data from manuscripts.json
            output_path: Optional custom output path

        Returns:
            Path to generated document
        """
        date_dir = date_str

        if output_path is None:
            output_path = os.path.join(date_dir, f"{date_str}.docx")

        # Create or load document
        if os.path.exists(output_path):
            doc = Document(output_path)
        else:
            doc = Document()

        # Get links and files
        links = manuscripts_data.get('links', [])
        files_info = manuscripts_data.get('files', {})

        # Add each paper
        for i, link in enumerate(links, start=1):
            if link in files_info:
                file_info = files_info[link]
                self.add_paper_to_document(doc, i, link, file_info, date_dir)

        # Save document
        doc.save(output_path)
        return output_path
