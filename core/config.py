"""
Configuration module for Cogito Agent System
Refactored from original config.py with better structure
"""
import os
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env file
load_dotenv()


class AppConfig(BaseSettings):
    """Application configuration using Pydantic Settings"""

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        env_prefix="",
        extra="ignore",
    )

    # Date and file paths
    date_format: str = "%y%m%d"
    manuscripts_txt: str = "manuscripts.txt"
    manuscripts_dir: str = "manuscripts"
    manuscripts_json: str = "manuscripts.json"

    # Download configuration
    download_timeout: int = 300  # seconds
    max_retries: int = 3
    retry_delay: int = 10  # seconds

    # Browser configuration
    headless: bool = True
    download_dir: Path = Field(default_factory=lambda: Path.cwd() / "downloads")

    # Concurrency limits for Agent system
    max_concurrent_downloads: int = 3  # Limit Selenium instances
    max_concurrent_ocr: int = 2        # Limit OCR API calls
    max_concurrent_llm: int = 5        # Limit AI API calls

    # AI Provider
    ai_provider: Literal["openrouter", "dashscope", "deepseek"] = "openrouter"

    # OpenRouter
    openrouter_api_key: str = ""
    openrouter_api_url: str = "https://openrouter.ai/api/v1/chat/completions"
    openrouter_model: str = "openai/gpt-4-turbo-preview"

    # DashScope (Alibaba)
    dashscope_api_key: str = ""
    dashscope_api_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
    dashscope_model: str = "qwen-plus"

    # DeepSeek
    deepseek_api_key: str = ""
    deepseek_api_url: str = "https://api.deepseek.com/chat/completions"
    deepseek_model: str = "deepseek-chat"

    # OCR Configuration (PaddleOCR VL)
    ocr_lang: str = "en"
    ocr_api_url: str = "https://44a8bf4cl2lbybdc.aistudio-app.com/layout-parsing"
    ocr_api_token: str = ""
    ocr_timeout: int = 300  # 5 minutes for large PDFs
    ocr_save_images: bool = True  # Save extracted images from PDFs

    # Outbound HTTP proxy policy
    outbound_proxy_url: str = ""
    outbound_proxy_allow_hosts: str = ""

    # Logging
    log_level: str = "INFO"
    log_dir_name: str = "logs"
    log_format: str = "[%(asctime)s] [%(levelname)s] %(message)s"
    log_date_format: str = "%Y-%m-%d %H:%M:%S"


def mask_secret(value: str, visible_prefix: int = 4, visible_suffix: int = 4) -> str:
    if not value or len(value) <= visible_prefix + visible_suffix:
        return "****" if value else ""
    return f"{value[:visible_prefix]}{'*' * (len(value) - visible_prefix - visible_suffix)}{value[-visible_suffix:]}"


class PromptConfig:
    """Prompts configuration (kept separate for easy modification)"""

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


# Global config instance
config = AppConfig()
prompts = PromptConfig()
