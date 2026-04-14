# Cogito Agent System

> Cogito: Rescue weary grad students from the purgatory of peer review.

基于 LangGraph 的自动化同行评审系统，支持 URL 论文链接和本地 PDF 两种输入源，具备并行处理、失败重试、批次恢复以及 Web 实时监控能力。

重构后的应用直接位于仓库根目录。重构前的脚本版本已归档到 `legacy/cogito_legacy_2026-04-14/`。

## 项目概览

Cogito 会围绕单日批次目录 `YYMMDD/` 运行完整流程：

1. 收集输入源
2. 初始化或恢复 `manuscripts.json`
3. 并行处理每篇论文
4. 下载或复用 PDF
5. 转首图、OCR、生成评审意见
6. 导出最终 `.docx`

系统默认把 `manuscripts.json` 作为批次状态源，而不是把 `manuscripts.txt` 或 Word 文档当作唯一真相来源。这意味着同一天的批次可以重复运行，并尽量复用已经完成的阶段结果。

## 当前能力

- 并行处理多篇论文，按下载、OCR、LLM 三类资源分别限流
- 支持四种输入模式：`auto`、`txt`、`folder`、`mixed`
- 默认优先使用 `manuscripts/` 中的本地 PDF，避免旧的 `manuscripts.txt` 污染当天批次
- 同日批次可恢复：存在 `YYMMDD/manuscripts.json` 时，默认直接从批次状态继续
- 本地 PDF 会复制到当天批次目录，后续处理只依赖批次副本
- Web 仪表盘支持实时进度、并发占用、活动日志、SSE 推送
- FastAPI 提供健康检查、配置、输入预览、工作流控制和输出信息接口

## 项目结构

```text
.
├── agents/          # LangGraph 工作流与节点
├── core/            # 配置、状态定义、并发与进度跟踪
├── services/        # 下载、OCR、LLM、导出、输入收集
├── web/             # FastAPI API 与仪表盘模板
├── tests/           # pytest 测试
├── legacy/          # 归档的旧版本实现
├── main.py          # CLI 入口
├── server.py        # Web 入口
├── manuscripts.txt  # URL 输入
└── manuscripts/     # 本地 PDF 输入
```

## 环境准备

### 1. 安装 Python 依赖

```bash
pip install -r requirements.txt
```

### 2. 安装系统依赖

- Chrome 浏览器，用于 Selenium 下载 PDF
- Poppler，用于 `pdf2image`
  Windows 可参考：https://github.com/oschwartz10612/poppler-windows/releases

### 3. 配置环境变量

可直接参考 `.env.example` 创建 `.env`：

```env
AI_PROVIDER=openrouter

OPENROUTER_API_KEY=your_openrouter_api_key_here

# 或使用 DashScope / DeepSeek
# DASHSCOPE_API_KEY=your_dashscope_api_key_here
# DEEPSEEK_API_KEY=your_deepseek_api_key_here

OCR_API_URL=your_ocr_api_url
OCR_API_TOKEN=your_ocr_api_token
```

关键配置位于 `core/config.py`：

- 并发限制：`max_concurrent_downloads`、`max_concurrent_ocr`、`max_concurrent_llm`
- 重试设置：`max_retries`、`retry_delay`
- 浏览器模式：`headless`
- OCR 超时：`ocr_timeout`

## 输入方式

Cogito 同时支持 URL 和本地 PDF：

- `manuscripts.txt`：每行一个 PDF 链接
- `manuscripts/`：放置本地 PDF 文件

示例 `manuscripts.txt`：

```text
https://example.com/paper-a.pdf
https://example.com/paper-b.pdf
```

### 输入模式

| 模式 | 行为 |
| --- | --- |
| `auto` | 如果 `manuscripts/` 中存在 PDF，则只处理本地 PDF；否则读取 `manuscripts.txt` |
| `txt` | 只读取 `manuscripts.txt` |
| `folder` | 只读取 `manuscripts/` |
| `mixed` | 同时合并 URL 和本地 PDF |

### 查找顺序

未显式指定路径时，系统会按以下顺序查找输入：

1. 当前工作目录下的 `manuscripts.txt` / `manuscripts/`
2. 父目录下的 `manuscripts.txt` / `manuscripts/`（兼容旧目录结构）

## 运行方式

### CLI

```bash
python main.py
```

CLI 会使用当天日期创建或复用批次目录，例如 `260414/`。

### Web 仪表盘

```bash
python server.py
```

默认地址：

- 仪表盘：`http://localhost:8000/`
- OpenAPI 文档：`http://localhost:8000/docs`

也可以通过环境变量覆盖监听地址：

```bash
$env:COGITO_HOST="0.0.0.0"
$env:COGITO_PORT="8000"
python server.py
```

## REST API

主要接口位于 `web/api.py`：

- `GET /api/health`：健康检查
- `GET /api/config`：当前运行配置的安全子集
- `GET /api/manuscripts`：当前可发现输入的预览
- `POST /api/workflow/start`：启动工作流
- `GET /api/workflow/status`：查看当前进度
- `POST /api/workflow/stop`：停止当前工作流
- `GET /api/events`：SSE 实时事件流
- `GET /api/output`：最近一次批次的输出信息

启动工作流请求体支持以下字段：

```json
{
  "date_str": "260414",
  "input_mode": "mixed",
  "refresh_inputs": true
}
```

字段说明：

- `date_str`：批次日期，省略时使用当天日期
- `input_mode`：`auto` / `txt` / `folder` / `mixed`
- `refresh_inputs`：
  - `false`：若当天批次已存在，则直接复用 `manuscripts.json`
  - `true`：重新扫描输入源，并把新增论文合并到现有批次

## 批次状态与输出

每次运行会围绕一个日期目录工作：

```text
YYMMDD/
├── manuscripts.json
├── YYMMDD.docx
├── *.pdf
└── *.png
```

### `manuscripts.json`

当前使用 `schema_version: 2`，核心字段定义在 `core/state.py` 的 `PaperRecord` 中：

- `id`
- `source_type`
- `source`
- `display_name`
- `filename`
- `file_path`
- `png_filename`
- `review`
- `status`
- `error_log`

### 导出规则

- URL 输入：Word 中显示编号标题和超链接，若已知文件名则附加 `文档名：xxx.pdf`
- 本地 PDF：Word 中仅显示编号标题和文件名，不写本地绝对路径
- 导出始终从 `manuscripts.json` 重建，不向旧文档追加内容

## 工作流架构

核心组件：

- `core/`：配置、状态模型、并发控制、进度跟踪
- `services/`：输入收集、下载、OCR、LLM 评审、DOCX 导出
- `agents/`：`paper_graph` 与 `master_graph` 两层 LangGraph 工作流
- `web/`：FastAPI API 与前端仪表盘

主流程：

```text
START
  ↓
initialize
  ↓
dispatch_papers
  ↓
process_paper × N
  ↓
aggregate
  ↓
export
  ↓
END
```

单篇论文处理会按状态尽量跳过已完成阶段，例如：

- 已有本地 PDF 或已下载 PDF，则跳过获取阶段
- 已有 PNG，则跳过转换
- 已有评审内容，则跳过 OCR / LLM

## 测试

运行测试：

```bash
python -m pytest tests -v
```

测试覆盖的重点包括：

- 配置与重试策略
- 并发限流与进度追踪
- 输入模式与批次恢复逻辑
- FastAPI API 契约
- LangGraph 工作流编译与聚合逻辑
- URL / 本地 PDF 两类导出行为

如果运行测试时出现 `ModuleNotFoundError: No module named 'docx'`，说明当前 Python 环境尚未正确安装 `requirements.txt` 中的 `python-docx` 依赖。

## 常见问题

### 找不到输入文件

- 确认从仓库根目录运行 `python main.py` 或 `python server.py`
- 确认 `manuscripts.txt` 或 `manuscripts/` 位于当前目录，或位于父目录兼容位置

### Selenium / 下载失败

- 确认本机已安装 Chrome
- 检查网络环境和 PDF 链接可访问性
- 如不需要在线下载，可直接改用 `manuscripts/` 本地 PDF 模式

### OCR 超时

- 调高 `core/config.py` 中的 `ocr_timeout`
- 检查 OCR 服务地址和 Token 是否有效

### API 启动了但无法开始任务

- `POST /api/workflow/start` 会先校验是否存在可处理输入或已有批次
- 若当天目录已有旧批次，但你希望重新扫描输入，请把 `refresh_inputs` 设为 `true`

## 技术栈

- LangGraph / LangChain
- FastAPI / Uvicorn / SSE
- Selenium / webdriver-manager
- PyPDF2 / pdf2image / Pillow
- python-docx
- Pydantic Settings / python-dotenv
- pytest / pytest-asyncio

## 许可证

与原始 Cogito 项目保持一致。
