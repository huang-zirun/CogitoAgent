"""
Main entry point for Cogito Agent System (CLI).
"""

import asyncio
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent))

from agents import run_workflow
from core.config import config
from core.utils import get_date_string


async def main() -> int:
    """Main workflow using the master graph."""
    print("=" * 60)
    print("Cogito Agent System - Automated Peer Review")
    print("Powered by LangGraph Multi-Agent Architecture")
    print("=" * 60)

    date_str = get_date_string()
    print(f"\nWorkflow Date: {date_str}")
    print(f"AI Provider: {config.ai_provider}")
    print(f"Max Concurrent Downloads: {config.max_concurrent_downloads}")
    print(f"Max Concurrent OCR: {config.max_concurrent_ocr}")
    print(f"Max Concurrent LLM: {config.max_concurrent_llm}")

    print("\n" + "=" * 60)
    print("Starting Master Workflow Graph...")
    print("=" * 60)

    try:
        result = await run_workflow(date_str)

        print("\n" + "=" * 60)
        print("Workflow Complete!")
        print("=" * 60)

        print(f"\nStatus: {result['status']}")
        print(f"Total Papers: {result['total_count']}")
        print(f"Completed: {result['completed_count']}")
        print(f"Failed: {result['failed_count']}")

        if result.get("errors"):
            print("\nErrors encountered:")
            for error in result["errors"]:
                print(f"   - {error}")

        print(f"\nOutput Location: {date_str}/")
        print("   - manuscripts.json: Batch metadata and reviews")
        print(f"   - {date_str}.docx: Final review document")
        print("   - *.pdf: Batch PDF files")
        print("   - *.png: First page images")

        print("\n" + "=" * 60)
        return 0 if result["status"] == "completed" else 1

    except KeyboardInterrupt:
        print("\n\nWorkflow interrupted by user")
        return 130

    except Exception as exc:
        print(f"\n\nFatal Error: {exc}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
