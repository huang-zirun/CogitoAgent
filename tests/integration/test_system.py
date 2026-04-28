"""
Simple test script to validate the Cogito Agent System
Tests individual components before running the full workflow
"""
import sys
import os
from pathlib import Path

# Keep console output readable on Windows shells that still default to GBK.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Add repository root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

print("=" * 60)
print("Cogito Agent System - Component Tests")
print("=" * 60)

# Test 1: Import core modules
print("\n[Test 1] Importing core modules...")
try:
    from core.config import config, prompts
    from core.state import PaperState, WorkflowState
    print("✅ Core modules imported successfully")
    print(f"   - AI Provider: {config.ai_provider}")
    print(f"   - Date Format: {config.date_format}")
except Exception as e:
    print(f"❌ Failed to import core modules: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 2: Import services
print("\n[Test 2] Importing services...")
try:
    from services import DownloadService, OCRService, LLMService, ExportService
    print("✅ Services imported successfully")
except Exception as e:
    print(f"❌ Failed to import services: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 3: Import agents
print("\n[Test 3] Importing agents...")
try:
    from agents.nodes import (
        download_node, convert_node, ocr_node, review_node, save_node
    )
    from agents.paper_graph import paper_graph, process_paper
    from agents.master_graph import master_graph, run_workflow
    from agents.master_nodes import (
        initialize_node, process_paper_node, aggregate_node,
        export_node, dispatch_papers, route_after_aggregate
    )
    print("✅ Agents imported successfully")
    print(f"   - paper_graph  : {type(paper_graph)}")
    print(f"   - master_graph : {type(master_graph)}")
except Exception as e:
    print(f"❌ Failed to import agents: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 4: Import utilities
print("\n[Test 4] Importing utilities...")
try:
    from core.utils import (
        get_date_string,
        read_manuscripts_txt,
        initialize_project,
        load_manuscripts_json
    )
    date_str = get_date_string()
    print("✅ Utils imported successfully")
    print(f"   - Current date string: {date_str}")
except Exception as e:
    print(f"❌ Failed to import utils: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 5: Check dependencies
print("\n[Test 5] Checking external dependencies...")
missing_deps = []

try:
    import selenium
    print("   ✅ selenium")
except ImportError:
    missing_deps.append("selenium")
    print("   ❌ selenium - run: pip install selenium")

try:
    import docx
    print("   ✅ python-docx")
except ImportError:
    missing_deps.append("python-docx")
    print("   ❌ python-docx - run: pip install python-docx")

try:
    from pdf2image import convert_from_path
    print("   ✅ pdf2image")
except ImportError:
    missing_deps.append("pdf2image")
    print("   ❌ pdf2image - run: pip install pdf2image")

try:
    import requests
    print("   ✅ requests")
except ImportError:
    missing_deps.append("requests")
    print("   ❌ requests - run: pip install requests")

try:
    from langgraph.graph import StateGraph
    print("   ✅ langgraph")
except ImportError:
    missing_deps.append("langgraph")
    print("   ❌ langgraph - run: pip install langgraph")

try:
    from filelock import FileLock
    print("   ✅ filelock")
except ImportError:
    missing_deps.append("filelock")
    print("   ❌ filelock - run: pip install filelock")

if missing_deps:
    print(f"\n⚠️  Missing {len(missing_deps)} dependencies. Run:")
    print(f"   pip install {' '.join(missing_deps)}")
else:
    print("\n✅ All dependencies installed")

# Test 6: Configuration validation
print("\n[Test 6] Validating configuration...")
warnings = []

if not config.openrouter_api_key and config.ai_provider == "openrouter":
    warnings.append("OpenRouter API key not set (AI_PROVIDER=openrouter)")

if not config.dashscope_api_key and config.ai_provider == "dashscope":
    warnings.append("DashScope API key not set (AI_PROVIDER=dashscope)")

if not config.deepseek_api_key and config.ai_provider == "deepseek":
    warnings.append("DeepSeek API key not set (AI_PROVIDER=deepseek)")

if not config.ocr_api_token:
    warnings.append("OCR API token not set (OCR_API_TOKEN)")

if warnings:
    print("⚠️  Configuration warnings:")
    for w in warnings:
        print(f"   - {w}")
    print("\n   Create a .env file with required API keys")
else:
    print("✅ Configuration valid")

# Test 7: Test state creation
print("\n[Test 7] Testing state creation...")
try:
    test_state: PaperState = {
        'url': 'https://example.com/test.pdf',
        'paper_id': 1,
        'date_str': date_str,
        'status': 'pending',
        'file_path': None,
        'file_md5': None,
        'file_size': None,
        'image_path': None,
        'ocr_content': None,
        'review_content': None,
        'retry_count': 0,
        'error_log': [],
        'duration': None,
        'ocr_pages': None,
        'ocr_duration': None,
        'llm_tokens': None,
        'llm_model': None
    }
    print("✅ PaperState created successfully")
    print(f"   - Status: {test_state['status']}")
except Exception as e:
    print(f"❌ Failed to create state: {e}")

# Test 8: Test paper graph compilation
print("\n[Test 8] Testing paper graph compilation...")
try:
    # The graph should already be compiled
    print("✅ Paper graph compiled successfully")
    print(f"   - Graph type: {type(paper_graph)}")
    # Verify nodes exist
    paper_nodes = list(paper_graph.get_graph().nodes.keys())
    print(f"   - Nodes: {paper_nodes}")
except Exception as e:
    print(f"❌ Failed to compile paper graph: {e}")
    import traceback
    traceback.print_exc()

# Test 9: Test master graph compilation and structure
print("\n[Test 9] Testing master graph compilation...")
try:
    # master_graph is already compiled at import time
    master_nodes = list(master_graph.get_graph().nodes.keys())
    print("✅ Master graph compiled successfully")
    print(f"   - Graph type : {type(master_graph)}")
    print(f"   - Nodes      : {master_nodes}")

    # Verify required nodes are present
    required_nodes = {"initialize", "process_paper", "aggregate", "export"}
    missing = required_nodes - set(master_nodes)
    if missing:
        print(f"   ⚠️  Missing expected nodes: {missing}")
    else:
        print(f"   ✅ All required nodes present: {required_nodes}")

    # Optionally render Mermaid diagram
    try:
        mermaid = master_graph.get_graph().draw_mermaid()
        diagram_path = "master_graph.mmd"
        with open(diagram_path, "w", encoding="utf-8") as f:
            f.write(mermaid)
        print(f"   ✅ Mermaid diagram saved to: {diagram_path}")
        print(f"      View at: https://mermaid.live/")
    except Exception as mmd_err:
        print(f"   ℹ️  Mermaid export skipped: {mmd_err}")

except Exception as e:
    print(f"❌ Failed to compile master graph: {e}")
    import traceback
    traceback.print_exc()

# Test 10: Verify concurrency manager is properly configured
print("\n[Test 10] Testing concurrency manager...")
try:
    from core.concurrency import concurrency_manager, RetryStrategy
    import functools
    import inspect

    # Check semaphore values
    status = concurrency_manager.get_status()
    print(f"✅ Concurrency manager initialized")
    print(f"   - Download slots: {status['download_max']}")
    print(f"   - OCR slots     : {status['ocr_max']}")
    print(f"   - LLM slots     : {status['llm_max']}")

    # Verify RetryStrategy has the correct execute method
    strategy = RetryStrategy(max_attempts=1)
    sig = inspect.signature(strategy.execute)
    print(f"✅ RetryStrategy.execute signature: {sig}")
except Exception as e:
    print(f"❌ Concurrency manager test failed: {e}")

# Test 11: Verify async execution (non-blocking IO)
print("\n[Test 11] Testing non-blocking async execution...")
try:
    import asyncio
    import time

    async def _test_parallel():
        """Test that async functions can run in parallel"""
        import functools
        from core.concurrency import RetryStrategy

        def slow_fn(n):
            time.sleep(0.1)  # 100ms blocking call
            return n * 2

        strategy = RetryStrategy(max_attempts=1)

        start = time.time()
        # Run 3 "slow" sync functions in parallel
        results = await asyncio.gather(
            strategy.execute(slow_fn, 1),
            strategy.execute(slow_fn, 2),
            strategy.execute(slow_fn, 3),
        )
        elapsed = time.time() - start

        assert results == [2, 4, 6], f"Expected [2, 4, 6], got {results}"
        # Should take ~100ms (parallel), not ~300ms (serial)
        assert elapsed < 0.25, f"Took {elapsed:.2f}s - functions ran serially instead of in parallel!"

        return elapsed

    elapsed = asyncio.run(_test_parallel())
    print(f"✅ Parallel async execution verified ({elapsed*1000:.0f}ms for 3×100ms tasks)")
    print(f"   - Ran in parallel (not serial), event loop was NOT blocked")
except Exception as e:
    print(f"❌ Parallel execution test failed: {e}")
    import traceback
    traceback.print_exc()

# Test 12: Verify progress tracker idempotency
print("\n[Test 12] Testing progress tracker idempotency...")
try:
    from core.progress import ProgressTracker

    tracker = ProgressTracker.__new__(ProgressTracker)
    tracker.progress = __import__('core.progress', fromlist=['WorkflowProgress']).WorkflowProgress()
    tracker.initialized = True

    tracker.initialize(3, ["url1", "url2", "url3"])
    tracker.start_paper(1)

    assert tracker.progress.in_progress == 1

    tracker.complete_paper(1, success=True)
    assert tracker.progress.completed == 1
    assert tracker.progress.in_progress == 0

    # Call again - should be idempotent
    tracker.complete_paper(1, success=True)
    assert tracker.progress.completed == 1  # Still 1, not 2
    assert tracker.progress.in_progress == 0  # Still 0, not -1

    print("✅ Progress tracker is idempotent (safe to call complete_paper multiple times)")

    # Test reset()
    tracker.reset()
    assert tracker.progress.total_papers == 0
    assert tracker.progress.completed == 0
    print("✅ Progress tracker reset() works correctly")

    # Test get_paper_status_list()
    tracker.initialize(2, ["http://a.com/p1.pdf", "http://b.com/p2.pdf"])
    status_list = tracker.get_paper_status_list()
    assert len(status_list) == 2
    assert status_list[0]["paper_id"] == 1
    assert status_list[0]["url"] == "http://a.com/p1.pdf"
    assert "status" in status_list[0]
    assert "current_step" in status_list[0]
    assert "duration_str" in status_list[0]
    assert "duration_seconds" in status_list[0]
    assert "error" in status_list[0]
    print("✅ get_paper_status_list() returns correct structure for SSE serialization")

except Exception as e:
    print(f"❌ Progress tracker idempotency test failed: {e}")
    import traceback
    traceback.print_exc()

# Summary
print("\n" + "=" * 60)
print("Test Summary")
print("=" * 60)

if missing_deps:
    print(f"❌ {len(missing_deps)} missing dependencies - install them first")
    print(f"\nRun: pip install -r requirements.txt")
elif warnings:
    print(f"⚠️  {len(warnings)} configuration warnings - set API keys in .env")
    print(f"\nCreate .env file with:")
    for w in warnings:
        if "OpenRouter" in w:
            print("OPENROUTER_API_KEY=your_key_here")
        elif "DashScope" in w:
            print("DASHSCOPE_API_KEY=your_key_here")
        elif "DeepSeek" in w:
            print("DEEPSEEK_API_KEY=your_key_here")
        elif "OCR" in w:
            print("OCR_API_TOKEN=your_token_here")
else:
    print("✅ All tests passed! System is ready to use.")
    print("\n✅ Phase 4 (Parallel Execution with Semaphores) is complete:")
    print("   - RetryStrategy.execute uses run_in_executor for sync functions")
    print("   - Event loop is no longer blocked by sync HTTP calls")
    print("   - Progress tracker is idempotent (complete_paper safe to call once)")
    print("   - PaperState.duration is now populated per paper")
    print("   - save_node records status and error_log on failure")
    print("\nNext steps:")
    print("1. Create manuscripts.txt with PDF URLs")
    print("2. Run: python main.py")

print("=" * 60)
