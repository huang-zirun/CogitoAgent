"""
功能5：将结果格式化插入到docx文件
"""
import os
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from PIL import Image
import config
import utils
from module_logger import get_workflow_logger

# A4页面可用宽度（英寸）：A4宽度8.27英寸 - 左右边距各1英寸 = 6.27英寸
# 留一点余量设为6.2英寸
A4_CONTENT_WIDTH_INCHES = 6.2


def add_hyperlink(paragraph, text, url):
    """
    在段落中添加超链接
    
    Args:
        paragraph: docx段落对象
        text: 显示的文本
        url: 链接地址
    
    Returns:
        hyperlink元素
    """
    # 获取document.xml.rels的关系部分
    part = paragraph.part
    r_id = part.relate_to(url, 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink', is_external=True)
    
    # 创建超链接元素
    hyperlink = OxmlElement('w:hyperlink')
    hyperlink.set(qn('r:id'), r_id)
    
    # 创建run元素
    new_run = OxmlElement('w:r')
    
    # 设置run属性（字体样式）
    rPr = OxmlElement('w:rPr')
    
    # 设置字体
    rFonts = OxmlElement('w:rFonts')
    rFonts.set(qn('w:ascii'), 'Times New Roman')
    rFonts.set(qn('w:hAnsi'), 'Times New Roman')
    rFonts.set(qn('w:eastAsia'), '宋体')
    rPr.append(rFonts)
    
    # 设置字体大小（12磅 = 24半磅）
    sz = OxmlElement('w:sz')
    sz.set(qn('w:val'), '24')
    rPr.append(sz)
    szCs = OxmlElement('w:szCs')
    szCs.set(qn('w:val'), '24')
    rPr.append(szCs)
    
    # 设置蓝色
    color = OxmlElement('w:color')
    color.set(qn('w:val'), '0000FF')
    rPr.append(color)
    
    # 设置下划线
    u = OxmlElement('w:u')
    u.set(qn('w:val'), 'single')
    rPr.append(u)
    
    new_run.append(rPr)
    
    # 添加文本
    text_elem = OxmlElement('w:t')
    text_elem.text = text
    new_run.append(text_elem)
    
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)
    
    return hyperlink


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
    
    # 获取工作流日志
    workflow_logger = get_workflow_logger(date_str)
    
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
    
    # 链接编号计数器
    link_index = 1
    paper_count = 0
    
    items_list = list(files_info.items())
    for index, (link, info) in enumerate(items_list):
        # 1. 原始审稿链接（靠左，带编号，设置为超链接）
        p1 = doc.add_paragraph()
        p1.alignment = WD_ALIGN_PARAGRAPH.LEFT
        # 添加带编号的超链接，如 "1.https://..."
        hyperlink_text = f"{link_index}.{link}"
        add_hyperlink(p1, hyperlink_text, link)
        link_index += 1
        paper_count += 1
        
        # 2. 文档名：文件名.pdf（靠左）
        if "filename" in info:
            p2 = doc.add_paragraph()
            p2.alignment = WD_ALIGN_PARAGRAPH.LEFT
            run2 = p2.add_run(f"文档名：{info['filename']}")
            set_font_style(run2, is_chinese=True)
        
        # 3. 插入PNG图片（靠左，自适应A4页面宽度）
        if "png_filename" in info:
            png_path = os.path.join(date_str, info['png_filename'])
            if os.path.exists(png_path):
                p3 = doc.add_paragraph()
                p3.alignment = WD_ALIGN_PARAGRAPH.LEFT
                
                # 获取图片原始尺寸，计算适应页面宽度的缩放
                try:
                    with Image.open(png_path) as img:
                        img_width, img_height = img.size
                        # 计算图片原始宽度（英寸），假设图片DPI为96
                        dpi = img.info.get('dpi', (96, 96))[0]
                        original_width_inches = img_width / dpi
                        
                        # 如果图片宽度超过A4可用宽度，按比例缩放
                        if original_width_inches > A4_CONTENT_WIDTH_INCHES:
                            target_width = Inches(A4_CONTENT_WIDTH_INCHES)
                        else:
                            # 图片较小时，也拉伸到页面宽度以保持一致性
                            target_width = Inches(A4_CONTENT_WIDTH_INCHES)
                        
                        run3 = p3.add_run()
                        run3.add_picture(png_path, width=target_width)
                except Exception as e:
                    print(f"处理图片 {png_path} 时出错: {e}")
                    # 出错时使用默认宽度
                    run3 = p3.add_run()
                    run3.add_picture(png_path, width=Inches(A4_CONTENT_WIDTH_INCHES))
            else:
                # 如果图片不存在，显示文件名
                p3 = doc.add_paragraph()
                p3.alignment = WD_ALIGN_PARAGRAPH.LEFT
                run3 = p3.add_run(info['png_filename'])
                set_font_style(run3, is_chinese=False)
        
        # 4. 审稿意见内容（靠左）
        if "review" in info:
            
            review_text = info['review']
            # 按段落分割
            paragraphs = review_text.split('\n')
            for para_text in paragraphs:
                if para_text.strip():
                    p4 = doc.add_paragraph()
                    p4.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    # 添加文本，设置混合字体（中文宋体，西文新罗马）
                    run5 = p4.add_run(para_text)
                    # 设置字体：中文字体为宋体，西文字体为新罗马
                    run5.font.size = Pt(12)
                    run5.font.name = "Times New Roman"
                    run5._element.rPr.rFonts.set(qn('w:ascii'), 'Times New Roman')
                    run5._element.rPr.rFonts.set(qn('w:hAnsi'), 'Times New Roman')
                    run5._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        
    
        # 添加分页符（如果不是最后一个文件）
        if index < len(items_list) - 1:
            doc.add_page_break()
    
    # 设置段落格式：单倍行距，段前段后均为0
    for paragraph in doc.paragraphs:
        paragraph_format = paragraph.paragraph_format
        paragraph_format.line_spacing = 1.0  # 单倍行距
        paragraph_format.space_before = Pt(0)
        paragraph_format.space_after = Pt(0)
    
    # 保存文件
    doc.save(docx_path)
    print(f"已保存到：{docx_path}")
    
    # 记录日志
    workflow_logger.log_docx_export(f"{date_str}.docx", success=True, paper_count=paper_count)
    workflow_logger.log_workflow_end()


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 2:
        date_str = sys.argv[1]
        add_content_to_docx(date_str)
