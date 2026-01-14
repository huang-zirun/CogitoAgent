"""
功能5：将结果格式化插入到docx文件
"""
import os
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
import config
import utils


def set_font_style(run, is_chinese=False):
    """设置字体样式：中文用宋体，西文用新罗马"""
    run.font.size = Pt(12)
    if is_chinese:
        # 中文用宋体
        run.font.name = "宋体"
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        run._element.rPr.rFonts.set(qn('w:ascii'), 'Times New Roman')
        run._element.rPr.rFonts.set(qn('w:hAnsi'), 'Times New Roman')
    else:
        # 西文用新罗马，但也要设置中文字体
        run.font.name = "Times New Roman"
        run._element.rPr.rFonts.set(qn('w:ascii'), 'Times New Roman')
        run._element.rPr.rFonts.set(qn('w:hAnsi'), 'Times New Roman')
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')


def add_content_to_docx(date_str):
    """将审稿内容添加到docx文件"""
    date_dir = date_str
    docx_path = os.path.join(date_dir, f"{date_str}.docx")
    manuscripts_data = utils.load_manuscripts_json(date_str)
    
    if not manuscripts_data:
        print(f"日期 {date_str} 的JSON文件不存在")
        return
    
    files_info = manuscripts_data.get("files", {})
    
    if not files_info:
        print("没有找到文件信息")
        return
    
    # 打开或创建docx文件
    if os.path.exists(docx_path):
        doc = Document(docx_path)
    else:
        doc = Document()
    
    # 如果需要重新生成，可以清空现有内容
    # 这里保留原有内容，追加新内容
    
    print(f"开始生成docx内容...")
    
    for link, info in files_info.items():
        # 1. 原始审稿链接（靠左）
        p1 = doc.add_paragraph()
        p1.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run1 = p1.add_run(link)
        set_font_style(run1, is_chinese=False)
        
        # 2. 文档名：文件名.pdf（靠左）
        if "filename" in info:
            p2 = doc.add_paragraph()
            p2.alignment = WD_ALIGN_PARAGRAPH.LEFT
            run2 = p2.add_run(f"文档名：{info['filename']}")
            set_font_style(run2, is_chinese=True)
        
        # 3. 插入PNG图片（靠左）
        if "png_filename" in info:
            png_path = os.path.join(date_str, info['png_filename'])
            if os.path.exists(png_path):
                p3 = doc.add_paragraph()
                p3.alignment = WD_ALIGN_PARAGRAPH.LEFT
                # 插入图片，设置宽度为5英寸（可根据需要调整）
                run3 = p3.add_run()
                run3.add_picture(png_path, width=Inches(5))
            else:
                # 如果图片不存在，显示文件名
                p3 = doc.add_paragraph()
                p3.alignment = WD_ALIGN_PARAGRAPH.LEFT
                run3 = p3.add_run(info['png_filename'])
                set_font_style(run3, is_chinese=False)
        
        # 4. 审稿意见（居中）
        if "review" in info:
            p4 = doc.add_paragraph()
            p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run4 = p4.add_run("审稿意见")
            set_font_style(run4, is_chinese=True)
            
            # 5. 审稿意见内容（靠左）
            review_text = info['review']
            # 按段落分割
            paragraphs = review_text.split('\n')
            for para_text in paragraphs:
                if para_text.strip():
                    p5 = doc.add_paragraph()
                    p5.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    # 添加文本，设置混合字体（中文宋体，西文新罗马）
                    run5 = p5.add_run(para_text)
                    # 设置字体：中文字体为宋体，西文字体为新罗马
                    run5.font.size = Pt(12)
                    run5.font.name = "Times New Roman"
                    run5._element.rPr.rFonts.set(qn('w:ascii'), 'Times New Roman')
                    run5._element.rPr.rFonts.set(qn('w:hAnsi'), 'Times New Roman')
                    run5._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        
        # 添加分隔线
        doc.add_paragraph("─" * 50)
    
    # 设置段落格式：单倍行距，段前段后均为0
    for paragraph in doc.paragraphs:
        paragraph_format = paragraph.paragraph_format
        paragraph_format.line_spacing = 1.0  # 单倍行距
        paragraph_format.space_before = Pt(0)
        paragraph_format.space_after = Pt(0)
    
    # 保存文件
    doc.save(docx_path)
    print(f"已保存到：{docx_path}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 2:
        date_str = sys.argv[1]
        add_content_to_docx(date_str)
