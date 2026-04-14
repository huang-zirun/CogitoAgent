"""
Tests for core modules:
  - core/config.py       → AppConfig, PromptConfig
  - core/concurrency.py  → ConcurrencyManager, RetryStrategy
  - core/progress.py     → ProgressTracker, WorkflowProgress, ActivityEntry
"""

import asyncio
import time
from typing import List

import pytest
from core.concurrency import (
    ConcurrencyManager,
    RetryStrategy,
    concurrency_manager,
)
from core.config import config, prompts
from core.progress import (
    ActivityEntry,
    PaperProgress,
    ProgressTracker,
    WorkflowProgress,
    progress_tracker,
)

# ── Helpers ──────────────────────────────────────────────────────────────────


def make_tracker() -> ProgressTracker:
    """Create a fresh ProgressTracker instance that bypasses the singleton."""
    t = ProgressTracker.__new__(ProgressTracker)
    t.progress = WorkflowProgress()
    t._activity_log: List[ActivityEntry] = []
    t._max_log = 100
    t.initialized = True
    return t


# ════════════════════════════════════════════════════════════════════════════
# AppConfig
# ════════════════════════════════════════════════════════════════════════════


class TestAppConfig:
    def test_loads_without_error(self):
        assert config is not None

    def test_date_format(self):
        assert config.date_format == "%y%m%d"

    def test_ai_provider_is_valid(self):
        assert config.ai_provider in ("openrouter", "dashscope", "deepseek")

    def test_concurrency_limits_positive(self):
        assert config.max_concurrent_downloads >= 1
        assert config.max_concurrent_ocr >= 1
        assert config.max_concurrent_llm >= 1

    def test_retry_settings_positive(self):
        assert config.max_retries >= 1
        assert config.retry_delay >= 0

    def test_ocr_timeout_positive(self):
        assert config.ocr_timeout > 0

    def test_manuscripts_filename(self):
        assert config.manuscripts_txt == "manuscripts.txt"

    def test_outbound_proxy_defaults_to_disabled(self):
        assert config.outbound_proxy_url == ""
        assert config.outbound_proxy_allow_hosts == ""


class TestPromptConfig:
    def test_system_prompt_non_empty(self):
        assert len(prompts.SYSTEM_PROMPT) > 50

    def test_user_prompt_has_content_placeholder(self):
        assert "{content}" in prompts.USER_PROMPT_TEMPLATE

    def test_user_prompt_non_empty(self):
        assert len(prompts.USER_PROMPT_TEMPLATE) > 50


# ════════════════════════════════════════════════════════════════════════════
# ConcurrencyManager
# ════════════════════════════════════════════════════════════════════════════


class TestConcurrencyManager:
    def test_singleton_pattern(self):
        mgr1 = ConcurrencyManager()
        mgr2 = ConcurrencyManager()
        assert mgr1 is mgr2

    def test_singleton_is_global_instance(self):
        assert ConcurrencyManager() is concurrency_manager

    def test_get_status_has_required_keys(self):
        status = concurrency_manager.get_status()
        required = {
            "download_in_use",
            "download_max",
            "ocr_in_use",
            "ocr_max",
            "llm_in_use",
            "llm_max",
        }
        assert required.issubset(set(status.keys()))

    def test_initial_in_use_counts_are_zero(self):
        status = concurrency_manager.get_status()
        assert status["download_in_use"] == 0
        assert status["ocr_in_use"] == 0
        assert status["llm_in_use"] == 0

    def test_max_values_match_config(self):
        status = concurrency_manager.get_status()
        assert status["download_max"] == config.max_concurrent_downloads
        assert status["ocr_max"] == config.max_concurrent_ocr
        assert status["llm_max"] == config.max_concurrent_llm


# ════════════════════════════════════════════════════════════════════════════
# RetryStrategy
# ════════════════════════════════════════════════════════════════════════════


class TestRetryStrategy:
    @pytest.mark.asyncio
    async def test_sync_function_returns_result(self):
        def add(a, b):
            return a + b

        strategy = RetryStrategy(max_attempts=1)
        result = await strategy.execute(add, 3, 5)
        assert result == 8

    @pytest.mark.asyncio
    async def test_async_function_returns_result(self):
        async def mul(a, b):
            return a * b

        strategy = RetryStrategy(max_attempts=1)
        result = await strategy.execute(mul, 4, 6)
        assert result == 24

    @pytest.mark.asyncio
    async def test_sync_function_does_not_block_event_loop(self):
        """Three 100 ms blocking calls should finish in ~100 ms (parallel)."""

        def slow(n):
            time.sleep(0.1)
            return n

        strategy = RetryStrategy(max_attempts=1)
        start = time.time()
        results = await asyncio.gather(
            strategy.execute(slow, 1),
            strategy.execute(slow, 2),
            strategy.execute(slow, 3),
        )
        elapsed = time.time() - start

        assert sorted(results) == [1, 2, 3]
        assert elapsed < 0.35, (
            f"Expected ~0.1 s (parallel) but got {elapsed:.2f} s (serial)"
        )

    @pytest.mark.asyncio
    async def test_retries_on_transient_failure(self):
        attempts: List[int] = []

        def flaky():
            attempts.append(1)
            if len(attempts) < 3:
                raise ValueError("not yet")
            return "ok"

        strategy = RetryStrategy(
            max_attempts=3, initial_delay=0.01, exponential_base=1.0
        )
        result = await strategy.execute(flaky)
        assert result == "ok"
        assert len(attempts) == 3

    @pytest.mark.asyncio
    async def test_raises_after_max_attempts(self):
        def always_fails():
            raise RuntimeError("permanent failure")

        strategy = RetryStrategy(max_attempts=2, initial_delay=0.01)
        with pytest.raises(RuntimeError, match="permanent failure"):
            await strategy.execute(always_fails)

    def test_get_delay_respects_max(self):
        strategy = RetryStrategy(initial_delay=1.0, max_delay=5.0, exponential_base=2.0)
        assert strategy.get_delay(0) == 1.0
        assert strategy.get_delay(1) == 2.0
        assert strategy.get_delay(2) == 4.0
        assert strategy.get_delay(10) == 5.0  # capped at max_delay

    def test_get_delay_exponential_growth(self):
        strategy = RetryStrategy(
            initial_delay=0.5, max_delay=100.0, exponential_base=3.0
        )
        assert strategy.get_delay(0) == 0.5
        assert strategy.get_delay(1) == 1.5
        assert strategy.get_delay(2) == 4.5


# ════════════════════════════════════════════════════════════════════════════
# ProgressTracker
# ════════════════════════════════════════════════════════════════════════════


class TestProgressTracker:
    def test_singleton_pattern(self):
        t1 = ProgressTracker()
        t2 = ProgressTracker()
        assert t1 is t2

    def test_initialize_sets_paper_count(self):
        t = make_tracker()
        t.initialize(3, ["u1", "u2", "u3"])
        assert t.progress.total_papers == 3
        assert len(t.progress.papers) == 3

    def test_initialize_sets_paper_urls(self):
        t = make_tracker()
        urls = ["https://a.com", "https://b.com"]
        t.initialize(2, urls)
        assert t.progress.papers[1].url == "https://a.com"
        assert t.progress.papers[2].url == "https://b.com"

    def test_initial_paper_status_is_pending(self):
        t = make_tracker()
        t.initialize(1, ["https://x.com"])
        assert t.progress.papers[1].status == "pending"
        assert t.progress.papers[1].current_step == "queued"

    def test_start_paper_increments_in_progress(self):
        t = make_tracker()
        t.initialize(2, ["u1", "u2"])
        t.start_paper(1)
        assert t.progress.in_progress == 1
        assert t.progress.papers[1].status == "in_progress"

    def test_update_step(self):
        t = make_tracker()
        t.initialize(1, ["u1"])
        t.start_paper(1)
        t.update_step(1, "downloading")
        assert t.progress.papers[1].current_step == "downloading"

    def test_update_stage_updates_status_payload(self):
        t = make_tracker()
        t.initialize(1, ["u1"])
        t.update_stage(1, "acquire", "completed")
        t.update_stage(1, "convert", "completed")
        t.update_stage(1, "ocr", "completed")
        t.update_stage(1, "review", "completed")
        assert t.progress.papers[1].status == "completed"

    def test_complete_paper_success(self):
        t = make_tracker()
        t.initialize(1, ["u1"])
        t.start_paper(1)
        t.complete_paper(1, success=True)
        assert t.progress.completed == 1
        assert t.progress.failed == 0
        assert t.progress.in_progress == 0
        assert t.progress.papers[1].status == "completed"

    def test_complete_paper_failure(self):
        t = make_tracker()
        t.initialize(1, ["u1"])
        t.start_paper(1)
        t.complete_paper(1, success=False, error="timed out")
        assert t.progress.failed == 1
        assert t.progress.completed == 0
        assert t.progress.in_progress == 0
        assert t.progress.papers[1].active_error == "timed out"

    def test_complete_paper_success_clears_active_error(self):
        t = make_tracker()
        t.initialize(1, ["u1"])
        t.start_paper(1)
        t.complete_paper(1, success=False, error="timed out")
        t.reset()
        t.initialize(1, ["u1"])
        t.start_paper(1)
        t.complete_paper(1, success=True)
        assert t.progress.papers[1].active_error is None

    def test_completed_paper_with_error_history_has_no_active_error(self):
        t = make_tracker()
        t.initialize(
            1,
            [
                {
                    "source_type": "url",
                    "source": "https://example.com",
                    "url": "https://example.com",
                    "display_name": "https://example.com",
                    "status": "completed",
                    "stages": {
                        "acquire": "completed",
                        "convert": "completed",
                        "ocr": "skipped",
                        "review": "completed",
                    },
                    "error_log": ["old error"],
                }
            ],
        )
        assert t.progress.papers[1].active_error is None

    def test_apply_state_failed_sets_active_error(self):
        t = make_tracker()
        t.initialize(1, ["u1"])
        t.apply_state(
            1,
            {
                "status": "failed",
                "stages": {
                    "acquire": "completed",
                    "convert": "completed",
                    "ocr": "failed",
                    "review": "pending",
                },
                "error_log": ["ocr failed"],
            },
        )
        assert t.progress.papers[1].active_error == "ocr failed"

    def test_apply_state_completed_clears_stale_active_error(self):
        t = make_tracker()
        t.initialize(1, ["u1"])
        t.apply_state(
            1,
            {
                "status": "failed",
                "stages": {
                    "acquire": "completed",
                    "convert": "completed",
                    "ocr": "failed",
                    "review": "pending",
                },
                "error_log": ["ocr failed"],
            },
        )
        t.apply_state(
            1,
            {
                "status": "completed",
                "stages": {
                    "acquire": "completed",
                    "convert": "completed",
                    "ocr": "skipped",
                    "review": "completed",
                },
                "error_log": ["ocr failed"],
            },
        )
        assert t.progress.papers[1].active_error is None

    def test_complete_paper_is_idempotent(self):
        """Calling complete_paper twice must not double-count."""
        t = make_tracker()
        t.initialize(1, ["u1"])
        t.start_paper(1)
        t.complete_paper(1, success=True)
        t.complete_paper(1, success=True)  # second call — must be a no-op
        assert t.progress.completed == 1  # NOT 2
        assert t.progress.in_progress == 0  # NOT -1

    def test_in_progress_never_goes_negative(self):
        t = make_tracker()
        t.initialize(1, ["u1"])
        t.start_paper(1)
        t.complete_paper(1, success=False)
        t.complete_paper(1, success=False)  # second call
        assert t.progress.in_progress >= 0

    def test_multiple_papers_lifecycle(self):
        t = make_tracker()
        t.initialize(3, ["u1", "u2", "u3"])
        for i in (1, 2, 3):
            t.start_paper(i)
        assert t.progress.in_progress == 3
        t.complete_paper(1, success=True)
        t.complete_paper(2, success=False)
        assert t.progress.completed == 1
        assert t.progress.failed == 1
        assert t.progress.in_progress == 1

    def test_completion_rate_calculation(self):
        t = make_tracker()
        t.initialize(4, ["u1", "u2", "u3", "u4"])
        for i in range(1, 3):
            t.start_paper(i)
            t.complete_paper(i, success=True)
        assert t.progress.completion_rate == 50.0

    def test_completion_rate_zero_when_none_done(self):
        t = make_tracker()
        t.initialize(3, ["u1", "u2", "u3"])
        assert t.progress.completion_rate == 0.0

    def test_completion_rate_zero_when_no_papers(self):
        t = make_tracker()
        assert t.progress.completion_rate == 0.0

    def test_pending_count(self):
        t = make_tracker()
        t.initialize(4, ["u1", "u2", "u3", "u4"])
        t.start_paper(1)
        # 4 total - 1 in_progress - 0 completed - 0 failed = 3 pending
        assert t.progress.pending == 3

    def test_activity_log_append(self):
        t = make_tracker()
        t.log("hello", "info")
        t.log("world", "success")
        log = t.get_activity_log()
        assert len(log) == 2
        assert log[0]["message"] == "hello"
        assert log[0]["level"] == "info"
        assert log[1]["level"] == "success"

    def test_activity_log_default_level_is_info(self):
        t = make_tracker()
        t.log("no level given")
        assert t.get_activity_log()[0]["level"] == "info"

    def test_activity_log_trimmed_to_max(self):
        t = make_tracker()
        t._max_log = 5
        for i in range(10):
            t.log(f"msg {i}", "info")
        log = t.get_activity_log()
        assert len(log) == 5
        assert log[-1]["message"] == "msg 9"  # latest entries kept

    def test_activity_log_returns_dicts(self):
        t = make_tracker()
        t.log("test entry", "warning")
        entry = t.get_activity_log()[0]
        assert "timestamp" in entry
        assert "message" in entry
        assert "level" in entry

    def test_activity_log_has_timestamp(self):
        import re

        t = make_tracker()
        t.log("ts test", "info")
        ts = t.get_activity_log()[0]["timestamp"]
        # Expect HH:MM:SS format
        assert re.match(r"^\d{2}:\d{2}:\d{2}$", ts), f"Bad timestamp: {ts!r}"

    def test_reset_clears_progress(self):
        t = make_tracker()
        t.initialize(2, ["u1", "u2"])
        t.start_paper(1)
        t.reset()
        assert t.progress.total_papers == 0
        assert t.progress.in_progress == 0
        assert len(t.progress.papers) == 0

    def test_reset_clears_activity_log(self):
        t = make_tracker()
        t.log("before reset", "info")
        t.reset()
        assert t.get_activity_log() == []

    def test_get_paper_status_list_length(self):
        t = make_tracker()
        t.initialize(3, ["https://a.com", "https://b.com", "https://c.com"])
        assert len(t.get_paper_status_list()) == 3

    def test_get_paper_status_list_structure(self):
        t = make_tracker()
        t.initialize(1, ["https://a.com"])
        item = t.get_paper_status_list()[0]
        required = {
            "paper_id",
            "url",
            "status",
            "current_step",
            "stages",
            "duration_str",
            "duration_seconds",
            "active_error",
            "error",
        }
        assert required.issubset(set(item.keys()))

    def test_get_paper_status_list_values(self):
        t = make_tracker()
        t.initialize(1, ["https://example.com"])
        item = t.get_paper_status_list()[0]
        assert item["paper_id"] == 1
        assert item["url"] == "https://example.com"
        assert item["status"] == "pending"

    def test_get_summary_string_format(self):
        t = make_tracker()
        t.initialize(3, ["u1", "u2", "u3"])
        summary = t.get_summary()
        assert "0/3" in summary

    def test_eta_str_calculating_when_none_done(self):
        t = make_tracker()
        t.initialize(3, ["u1", "u2", "u3"])
        assert t.progress.eta_str == "Calculating..."

    def test_eta_str_done_when_all_complete(self):
        t = make_tracker()
        t.initialize(2, ["u1", "u2"])
        for i in (1, 2):
            t.start_paper(i)
            t.complete_paper(i, success=True)
        assert t.progress.eta_str == "Done"

    def test_elapsed_time_increases(self):
        t = make_tracker()
        t1 = t.progress.elapsed_time
        time.sleep(0.05)
        t2 = t.progress.elapsed_time
        assert t2 > t1


# ════════════════════════════════════════════════════════════════════════════
# PaperProgress
# ════════════════════════════════════════════════════════════════════════════


class TestPaperProgress:
    def test_duration_none_when_not_started(self):
        p = PaperProgress(paper_id=1, url="https://x.com")
        assert p.duration is None

    def test_duration_increases_after_start(self):
        p = PaperProgress(paper_id=1, url="https://x.com")
        p.start_time = time.time()
        time.sleep(0.05)
        assert p.duration is not None
        assert p.duration >= 0.04

    def test_duration_str_na_when_not_started(self):
        p = PaperProgress(paper_id=1, url="https://x.com")
        assert p.duration_str == "N/A"

    def test_duration_str_seconds(self):
        p = PaperProgress(paper_id=1, url="https://x.com")
        p.start_time = time.time() - 5
        p.end_time = p.start_time + 5
        assert "5s" in p.duration_str

    def test_duration_str_minutes(self):
        p = PaperProgress(paper_id=1, url="https://x.com")
        p.start_time = time.time() - 90
        p.end_time = p.start_time + 90
        assert "m" in p.duration_str
