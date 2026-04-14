"""
Main entry point for Cogito Agent System (CLI)
Uses Master Graph for orchestrating the entire workflow

Can be run from either:
  python main.py
  python -m main
"""

import asyncio
import sys
from pathlib import Path

# Keep console output readable on Windows shells that still default to GBK.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Ensure the repository root is on sys.path so imports of core/, agents/,
# services/ and utils work regardless of the launch directory.
sys.path.insert(0, str(Path(__file__).parent))

from agents import run_workflow
from core.config import config

from utils import get_date_string


async def main():
    """Main workflow using Master Graph"""
    print("=" * 60)
    print("Cogito Agent System - Automated Peer Review")
    print("Powered by LangGraph Multi-Agent Architecture")
    print("=" * 60)

    # Get current date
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
        # Run the master workflow
        result = await run_workflow(date_str)

        # Display final results
        print("\n" + "=" * 60)
        print("Workflow Complete!")
        print("=" * 60)

        print(f"\nStatus: {result['status']}")
        print(f"Total Papers: {result['total_count']}")
        print(f"✅ Completed: {result['completed_count']}")
        print(f"❌ Failed: {result['failed_count']}")

        if result.get("errors"):
            print(f"\n⚠️  Errors encountered:")
            for error in result["errors"]:
                print(f"   - {error}")

        # Show output location
        print(f"\n📁 Output Location: {date_str}/")
        print(f"   - manuscripts.json: Batch metadata and reviews")
        print(f"   - {date_str}.docx: Final review document")
        print(f"   - *.pdf: Batch PDF files")
        print(f"   - *.png: First page images")

        print("\n" + "=" * 60)

        # Return exit code based on success
        if result["status"] == "completed":
            return 0
        else:
            return 1

    except KeyboardInterrupt:
        print("\n\n⚠️  Workflow interrupted by user")
        return 130

    except Exception as e:
        print(f"\n\n❌ Fatal Error: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
