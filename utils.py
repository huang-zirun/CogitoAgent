"""
工具函数
"""
import json
import os
import hashlib
from datetime import datetime
from pathlib import Path
import config


def get_date_string():
    """获取当前日期字符串（yymmdd格式）"""
    return datetime.now().strftime(config.DATE_FORMAT)


def read_manuscripts_txt(file_path=config.MANUSCRIPTS_TXT):
    """读取manuscripts.txt文件，返回链接列表"""
    if not os.path.exists(file_path):
        return []
    
    with open(file_path, 'r', encoding='utf-8') as f:
        links = [line.strip() for line in f if line.strip()]
    return links


def load_manuscripts_json(date_str=None, file_path=None):
    """加载manuscripts.json文件
    如果提供了date_str，则从对应的日期文件夹中加载
    如果提供了file_path，则使用指定的路径
    否则使用默认路径（根目录，用于向后兼容）
    """
    if file_path is None:
        if date_str:
            # 从日期文件夹中加载
            file_path = os.path.join(date_str, config.MANUSCRIPTS_JSON)
        else:
            # 默认路径（根目录，用于向后兼容）
            file_path = config.MANUSCRIPTS_JSON
    
    if not os.path.exists(file_path):
        return {}
    
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_manuscripts_json(data, date_str=None, file_path=None):
    """保存manuscripts.json文件
    如果提供了date_str，则保存到对应的日期文件夹中
    如果提供了file_path，则使用指定的路径
    否则使用默认路径（根目录，用于向后兼容）
    """
    if file_path is None:
        if date_str:
            # 保存到日期文件夹中
            date_dir = date_str
            ensure_dir(date_dir)
            file_path = os.path.join(date_dir, config.MANUSCRIPTS_JSON)
        else:
            # 默认路径（根目录，用于向后兼容）
            file_path = config.MANUSCRIPTS_JSON
    
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def calculate_md5(file_path):
    """计算文件的MD5值"""
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()


def ensure_dir(dir_path):
    """确保目录存在"""
    Path(dir_path).mkdir(parents=True, exist_ok=True)


def get_pdf_filename_from_url(url):
    """从URL中提取文件名，如果没有则使用默认名称"""
    # 尝试从URL中提取文件名
    if '/' in url:
        filename = url.split('/')[-1]
        if filename and '.' in filename:
            return filename
    # 如果没有找到，使用URL的hash作为文件名
    return hashlib.md5(url.encode()).hexdigest() + ".pdf"
