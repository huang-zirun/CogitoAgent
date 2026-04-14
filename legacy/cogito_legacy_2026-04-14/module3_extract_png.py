"""
功能3：提取PDF第一页转为PNG图片
"""
import os
from pdf2image import convert_from_path
from PIL import Image
import config
import utils
from module_logger import get_workflow_logger


def extract_first_page_to_png(pdf_path, output_dir):
    """提取PDF第一页并保存为PNG"""
    try:
        # 转换PDF第一页为图片
        images = convert_from_path(pdf_path, first_page=1, last_page=1, dpi=200)
        
        if not images:
            print(f"无法提取图片：{pdf_path}")
            return None
        
        # 生成输出文件名
        pdf_filename = os.path.basename(pdf_path)
        png_filename = os.path.splitext(pdf_filename)[0] + ".png"
        png_path = os.path.join(output_dir, png_filename)
        
        # 保存图片
        images[0].save(png_path, "PNG")
        print(f"已提取：{pdf_filename} -> {png_filename}")
        
        return png_filename
    except Exception as e:
        print(f"提取图片失败 {pdf_path}：{e}")
        return None


def extract_all_pdfs_to_png(date_str):
    """提取所有PDF的第一页为PNG"""
    date_dir = date_str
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
    
    print(f"开始提取PDF第一页为PNG...")
    
    for link, info in files_info.items():
        if "filename" not in info:
            continue
        
        pdf_filename = info["filename"]
        pdf_path = os.path.join(date_dir, pdf_filename)
        
        if not os.path.exists(pdf_path):
            print(f"PDF文件不存在：{pdf_path}")
            continue
        
        # 检查是否已提取
        if "png_filename" in info:
            print(f"PNG已存在，跳过：{info['png_filename']}")
            continue
        
        # 提取PNG
        png_filename = extract_first_page_to_png(pdf_path, date_dir)
        
        if png_filename:
            info["png_filename"] = png_filename
            # 实时保存到日期文件夹
            utils.save_manuscripts_json(manuscripts_data, date_str)
            print(f"已更新JSON：{link} -> PNG: {png_filename}")
            
            # 记录日志
            workflow_logger.log_png_extract(pdf_filename, success=True)
        else:
            # 记录失败日志
            workflow_logger.log_png_extract(pdf_filename, success=False)
    
    print("\n所有PNG提取完成！")


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 2:
        date_str = sys.argv[1]
        extract_all_pdfs_to_png(date_str)
