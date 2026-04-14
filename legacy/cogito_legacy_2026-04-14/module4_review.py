"""
功能4：使用paddleOCR-VL和OpenRouter API生成审稿意见
"""
import os
import json
import base64
import time
import re
import requests
import config
import utils
from module_logger import get_workflow_logger, create_paper_logger


def truncate_text_after_references(text):
    """在参考文献标记处截断文本
    
    检测常见的参考文献标题（References, Bibliography, 参考文献等），
    并返回该标记之前的所有内容。
    
    参数:
        text: 完整的OCR提取文本
    
    返回值:
        str: 截断后的文本（如果找到参考文献标记），否则返回原文本
    """
    # 正则表达式：匹配行首的参考文献标题
    # (?im) - i: 不区分大小写, m: 多行模式
    # ^ - 行首
    # #* - 可选的markdown标题符号
    # \s* - 可选的空白字符
    # (references|bibliography|参考文献|reference) - 关键词
    # \s* - 可选的空白字符
    # $ - 行尾
    pattern = r'(?im)^#{0,6}\s*(references|bibliography|参考文献|reference)\s*$'
    
    match = re.search(pattern, text)
    if match:
        matched_text = match.group().strip()
        print(f"检测到参考文献标记: '{matched_text}'，正在截断后续内容...")
        return text[:match.start()]
    
    return text


def extract_text_from_pdf_with_ocr(pdf_path):
    """使用PaddleOCR API提取PDF文本
    
    返回值:
        dict: {
            "content": str,          # 提取的markdown内容
            "pages": int,            # 页数
            "duration": float,       # 耗时（秒）
            "raw_response": dict     # 完整API响应
        }
        或 None（失败时）
    """
    if not config.OCR_API_TOKEN:
        print("错误：未设置OCR_API_TOKEN环境变量或配置")
        return None
    
    start_time = time.time()
    
    try:
        # 读取文件并转换为base64
        with open(pdf_path, "rb") as file:
            file_bytes = file.read()
            file_data = base64.b64encode(file_bytes).decode("ascii")
        
        # 设置请求头
        headers = {
            "Authorization": f"token {config.OCR_API_TOKEN}",
            "Content-Type": "application/json"
        }
        
        # 构建请求载荷
        required_payload = {
            "file": file_data,
            "fileType": 0,  # PDF文档设置为0
        }
        
        optional_payload = {
            "useDocOrientationClassify": False,
            "useDocUnwarping": False,
            "useChartRecognition": False,
        }
        
        payload = {**required_payload, **optional_payload}
        
        print(f"正在调用PaddleOCR API处理：{os.path.basename(pdf_path)}")
        response = requests.post(config.OCR_API_URL, json=payload, headers=headers, timeout=300)
        
        duration = time.time() - start_time
        
        if response.status_code != 200:
            print(f"OCR API调用失败：{response.status_code} - {response.text}")
            return None
        
        result = response.json()
        
        if "result" not in result:
            print(f"API返回格式异常：{result}")
            return None
        
        # 提取所有页面的markdown文本
        all_markdown = []
        layout_results = result["result"].get("layoutParsingResults", [])
        
        for i, res in enumerate(layout_results):
            if "markdown" in res and "text" in res["markdown"]:
                page_text = res["markdown"]["text"]
                all_markdown.append(f"## 第 {i+1} 页\n\n{page_text}")
        
        # 合并所有页面的markdown内容
        if all_markdown:
            markdown_content = "\n\n---\n\n".join(all_markdown)
            print(f"OCR提取成功，共 {len(layout_results)} 页")
            return {
                "content": markdown_content,
                "pages": len(layout_results),
                "duration": duration,
                "raw_response": result
            }
        else:
            print("未提取到任何文本内容")
            return None
            
    except Exception as e:
        print(f"OCR提取失败 {pdf_path}：{e}")
        import traceback
        traceback.print_exc()
        return None


def generate_review_with_openrouter(content):
    """使用OpenRouter API生成审稿意见
    
    返回值:
        dict: {
            "review": str,           # 审稿内容
            "usage": dict,           # token使用统计
            "model": str,            # 使用的模型
            "raw_response": dict     # 完整API响应
        }
        或 None（失败时）
    """
    if not config.OPENROUTER_API_KEY:
        print("错误：未设置OPENROUTER_API_KEY环境变量")
        return None
    
    try:
        user_prompt = config.USER_PROMPT_TEMPLATE.format(content=content)
        
        headers = {
            "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
            "Content-Type": "application/json"
        }
        
        data = {
            "model": config.OPENROUTER_MODEL,
            "messages": [
                {"role": "system", "content": config.SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.7,
            "max_tokens": 2000
        }
        
        print("正在调用OpenRouter API生成审稿意见...")
        response = requests.post(config.OPENROUTER_API_URL, headers=headers, json=data, timeout=120)
        
        if response.status_code == 200:
            result = response.json()
            if "choices" in result and len(result["choices"]) > 0:
                review_text = result["choices"][0]["message"]["content"]
                print("审稿意见生成成功")
                return {
                    "review": review_text,
                    "usage": result.get("usage", {}),
                    "model": config.OPENROUTER_MODEL,
                    "raw_response": result
                }
            else:
                print(f"API返回格式异常：{result}")
                return None
        else:
            print(f"API调用失败：{response.status_code} - {response.text}")
            return None
            
    except Exception as e:
        print(f"生成审稿意见时出错：{e}")
        return None


def generate_review_with_dashscope(content):
    """使用阿里百炼（DashScope）API生成审稿意见
    
    返回值:
        dict: {
            "review": str,           # 审稿内容
            "usage": dict,           # token使用统计
            "model": str,            # 使用的模型
            "raw_response": dict     # 完整API响应
        }
        或 None（失败时）
    """
    if not config.DASHSCOPE_API_KEY:
        print("错误：未设置DASHSCOPE_API_KEY环境变量")
        return None
    
    try:
        user_prompt = config.USER_PROMPT_TEMPLATE.format(content=content)
        
        headers = {
            "Authorization": f"Bearer {config.DASHSCOPE_API_KEY}",
            "Content-Type": "application/json"
        }
        
        data = {
            "model": config.DASHSCOPE_MODEL,
            "messages": [
                {"role": "system", "content": config.SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.7,
            "max_tokens": 2000
        }
        
        print(f"正在调用阿里百炼API ({config.DASHSCOPE_MODEL}) 生成审稿意见...")
        response = requests.post(config.DASHSCOPE_API_URL, headers=headers, json=data, timeout=120)
        
        if response.status_code == 200:
            result = response.json()
            if "choices" in result and len(result["choices"]) > 0:
                review_text = result["choices"][0]["message"]["content"]
                print("审稿意见生成成功")
                return {
                    "review": review_text,
                    "usage": result.get("usage", {}),
                    "model": config.DASHSCOPE_MODEL,
                    "raw_response": result
                }
            else:
                print(f"API返回格式异常：{result}")
                return None
        else:
            print(f"API调用失败：{response.status_code} - {response.text}")
            return None
            
    except Exception as e:
        print(f"生成审稿意见时出错：{e}")
        return None


def generate_review_with_deepseek(content):
    """使用深度求索（DeepSeek）API生成审稿意见
    
    返回值:
        dict: {
            "review": str,           # 审稿内容
            "usage": dict,           # token使用统计
            "model": str,            # 使用的模型
            "raw_response": dict     # 完整API响应
        }
        或 None（失败时）
    """
    if not config.DEEPSEEK_API_KEY:
        print("错误：未设置DEEPSEEK_API_KEY环境变量")
        return None
    
    try:
        user_prompt = config.USER_PROMPT_TEMPLATE.format(content=content)
        
        headers = {
            "Authorization": f"Bearer {config.DEEPSEEK_API_KEY}",
            "Content-Type": "application/json"
        }
        
        data = {
            "model": config.DEEPSEEK_MODEL,
            "messages": [
                {"role": "system", "content": config.SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.7,
            "max_tokens": 2000
        }
        
        print(f"正在调用深度求索API ({config.DEEPSEEK_MODEL}) 生成审稿意见...")
        response = requests.post(config.DEEPSEEK_API_URL, headers=headers, json=data, timeout=120)
        
        if response.status_code == 200:
            result = response.json()
            if "choices" in result and len(result["choices"]) > 0:
                review_text = result["choices"][0]["message"]["content"]
                print("审稿意见生成成功")
                return {
                    "review": review_text,
                    "usage": result.get("usage", {}),
                    "model": config.DEEPSEEK_MODEL,
                    "raw_response": result
                }
            else:
                print(f"API返回格式异常：{result}")
                return None
        else:
            print(f"API调用失败：{response.status_code} - {response.text}")
            return None
            
    except Exception as e:
        print(f"生成审稿意见时出错：{e}")
        return None


def generate_review(content):
    """根据配置选择AI提供商生成审稿意见
    
    返回值:
        dict: {
            "review": str,           # 审稿内容
            "usage": dict,           # token使用统计
            "model": str,            # 使用的模型
            "raw_response": dict     # 完整API响应
        }
        或 None（失败时）
    """
    provider = config.AI_PROVIDER.lower()
    
    if provider == "dashscope":
        return generate_review_with_dashscope(content)
    elif provider == "openrouter":
        return generate_review_with_openrouter(content)
    elif provider == "deepseek":
        return generate_review_with_deepseek(content)
    else:
        print(f"未知的AI提供商：{provider}，使用默认的OpenRouter")
        return generate_review_with_openrouter(content)


def generate_reviews_for_all(date_str):
    """为所有PDF生成审稿意见"""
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
    
    print(f"开始生成审稿意见...")
    
    paper_index = 0
    for link, info in files_info.items():
        if "filename" not in info:
            continue
        
        paper_index += 1
        pdf_filename = info["filename"]
        pdf_path = os.path.join(date_dir, pdf_filename)
        
        # 创建论文详细日志
        paper_logger = create_paper_logger(date_str, paper_index, pdf_filename)
        
        if not os.path.exists(pdf_path):
            print(f"PDF文件不存在：{pdf_path}")
            continue
        
        # 检查是否已生成审稿意见
        if "review" in info:
            print(f"审稿意见已存在，跳过：{pdf_filename}")
            continue
        
        print(f"\n处理文件：{pdf_filename}")
        
        # 提取文本
        print("正在提取PDF文本...")
        ocr_result = extract_text_from_pdf_with_ocr(pdf_path)
        
        if not ocr_result:
            print(f"文本提取失败：{pdf_filename}")
            workflow_logger.log_ocr(pdf_filename, success=False)
            paper_logger.log_ocr(
                success=False,
                error="OCR提取失败"
            )
            continue
        
        # 截断参考文献后的内容
        truncated_content = truncate_text_after_references(ocr_result["content"])
        
        # 记录OCR日志
        workflow_logger.log_ocr(
            pdf_filename, 
            success=True, 
            pages=ocr_result.get("pages"),
            duration_s=ocr_result.get("duration")
        )
        paper_logger.log_ocr(
            success=True,
            pages=ocr_result.get("pages"),
            duration_s=ocr_result.get("duration"),
            final_content=truncated_content
        )
        
        # 生成审稿意见
        review_result = generate_review(truncated_content)
        
        if review_result:
            info["review"] = review_result["review"]
            # 实时保存到日期文件夹
            utils.save_manuscripts_json(manuscripts_data, date_str)
            print(f"已更新JSON：{link} -> 审稿意见已生成")
            
            # 记录审稿日志
            workflow_logger.log_review(
                pdf_filename,
                success=True,
                model=review_result.get("model"),
                usage=review_result.get("usage")
            )
            paper_logger.log_review(
                success=True,
                model=review_result.get("model"),
                usage=review_result.get("usage"),
                raw_response=review_result.get("raw_response")
            )
        else:
            print(f"审稿意见生成失败：{pdf_filename}")
            workflow_logger.log_review(pdf_filename, success=False)
            paper_logger.log_review(
                success=False,
                error="审稿意见生成失败"
            )
        
        # 完成论文日志
        paper_logger.finalize()
    
    print("\n所有审稿意见生成完成！")


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 2:
        date_str = sys.argv[1]
        generate_reviews_for_all(date_str)
