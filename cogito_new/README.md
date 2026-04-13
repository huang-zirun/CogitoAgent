# Cogito Agent System

LangGraph-based automated peer review system with parallel processing, smart error recovery, and real-time monitoring.

## Features

🚀 **Parallel Processing** - Process multiple papers simultaneously
🔄 **Smart Retry** - Automatic retry with exponential backoff
🎯 **Modular Architecture** - Easy to extend with new AI providers
📊 **Real-time Monitoring** - Track progress via Web UI with live SSE dashboard
✅ **Fully Tested** - 151-test suite covering core, API, and workflow layers

## Quick Start

### Method 1: Command Line Interface (CLI)

```bash
cd cogito_new
pip install -r requirements.txt
```

**Note**: You also need:
- Chrome browser (for Selenium)
- Poppler (for pdf2image): [Download for Windows](https://github.com/oschwartz10612/poppler-windows/releases)

### Method 2: Web Dashboard (Recommended) 🌟

```bash
cd cogito_new
pip install -r requirements.txt
python server.py
```

Then open your browser to: **http://localhost:8000**

The web dashboard provides:
- 📊 Real-time progress tracking
- 📈 Live statistics and completion rates
- 🔄 Visual status updates for each paper
- ⏱️ Elapsed time and ETA estimates
- 🎯 Start/stop workflow controls

### 2. Configure API Keys

Create `.env` file in project root:

```env
# AI Provider (choose one)
AI_PROVIDER=openrouter

# OpenRouter
OPENROUTER_API_KEY=your_openrouter_api_key

# OR Alibaba DashScope
# AI_PROVIDER=dashscope
# DASHSCOPE_API_KEY=your_dashscope_api_key

# OR DeepSeek
# AI_PROVIDER=deepseek
# DEEPSEEK_API_KEY=your_deepseek_api_key

# OCR API
OCR_API_URL=your_paddleocr_api_url
OCR_API_TOKEN=your_ocr_api_token
```

### 3. Prepare Manuscript Links

Create `manuscripts.txt` in parent directory with one URL per line:

```
https://example.com/paper1.pdf
https://example.com/paper2.pdf
```

### 4. Run

```bash
python main.py
```

## Architecture

### Core Components

- **`core/`** - Configuration and state definitions
  - `config.py` - Pydantic-based settings
  - `state.py` - TypedDict state schemas

- **`services/`** - Business logic (pure functions)
  - `download_service.py` - Selenium PDF downloader
  - `ocr_service.py` - PaddleOCR text extraction
  - `llm_service.py` - AI review generation
  - `export_service.py` - DOCX document generation

- **`agents/`** - LangGraph workflow definitions
  - `nodes.py` - Node functions (download, OCR, review, etc.)
  - `paper_graph.py` - Single paper processing graph

### Workflow

```
START
  ↓
Initialize Project (create folders, JSON)
  ↓
Process Papers in Parallel (LangGraph)
  ├─ Paper 1: Download → Convert → OCR → Review → Save
  ├─ Paper 2: Download → Convert → OCR → Review → Save
  └─ Paper N: Download → Convert → OCR → Review → Save
  ↓
Generate DOCX Report
  ↓
END
```

## Configuration

Edit `core/config.py` to customize:

- **Concurrency Limits**: `max_concurrent_downloads`, `max_concurrent_ocr`, `max_concurrent_llm`
- **Retry Settings**: `max_retries`, `retry_delay`
- **Timeouts**: `download_timeout`, `ocr_timeout`
- **Browser Mode**: `headless` (True/False)

## Output Structure

```
YYMMDD/
├── manuscripts.json       # Metadata and reviews
├── YYMMDD.docx           # Final Word document
├── paper1.pdf
├── paper1.png
├── paper2.pdf
├── paper2.png
└── ...
```

## Development Roadmap

- [x] Phase 1: Project setup and service layer
- [x] Phase 2: LangGraph nodes and paper subgraph
- [x] Phase 3: Master orchestration graph
- [x] Phase 4: Parallel execution with semaphores
- [x] Phase 5: FastAPI web UI with SSE monitoring
- [x] Phase 6: Testing and documentation

## Differences from Original

| Feature | Original | Agent System |
|---------|----------|--------------|
| Architecture | Sequential scripts | LangGraph state machines |
| Parallelism | None | Async parallel processing |
| Error Recovery | Download only | All nodes with retry |
| State Management | JSON files | LangGraph checkpointing |
| Monitoring | Console logs | Web UI with SSE (live) |
| Extensibility | Hardcoded | Plugin-based services |
| Test Coverage | None | 151 automated tests |

## Running the Tests

```bash
cd cogito_new
python -m pytest tests/ -v
```

The test suite covers three layers:

| File | Tests | Coverage |
|------|-------|----------|
| `tests/test_core.py` | 51 | `AppConfig`, `PromptConfig`, `ConcurrencyManager`, `RetryStrategy`, `ProgressTracker`, `PaperProgress` |
| `tests/test_api.py` | 46 | All FastAPI endpoints: health, config, status, manuscripts, output, workflow control, SSE route |
| `tests/test_workflow.py` | 54 | Graph compilation, state schemas, utility functions, `initialize_node`, routing functions, `aggregate_node` |

Key things verified by the test suite:

- **Parallel execution**: Three 100 ms blocking calls complete in ~100 ms total (not ~300 ms), proving `RetryStrategy.execute` offloads sync IO to the thread pool and does not block the asyncio event loop.
- **Idempotency**: `complete_paper()` called twice never double-counts completed/failed totals or drives `in_progress` negative.
- **Path resolution**: `read_manuscripts_txt()` falls back to the parent directory when `manuscripts.txt` is absent from the CWD, so running `python server.py` from inside `cogito_new/` automatically finds `Cogito/manuscripts.txt`.
- **API contract**: Every REST endpoint returns the documented JSON shape and correct HTTP status codes, including 400 errors for invalid requests.
- **Graph structure**: Both `paper_graph` and `master_graph` compile successfully and contain all required nodes.
- **Routing logic**: All conditional-edge routing functions return the correct next-node names for every possible `PaperState` / `WorkflowState` status.

## End-to-End Workflow

### CLI mode

```bash
# From the Cogito/ parent directory:
python cogito_new/main.py

# Or from inside cogito_new/:
cd cogito_new
python main.py
```

### Web Dashboard (recommended)

```bash
# From inside cogito_new/:
cd cogito_new
python server.py
# Open http://localhost:8000 and click ▶ Start Workflow
```

`manuscripts.txt` is looked up in this order:
1. Current working directory (`cogito_new/manuscripts.txt`)
2. Parent directory (`Cogito/manuscripts.txt`) ← typical location

## Troubleshooting

**Import errors**: Run `python server.py` or `python main.py` from inside `cogito_new/`. Both entry points add the package root to `sys.path` automatically.

**Selenium errors**: Install Chrome and check `chromedriver` is accessible

**manuscripts.txt not found**: Place the file either in `cogito_new/` (CWD) or in the parent `Cogito/` directory. The system checks both locations automatically.

**OCR timeout**: Increase `ocr_timeout` in `core/config.py`

**API rate limits**: Reduce concurrency limits in config

## License

Same as original Cogito project
