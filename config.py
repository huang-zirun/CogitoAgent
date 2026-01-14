"""
配置文件
"""
import os
from datetime import datetime
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

# 日期格式
DATE_FORMAT = "%y%m%d"

# 文件路径
MANUSCRIPTS_TXT = "manuscripts.txt"
MANUSCRIPTS_JSON = "manuscripts.json"

# 下载配置
DOWNLOAD_TIMEOUT = 300  # 下载超时时间（秒）
MAX_RETRIES = 3  # 最大重试次数
RETRY_DELAY = 10  # 重试延迟（秒）

# 浏览器配置
HEADLESS = True  # 是否无头模式
DOWNLOAD_DIR = os.path.join(os.getcwd(), "downloads")  # 临时下载目录

# OpenRouter API配置
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "openai/gpt-4-turbo-preview"  

# OCR配置
OCR_LANG = "en"  # English

# PaddleOCR API配置
OCR_API_URL = os.getenv("OCR_API_URL", "https://g1j7u194gdybh2t2.aistudio-app.com/layout-parsing")
OCR_API_TOKEN = os.getenv("OCR_API_TOKEN", "")  

# 审稿提示词
SYSTEM_PROMPT = """You are an experienced peer reviewer for top-tier journals. Your task is to provide concise, focused, and constructive critical feedback on submitted manuscripts. You excel at identifying the most significant strengths and weaknesses of a paper while maintaining a professional and objective tone.

When given a research paper, you will:

Begin with a brief summary (2-3 sentences) that accurately captures the paper's core contribution and methodology

Provide 4-6 numbered, specific, and actionable comments addressing the most critical aspects that would strengthen the paper if addressed

Focus on substantive issues related to methodological rigor, experimental validation, comparison to state-of-the-art, practical implications, or theoretical foundations

Ensure each comment is constructive, suggesting clear directions for improvement

Reference specific sections, claims, or results from the paper when relevant

Maintain consistent formatting and professional academic tone"""

USER_PROMPT_TEMPLATE = """
Please review the following research paper and provide peer review comments in English. Use the template below, focusing only on the most critical aspects that need improvement:

"The manuscript presents a [brief description of the paper's core contribution and approach]. Below are some comments for improvement:

[First critical comment addressing a major methodological or experimental issue]

[Second critical comment focusing on validation or comparison]

[Third critical comment about practical implications or limitations]

[Fourth critical comment regarding theoretical justification or related work]

[Fifth critical comment about presentation or additional analyses needed]

[Sixth critical comment, if applicable]"

[The full paper text :{content}]

Note: Do not provide generic praise or minor editorial suggestions. Focus exclusively on substantive issues that would significantly strengthen the paper's contribution if addressed."""
