"""
LLM Service for generating peer reviews using various AI providers
Refactored from module4_review.py
Includes retry logic with exponential backoff
"""
import time
from typing import Dict, Any
import requests

from core.config import config, prompts
from core.state import ReviewResult
from core.concurrency import llm_retry_strategy
from services.http_client import request as outbound_request, resolve_outbound_route


class LLMService:
    """Service for generating AI-powered peer reviews"""

    def __init__(self, provider: str = None):
        self.provider = provider or config.ai_provider
        self._setup_provider()

    def _setup_provider(self):
        """Setup API credentials based on provider"""
        if self.provider == "openrouter":
            self.api_url = config.openrouter_api_url
            self.api_key = config.openrouter_api_key
            self.model = config.openrouter_model
        elif self.provider == "dashscope":
            self.api_url = config.dashscope_api_url
            self.api_key = config.dashscope_api_key
            self.model = config.dashscope_model
        elif self.provider == "deepseek":
            self.api_url = config.deepseek_api_url
            self.api_key = config.deepseek_api_key
            self.model = config.deepseek_model
        else:
            raise ValueError(f"Unknown AI provider: {self.provider}")

        if not self.api_key:
            raise ValueError(f"API key not configured for provider: {self.provider}")

    async def generate_review_async(self, content: str, temperature: float = 0.7, max_tokens: int = 2000) -> ReviewResult:
        """
        Async version with retry logic
        """
        return await llm_retry_strategy.execute(
            self._generate_review_impl,
            content,
            temperature,
            max_tokens
        )

    def _generate_review_impl(self, content: str, temperature: float = 0.7, max_tokens: int = 2000) -> ReviewResult:
        """Internal implementation (for retry wrapper)"""
        return self.generate_review(content, temperature, max_tokens)

    def generate_review(self, content: str, temperature: float = 0.7, max_tokens: int = 2000) -> ReviewResult:
        """
        Generate peer review for manuscript content

        Args:
            content: Extracted manuscript text
            temperature: LLM temperature (0-1)
            max_tokens: Maximum tokens in response

        Returns:
            ReviewResult with generated review and metadata
        """
        start_time = time.time()

        try:
            # Build user prompt
            user_prompt = prompts.USER_PROMPT_TEMPLATE.format(content=content)

            # Build request payload (OpenAI-compatible format)
            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": prompts.SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": temperature,
                "max_tokens": max_tokens
            }

            # Set headers
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}"
            }

            # Make API call
            response = outbound_request(
                "POST",
                self.api_url,
                json=payload,
                headers=headers,
                timeout=120,  # 2 minutes
            )

            duration = time.time() - start_time

            if response.status_code != 200:
                return ReviewResult(
                    success=False,
                    review=None,
                    model=None,
                    tokens=None,
                    duration=duration,
                    error=f"API returned {response.status_code}: {response.text[:200]}"
                )

            result = response.json()

            # Extract review text
            if "choices" not in result or len(result["choices"]) == 0:
                return ReviewResult(
                    success=False,
                    review=None,
                    model=None,
                    tokens=None,
                    duration=duration,
                    error=f"Invalid API response format (missing choices)"
                )

            review_text = result["choices"][0]["message"]["content"]

            # Extract token usage
            tokens = None
            if "usage" in result:
                tokens = {
                    "prompt_tokens": result["usage"].get("prompt_tokens", 0),
                    "completion_tokens": result["usage"].get("completion_tokens", 0),
                    "total_tokens": result["usage"].get("total_tokens", 0)
                }

            return ReviewResult(
                success=True,
                review=review_text,
                model=result.get("model", self.model),
                tokens=tokens,
                duration=duration,
                error=None
            )

        except requests.Timeout:
            duration = time.time() - start_time
            return ReviewResult(
                success=False,
                review=None,
                model=None,
                tokens=None,
                duration=duration,
                error="LLM API timeout after 120s"
            )

        except Exception as e:
            duration = time.time() - start_time
            route = resolve_outbound_route(self.api_url)
            return ReviewResult(
                success=False,
                review=None,
                model=None,
                tokens=None,
                duration=duration,
                error=f"Review generation failed ({route.describe()}): {str(e)}"
            )
