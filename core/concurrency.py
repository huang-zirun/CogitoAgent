"""
Concurrency control and resource management.
Provides semaphores and rate limiting for parallel operations.
Phase 4: RetryStrategy.execute uses run_in_executor for sync functions.
Phase 5: Added explicit in-use counters for the Web UI.
"""
import asyncio
import functools
import time
from typing import Optional
from contextlib import asynccontextmanager

from core.config import config


class ConcurrencyManager:
    """
    Manages concurrent resource access using semaphores.
    Prevents resource exhaustion and controls parallel execution.
    Singleton – only one instance exists for the process lifetime.
    """

    _instance: Optional['ConcurrencyManager'] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, 'initialized'):
            self.download_semaphore = asyncio.Semaphore(config.max_concurrent_downloads)
            self.ocr_semaphore      = asyncio.Semaphore(config.max_concurrent_ocr)
            self.llm_semaphore      = asyncio.Semaphore(config.max_concurrent_llm)

            # Explicit in-use counters (avoids relying on semaphore._value)
            self._download_in_use: int = 0
            self._ocr_in_use:      int = 0
            self._llm_in_use:      int = 0

            # Rate-limiting state
            self.last_ocr_call:    float = 0.0
            self.last_llm_call:    float = 0.0
            self.min_ocr_interval: float = 0.5   # seconds
            self.min_llm_interval: float = 0.2   # seconds

            self.initialized = True

    @asynccontextmanager
    async def acquire_download(self):
        """Acquire a download slot (blocks when all slots are taken)."""
        async with self.download_semaphore:
            self._download_in_use += 1
            print(f"  [Concurrency] Download slot acquired ({self._download_in_use}/{config.max_concurrent_downloads})")
            try:
                yield
            finally:
                self._download_in_use -= 1
                print(f"  [Concurrency] Download slot released ({self._download_in_use}/{config.max_concurrent_downloads})")

    @asynccontextmanager
    async def acquire_ocr(self):
        """Acquire an OCR slot with rate limiting."""
        async with self.ocr_semaphore:
            # Rate limiting
            now = time.time()
            elapsed = now - self.last_ocr_call
            if elapsed < self.min_ocr_interval:
                wait_time = self.min_ocr_interval - elapsed
                print(f"  [Concurrency] Rate-limiting OCR, waiting {wait_time:.2f}s")
                await asyncio.sleep(wait_time)
            self.last_ocr_call = time.time()

            self._ocr_in_use += 1
            print(f"  [Concurrency] OCR slot acquired ({self._ocr_in_use}/{config.max_concurrent_ocr})")
            try:
                yield
            finally:
                self._ocr_in_use -= 1
                print(f"  [Concurrency] OCR slot released ({self._ocr_in_use}/{config.max_concurrent_ocr})")

    @asynccontextmanager
    async def acquire_llm(self):
        """Acquire an LLM slot with rate limiting."""
        async with self.llm_semaphore:
            # Rate limiting
            now = time.time()
            elapsed = now - self.last_llm_call
            if elapsed < self.min_llm_interval:
                wait_time = self.min_llm_interval - elapsed
                print(f"  [Concurrency] Rate-limiting LLM, waiting {wait_time:.2f}s")
                await asyncio.sleep(wait_time)
            self.last_llm_call = time.time()

            self._llm_in_use += 1
            print(f"  [Concurrency] LLM slot acquired ({self._llm_in_use}/{config.max_concurrent_llm})")
            try:
                yield
            finally:
                self._llm_in_use -= 1
                print(f"  [Concurrency] LLM slot released ({self._llm_in_use}/{config.max_concurrent_llm})")

    def get_status(self) -> dict:
        """
        Return current concurrency status.
        Uses explicit in-use counters (not semaphore._value).
        """
        return {
            "download_in_use": self._download_in_use,
            "download_max":    config.max_concurrent_downloads,
            "ocr_in_use":      self._ocr_in_use,
            "ocr_max":         config.max_concurrent_ocr,
            "llm_in_use":      self._llm_in_use,
            "llm_max":         config.max_concurrent_llm,
        }


# ── Global singleton ────────────────────────────────────────────────────────
concurrency_manager = ConcurrencyManager()


# ── Retry strategy ──────────────────────────────────────────────────────────

class RetryStrategy:
    """
    Exponential-backoff retry strategy.
    Phase 4 fix: sync functions are dispatched to a thread-pool executor
    so they never block the asyncio event loop.
    """

    def __init__(
        self,
        max_attempts:    int   = 3,
        initial_delay:   float = 1.0,
        max_delay:       float = 60.0,
        exponential_base: float = 2.0,
    ):
        self.max_attempts     = max_attempts
        self.initial_delay    = initial_delay
        self.max_delay        = max_delay
        self.exponential_base = exponential_base

    def get_delay(self, attempt: int) -> float:
        delay = self.initial_delay * (self.exponential_base ** attempt)
        return min(delay, self.max_delay)

    async def execute(self, func, *args, **kwargs):
        """
        Execute *func* with automatic retry and exponential back-off.

        Sync functions are automatically offloaded to a thread-pool executor
        so they do not block the asyncio event loop.
        """
        loop = asyncio.get_running_loop()
        last_exception = None

        for attempt in range(self.max_attempts):
            try:
                if asyncio.iscoroutinefunction(func):
                    result = await func(*args, **kwargs)
                else:
                    result = await loop.run_in_executor(
                        None,
                        functools.partial(func, *args, **kwargs),
                    )
                if attempt > 0:
                    print(f"  [Retry] Succeeded on attempt {attempt + 1}")
                return result

            except Exception as e:
                last_exception = e
                if attempt < self.max_attempts - 1:
                    delay = self.get_delay(attempt)
                    print(f"  [Retry] Attempt {attempt + 1}/{self.max_attempts} failed: {e}")
                    print(f"  [Retry] Waiting {delay:.1f}s before retry…")
                    await asyncio.sleep(delay)
                else:
                    print(f"  [Retry] All {self.max_attempts} attempts exhausted. "
                          f"Last error: {e}")

        raise last_exception


# Pre-configured strategies
ocr_retry_strategy = RetryStrategy(
    max_attempts=3, initial_delay=2.0, max_delay=30.0, exponential_base=2.0
)
llm_retry_strategy = RetryStrategy(
    max_attempts=3, initial_delay=1.0, max_delay=20.0, exponential_base=2.0
)
download_retry_strategy = RetryStrategy(
    max_attempts=3, initial_delay=5.0, max_delay=60.0, exponential_base=2.0
)
