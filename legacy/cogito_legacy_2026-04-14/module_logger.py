"""
工作流日志监控模块
记录每篇论文从下载、处理、OCR到审稿的完整生命周期
日志仅写入文件，不在终端打印
"""
import os
import json
import logging
from datetime import datetime
from pathlib import Path
import config


class WorkflowLogger:
    """工作流日志管理器 - 记录整体工作流程"""
    
    _instance = None
    _initialized = False
    
    def __new__(cls, date_str=None):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, date_str=None):
        if WorkflowLogger._initialized and date_str is None:
            return
        
        if date_str:
            self.date_str = date_str
            self._setup_logger()
            WorkflowLogger._initialized = True
    
    def _setup_logger(self):
        """设置日志记录器"""
        # 创建日志目录
        log_dir = os.path.join(self.date_str, config.LOG_DIR_NAME)
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        
        # 日志文件路径
        log_file = os.path.join(log_dir, f"workflow_{self.date_str}.log")
        
        # 创建logger
        self.logger = logging.getLogger(f"workflow_{self.date_str}")
        self.logger.setLevel(getattr(logging, config.LOG_LEVEL))
        
        # 清除已有的handlers（避免重复添加）
        self.logger.handlers.clear()
        
        # 创建FileHandler（仅写文件，不输出终端）
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(getattr(logging, config.LOG_LEVEL))
        
        # 设置格式
        formatter = logging.Formatter(config.LOG_FORMAT, datefmt=config.LOG_DATE_FORMAT)
        file_handler.setFormatter(formatter)
        
        # 添加handler
        self.logger.addHandler(file_handler)
        
        # 禁止向上层logger传播（避免终端输出）
        self.logger.propagate = False
    
    def info(self, message):
        """记录INFO级别日志"""
        if hasattr(self, 'logger'):
            self.logger.info(message)
    
    def warning(self, message):
        """记录WARNING级别日志"""
        if hasattr(self, 'logger'):
            self.logger.warning(message)
    
    def error(self, message):
        """记录ERROR级别日志"""
        if hasattr(self, 'logger'):
            self.logger.error(message)
    
    def log_workflow_start(self):
        """记录工作流开始"""
        self.info("=" * 60)
        self.info("=== 工作流开始 ===")
        self.info(f"日期: {self.date_str}")
        self.info("=" * 60)
    
    def log_workflow_end(self):
        """记录工作流结束"""
        self.info("=" * 60)
        self.info("=== 工作流完成 ===")
        self.info("=" * 60)
    
    def log_init(self, link_count):
        """记录初始化信息"""
        self.info(f"[初始化] 读取到 {link_count} 个审稿链接")
    
    def log_download(self, filename, success, size_mb=None, duration_s=None, retries=0, md5=None):
        """记录下载信息"""
        if success:
            msg = f"[下载] {filename}: 成功"
            if size_mb:
                msg += f" ({size_mb:.2f}MB"
            if duration_s:
                msg += f", {duration_s:.1f}s"
            if size_mb or duration_s:
                msg += ")"
            if retries > 0:
                msg += f" [重试{retries}次]"
            if md5:
                msg += f" [MD5: {md5[:8]}...]"
            self.info(msg)
        else:
            self.error(f"[下载] {filename}: 失败 [重试{retries}次]")
    
    def log_png_extract(self, filename, success):
        """记录PNG提取信息"""
        if success:
            self.info(f"[PNG提取] {filename}: 成功")
        else:
            self.error(f"[PNG提取] {filename}: 失败")
    
    def log_ocr(self, filename, success, pages=None, duration_s=None):
        """记录OCR信息"""
        if success:
            msg = f"[OCR] {filename}: 成功"
            if pages:
                msg += f" ({pages}页"
            if duration_s:
                msg += f", {duration_s:.1f}s"
            if pages or duration_s:
                msg += ")"
            self.info(msg)
        else:
            self.error(f"[OCR] {filename}: 失败")
    
    def log_review(self, filename, success, model=None, usage=None):
        """记录审稿信息"""
        if success:
            msg = f"[审稿] {filename}: {model}"
            if usage:
                msg += f" | prompt_tokens={usage.get('prompt_tokens', 'N/A')}"
                msg += f" | completion_tokens={usage.get('completion_tokens', 'N/A')}"
                msg += f" | total_tokens={usage.get('total_tokens', 'N/A')}"
            self.info(msg)
        else:
            self.error(f"[审稿] {filename}: 失败")
    
    def log_docx_export(self, filename, success, paper_count=None):
        """记录docx导出信息"""
        if success:
            msg = f"[导出] {filename}: 成功"
            if paper_count:
                msg += f" (共{paper_count}篇论文)"
            self.info(msg)
        else:
            self.error(f"[导出] {filename}: 失败")


class PaperLogger:
    """论文详细日志记录器 - 记录每篇论文的完整处理流程（含完整API响应）"""
    
    def __init__(self, date_str, paper_index, filename):
        self.date_str = date_str
        self.paper_index = paper_index
        self.filename = filename
        self.log_data = {
            "timestamp_start": datetime.now().isoformat(),
            "paper_index": paper_index,
            "filename": filename,
            "stages": {}
        }
        
        # 日志目录
        self.log_dir = os.path.join(date_str, config.LOG_DIR_NAME)
        Path(self.log_dir).mkdir(parents=True, exist_ok=True)
        
        # 尝试查找已存在的日志文件（匹配 paper_{index:03d}_*.json）
        existing_file = self._find_existing_log()
        
        if existing_file:
            self.log_file = existing_file
            self._load_existing_log()
            # 如果提供了具体文件名且与当前文件名不同，则重命名
            self._update_filename_if_needed(filename)
        else:
            # 创建新日志
            self.log_data = {
                "timestamp_start": datetime.now().isoformat(),
                "paper_index": paper_index,
                "filename": filename,
                "stages": {}
            }
            self.log_file = self._get_log_filepath(filename)
            self._save()

    def _find_existing_log(self):
        """查找当前索引的已有日志文件"""
        if not os.path.exists(self.log_dir):
            return None
            
        prefix = f"paper_{self.paper_index:03d}_"
        for f in os.listdir(self.log_dir):
            if f.startswith(prefix) and f.endswith(".json"):
                return os.path.join(self.log_dir, f)
        return None

    def _load_existing_log(self):
        """加载已有日志内容"""
        try:
            with open(self.log_file, 'r', encoding='utf-8') as f:
                self.log_data = json.load(f)
        except Exception as e:
            # 如果加载失败，回退到新建
            self.log_data = {
                "timestamp_start": datetime.now().isoformat(),
                "paper_index": self.paper_index,
                "filename": self.filename,
                "stages": {}
            }

    def _get_log_filepath(self, filename):
        """生成日志文件路径"""
        safe_filename = os.path.splitext(filename)[0] if filename else "unknown"
        # 清理文件名中的非法字符
        safe_filename = "".join(c for c in safe_filename if c.isalnum() or c in ('_', '-'))[:50]
        return os.path.join(self.log_dir, f"paper_{self.paper_index:03d}_{safe_filename}.json")

    def _update_filename_if_needed(self, new_filename):
        """如果提供了更具体的文件名（非paper_X），则更新日志和文件名"""
        if not new_filename or new_filename == f"paper_{self.paper_index}":
            return

        current_filename = self.log_data.get("filename")
        
        # 如果当前是占位符文件名，或者是paper_X格式，则更新
        is_placeholder = not current_filename or current_filename == f"paper_{self.paper_index}"
        
        if is_placeholder and new_filename != current_filename:
            # 更新内部数据
            self.filename = new_filename
            self.log_data["filename"] = new_filename
            
            # 准备重命名文件
            new_filepath = self._get_log_filepath(new_filename)
            if new_filepath != self.log_file:
                try:
                    os.rename(self.log_file, new_filepath)
                    self.log_file = new_filepath
                except Exception as e:
                    print(f"重命名日志文件失败: {e}")
            
            self._save()
    
    def log_download(self, link, success, filename=None, size_bytes=None, duration_s=None, 
                     retries=0, md5=None, error=None):
        """记录下载阶段"""
        self.log_data["stages"]["download"] = {
            "timestamp": datetime.now().isoformat(),
            "link": link,
            "success": success,
            "filename": filename,
            "size_bytes": size_bytes,
            "size_mb": round(size_bytes / (1024 * 1024), 2) if size_bytes else None,
            "duration_seconds": round(duration_s, 2) if duration_s else None,
            "retries": retries,
            "md5": md5,
            "error": str(error) if error else None
        }
        self._save()
    
    def log_png_extract(self, success, png_filename=None, error=None):
        """记录PNG提取阶段"""
        self.log_data["stages"]["png_extract"] = {
            "timestamp": datetime.now().isoformat(),
            "success": success,
            "png_filename": png_filename,
            "error": str(error) if error else None
        }
        self._save()
    
    def log_ocr(self, success, pages=None, duration_s=None, final_content=None, error=None):
        """记录OCR阶段（将完整文本保存到单独文件,JSON中只保留预览和统计信息）"""
        content_preview = None
        content_length = None
        content_file = None
        
        # 如果有final_content,保存到单独的txt文件
        if final_content:
            content_length = len(final_content)
            # content_preview = final_content[:200]  # 不再记录预览内容
            
            # 生成txt文件路径
            log_dir = os.path.dirname(self.log_file)
            base_name = os.path.splitext(os.path.basename(self.log_file))[0]
            txt_filename = f"{base_name}_ocr_content.txt"
            txt_filepath = os.path.join(log_dir, txt_filename)
            
            # 保存完整内容到txt文件
            try:
                with open(txt_filepath, 'w', encoding='utf-8') as f:
                    f.write(final_content)
                content_file = txt_filename  # 只保存文件名,不保存完整路径
            except Exception as e:
                # 如果保存失败,记录错误但不影响主流程
                pass
        
        self.log_data["stages"]["ocr"] = {
            "timestamp": datetime.now().isoformat(),
            "success": success,
            "pages": pages,
            "duration_seconds": round(duration_s, 2) if duration_s else None,
            "duration_seconds": round(duration_s, 2) if duration_s else None,
            # "content_preview": content_preview,  # 不再记录预览内容
            "content_length": content_length,    # 内容总长度
            "content_file": content_file,        # OCR完整内容的txt文件名
            "error": str(error) if error else None
        }
        self._save()
    
    def log_review(self, success, model=None, usage=None, raw_response=None, error=None):
        """记录审稿阶段（含完整API响应）"""
        self.log_data["stages"]["review"] = {
            "timestamp": datetime.now().isoformat(),
            "success": success,
            "model": model,
            "usage": usage,
            "raw_response": raw_response,  # 完整API响应
            "error": str(error) if error else None
        }
        self._save()
    
    def finalize(self):
        """完成日志记录"""
        self.log_data["timestamp_end"] = datetime.now().isoformat()
        self._save()
    
    def _save(self):
        """保存日志到文件"""
        try:
            with open(self.log_file, 'w', encoding='utf-8') as f:
                json.dump(self.log_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            # 静默处理保存错误，避免影响主流程
            pass


# 便捷函数
def get_workflow_logger(date_str=None):
    """获取工作流日志实例"""
    return WorkflowLogger(date_str)


def create_paper_logger(date_str, paper_index, filename):
    """创建论文详细日志实例"""
    return PaperLogger(date_str, paper_index, filename)
