"""
Server entry point for Cogito Agent System Web UI.
"""

import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent))

import uvicorn

from core.config import config
from web.api import app

_W = 64


def _line(text: str = "", fill: str = " ") -> str:
    inner = f"  {text}"
    return f"|{inner:{fill}<{_W - 2}}|"


def _sep(char: str = "-") -> str:
    return f"+{char * (_W - 2)}+"


def _print_banner(host: str, port: int) -> None:
    model_map = {
        "openrouter": config.openrouter_model,
        "dashscope": config.dashscope_model,
        "deepseek": config.deepseek_model,
    }
    model = model_map.get(config.ai_provider, "unknown")
    base_url = f"http://{host}:{port}"

    lines = [
        "",
        _sep("="),
        _line(),
        _line("Cogito Agent System - v2.0.0"),
        _line("Automated Peer Review / LangGraph Multi-Agent"),
        _line(),
        _sep(),
        _line(),
        _line("FastAPI + SSE real-time dashboard ready"),
        _line(),
        _sep(),
        _line(),
        _line(f"Dashboard: {base_url}/"),
        _line(f"API docs : {base_url}/docs"),
        _line(f"Health   : {base_url}/api/health"),
        _line(),
        _sep(),
        _line(),
        _line("REST endpoints:"),
        _line(f"POST {base_url}/api/workflow/start"),
        _line(f"POST {base_url}/api/workflow/stop"),
        _line(f"GET  {base_url}/api/workflow/status"),
        _line(f"GET  {base_url}/api/events (SSE stream)"),
        _line(f"GET  {base_url}/api/manuscripts"),
        _line(f"GET  {base_url}/api/config"),
        _line(f"GET  {base_url}/api/output"),
        _line(),
        _sep(),
        _line(),
        _line(f"AI provider : {config.ai_provider} ({model})"),
        _line(
            f"Concurrency : {config.max_concurrent_downloads} downloads / "
            f"{config.max_concurrent_ocr} OCR / {config.max_concurrent_llm} LLM"
        ),
        _line(),
        _sep(),
        _line(),
        _line("Tip: use manuscripts.txt or manuscripts/*.pdf"),
        _line("Then open the dashboard and start the workflow."),
        _line(),
        _sep("="),
        "",
    ]

    for line in lines:
        print(line)


def main(host: str = "127.0.0.1", port: int = 9999) -> None:
    """Start the Cogito web server."""
    _print_banner(host, port)
    uvicorn.run(app, host=host, port=port, log_level="info", access_log=True)


if __name__ == "__main__":
    _host = os.environ.get("COGITO_HOST", "127.0.0.1")
    _port = int(os.environ.get("COGITO_PORT", "9999"))
    main(host=_host, port=_port)
