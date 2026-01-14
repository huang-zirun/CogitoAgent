"""
功能4：使用paddleOCR-VL和OpenRouter API生成审稿意见
"""
import os
import json
import base64
import requests
import config
import utils


def extract_text_from_pdf_with_ocr(pdf_path):
    """使用PaddleOCR API提取PDF文本"""
    if not config.OCR_API_TOKEN:
        print("错误：未设置OCR_API_TOKEN环境变量或配置")
        return None
    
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
            return markdown_content
        else:
            print("未提取到任何文本内容")
            return None
            
    except Exception as e:
        print(f"OCR提取失败 {pdf_path}：{e}")
        import traceback
        traceback.print_exc()
        return None


def generate_review_with_openrouter(content):
    """使用OpenRouter API生成审稿意见"""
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
                return review_text
            else:
                print(f"API返回格式异常：{result}")
                return None
        else:
            print(f"API调用失败：{response.status_code} - {response.text}")
            return None
            
    except Exception as e:
        print(f"生成审稿意见时出错：{e}")
        return None


def generate_reviews_for_all(date_str):
    """为所有PDF生成审稿意见"""
    date_dir = date_str
    manuscripts_data = utils.load_manuscripts_json(date_str)
    
    if not manuscripts_data:
        print(f"日期 {date_str} 的JSON文件不存在")
        return
    
    files_info = manuscripts_data.get("files", {})
    
    if not files_info:
        print("没有找到文件信息")
        return
    
    print(f"开始生成审稿意见...")
    
    for link, info in files_info.items():
        if "filename" not in info:
            continue
        
        pdf_filename = info["filename"]
        pdf_path = os.path.join(date_dir, pdf_filename)
        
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
        markdown_content = extract_text_from_pdf_with_ocr(pdf_path)
        
        if not markdown_content:
            print(f"文本提取失败：{pdf_filename}")
            continue
        
        # 生成审稿意见
        review_text = generate_review_with_openrouter(markdown_content)
        
        if review_text:
            info["review"] = review_text
            # 实时保存到日期文件夹
            utils.save_manuscripts_json(manuscripts_data, date_str)
            print(f"已更新JSON：{link} -> 审稿意见已生成")
        else:
            print(f"审稿意见生成失败：{pdf_filename}")
    
    print("\n所有审稿意见生成完成！")


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 2:
        date_str = sys.argv[1]
        generate_reviews_for_all(date_str)
