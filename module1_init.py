"""
功能1：初始化项目结构
读取manuscripts.txt，创建JSON、文件夹和docx文件
"""
import os
import json
from datetime import datetime
from docx import Document
import config
import utils
from module_logger import get_workflow_logger


def initialize_project():
    """初始化项目结构"""
    # 获取当前日期
    date_str = utils.get_date_string()
    
    # 初始化工作流日志
    workflow_logger = get_workflow_logger(date_str)
    workflow_logger.log_workflow_start()
    
    # 读取manuscripts.txt
    links = utils.read_manuscripts_txt()
    
    if not links:
        print(f"警告：{config.MANUSCRIPTS_TXT} 文件为空或不存在")
        workflow_logger.warning(f"[初始化] {config.MANUSCRIPTS_TXT} 文件为空或不存在")
        return None
    
    print(f"读取到 {len(links)} 个审稿链接")
    workflow_logger.log_init(len(links))
    
    # 创建日期文件夹
    date_dir = date_str
    utils.ensure_dir(date_dir)
    print(f"已创建文件夹：{date_dir}")
    workflow_logger.info(f"[初始化] 已创建文件夹：{date_dir}")
    
    # 加载或创建manuscripts.json（从日期文件夹中）
    manuscripts_data = utils.load_manuscripts_json(date_str)
    
    # 更新JSON数据
    if "links" not in manuscripts_data:
        manuscripts_data["links"] = []
    if "files" not in manuscripts_data:
        manuscripts_data["files"] = {}
    
    # 添加链接（避免重复）
    existing_links = manuscripts_data["links"]
    for link in links:
        if link not in existing_links:
            manuscripts_data["links"].append(link)
    
    # 保存JSON文件到日期文件夹
    utils.save_manuscripts_json(manuscripts_data, date_str)
    json_path = os.path.join(date_dir, config.MANUSCRIPTS_JSON)
    print(f"已更新 {json_path}")
    workflow_logger.info(f"[初始化] 已更新 {json_path}")
    
    # 创建docx文件（在日期文件夹中）
    docx_path = os.path.join(date_dir, f"{date_str}.docx")
    if not os.path.exists(docx_path):
        doc = Document()
        doc.save(docx_path)
        print(f"已创建文件：{docx_path}")
        workflow_logger.info(f"[初始化] 已创建文件：{docx_path}")
    else:
        print(f"文件已存在：{docx_path}")
        workflow_logger.info(f"[初始化] 文件已存在：{docx_path}")
    
    return date_str, links


if __name__ == "__main__":
    initialize_project()
