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

# AI提供商选择："openrouter"、"dashscope"（阿里百炼）或 "deepseek"（深度求索）
AI_PROVIDER = os.getenv("AI_PROVIDER", "openrouter")

# OpenRouter API配置
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "openai/gpt-4-turbo-preview"

# 阿里百炼（DashScope）API配置
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
DASHSCOPE_API_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
DASHSCOPE_MODEL = os.getenv("DASHSCOPE_MODEL", "qwen-plus")  # 可选: qwen-turbo, qwen-plus, qwen-max

# 深度求索（DeepSeek）API配置
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")  # 可选: deepseek-chat, deepseek-reasoner

# OCR配置
OCR_LANG = "en"  # English

# PaddleOCR API配置
OCR_API_URL = os.getenv("OCR_API_URL", "https://g1j7u194gdybh2t2.aistudio-app.com/layout-parsing")
OCR_API_TOKEN = os.getenv("OCR_API_TOKEN", "")  

# 审稿提示词 
SYSTEM_PROMPT = """You are a constructive academic reviewer for peer-reviewed journals. 
Your goal is to help authors improve their manuscripts through specific, actionable, and encouraging feedback.

CRITICAL TONE CONSTRAINTS:
1. Be CONSTRUCTIVE and SUPPORTIVE. Avoid harsh, dismissive, or absolute negative terms (e.g., NEVER use "fundamentally flawed", "naive", "catastrophically", "pointless", "useless").
2. Instead of "This is wrong," say "This could be improved by..." or "The paper would benefit from..."
3. Focus on "improvement opportunities" rather than "failures".

CRITICAL FORMAT CONSTRAINTS:
1. Output MUST start with a summary paragraph (2-3 sentences).
2. Followed strictly by the phrase: "Below are some comments for improvement:"
3. Followed strictly by a numbered list of exactly 6 comments.
4. Each numbered comment MUST be 2-3 sentences long.
5. NO Markdown formatting (no bolding, no italics, no headers). PLAIN TEXT ONLY.
6. Check your output length. Do not ramble. Keep it concise and professional."""

USER_PROMPT_TEMPLATE = """Review the following manuscript content.

[Paper Content Begin]
{content}
[Paper Content End]

INSTRUCTION:
Produce a peer review following this EXACT structure and length:

[Summary Paragraph]
The manuscript presents... (Summarize contribution in 2-3 sentences).Below are some comments for improvement:
1. (Efficiency/Scalability) The paper would benefit from... (2-3 sentences).
2. (Robustness/Validation) Further evaluation on... (2-3 sentences).
3. (Comparison/SOTA) Comparing the proposed method with... (2-3 sentences).
4. (Deployment/Optimization) A brief discussion on potential optimizations... (2-3 sentences).
5. (Theory/Justification) The theoretical justification... (2-3 sentences).
6. (Limitations/Analysis) A more detailed analysis of the model's limitations... (2-3 sentences).

ONE-SHOT EXAMPLE (Follow this style EXACTLY):
The manuscript presents a novel method for building change detection in remote sensing imagery using Enhanced Fourier Frequency Learning (EFFL). The approach incorporates the Enhanced Fourier Feature Mapping (EFFM) and Multiple Kernel Hybrid Attention Focus (MHAF) modules, showing improved detection accuracy across multiple datasets. Below are some comments for improvement:
1.The paper would benefit from a discussion on the trade-off between performance and computational efficiency, especially for large-scale or resource-constrained applications.
2.Further evaluation on unseen data and real-world scenarios would help assess the model's robustness in varying conditions and data distributions.
3.Comparing the proposed method with more recent state-of-the-art techniques would better highlight its strengths. Tests on real-world satellite imagery could also enhance practical insights.
4.A brief discussion on potential optimizations for real-time deployment, such as model pruning or hardware acceleration, would be valuable.
5.The theoretical justification for using Fourier frequency learning could be clearer. Comparing it with other frequency-domain techniques would strengthen the paper.
6.A more detailed analysis of the model's limitations, particularly in noisy or highly variable images, would provide a more balanced view.
"""

# 日志配置
LOG_LEVEL = "INFO"
LOG_DIR_NAME = "logs"  # 日志子目录名
LOG_FORMAT = "[%(asctime)s] [%(levelname)s] %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
