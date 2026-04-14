# Cogito Agent System

<p align="center">
  <img src="https://img.shields.io/badge/version-2.0.0-blue" alt="Version 2.0.0">
  <img src="https://img.shields.io/badge/python-3.9%2B-brightgreen" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/LangGraph-0.2%2B-orange" alt="LangGraph">
  <img src="https://img.shields.io/badge/FastAPI-0.104%2B-green" alt="FastAPI">
  <img src="https://img.shields.io/badge/license-MIT-yellow" alt="MIT License">
</p>

> **Cogito, ergo sum** — *Rescue weary grad students from the purgatory of peer review.*

基于 **LangGraph** 的自动化同行评审系统，支持 URL 论文链接和本地 PDF 两种输入源，具备并行处理、失败重试、批次恢复以及 Web 实时监控能力。

---

## ✨ 核心特性

| 特性 | 描述 |
|------|------|
| 🤖 **AI 驱动** | 基于 LangGraph 多智能体架构，支持 OpenRouter、DashScope、DeepSeek 多模型 |
| 📄 **双输入源** | 同时支持 URL 下载和本地 PDF 文件 |
| ⚡ **并行处理** | 下载、OCR、LLM 三类资源独立限流，最大化吞吐量 |
| 🔄 **批次恢复** | 支持中断后从 `manuscripts.json` 继续处理 |
| 🌐 **Web 仪表盘** | FastAPI + SSE 实时推送进度、并发占用、活动日志 |
| 📊 **智能导出** | 自动生成结构化 Word 文档，含评审意见和原文链接 |

---

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────────────────────┐
│                      Cogito Agent System                        │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │   agents/   │  │   core/     │  │  services/  │             │
│  │  LangGraph  │  │ Config/State│  │  Business   │             │
│  │  Workflows  │  │ Concurrency │  │   Logic     │             │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘             │
│         └─────────────────┴─────────────────┘                   │
│                           │                                     │
│                    ┌──────┴──────┐                              │
│                    │   web/      │                              │
│                    │ FastAPI/SSE │                              │
│                    └─────────────┘                              │
└─────────────────────────────────────────────────────────────────┘
```

### 主工作流 (Master Graph)

```text
START
  ↓
initialize          ← 读取输入源，创建/恢复批次状态
  ↓ (conditional edge: dispatch_papers)
process_paper × N   ← 每篇论文并行执行 paper_graph
  ↓ (fan-in via operator.add)
aggregate           ← 汇总完成/失败统计
  ↓ (conditional edge: route_after_aggregate)
export              ← 生成 Word 文档
  ↓
END
```

### 单篇论文处理 (Paper Graph)

```text
acquire → convert → ocr → review
  ↓         ↓        ↓       ↓
下载PDF   转PNG    文字识别  AI评审
```

---

## 📁 项目结构

```text
.
├── agents/              # LangGraph 工作流定义
│   ├── master_graph.py  # 主编排图 (Map-Reduce)
│   ├── master_nodes.py  # 主节点实现
│   ├── paper_graph.py   # 单篇论文处理图
│   └── nodes.py         # 论文处理节点
├── core/                # 核心基础设施
│   ├── config.py        # Pydantic 配置管理
│   ├── state.py         # 状态模型定义
│   ├── concurrency.py   # 并发限流控制
│   └── progress.py      # 进度跟踪
├── services/            # 业务服务层
│   ├── input_service.py     # 输入收集
│   ├── download_service.py  # PDF 下载
│   ├── ocr_service.py       # OCR 文字识别
│   ├── llm_service.py       # AI 评审生成
│   └── export_service.py    # Word 导出
├── web/                 # Web 接口
│   ├── api.py           # FastAPI 路由
│   └── templates/       # 仪表盘模板
├── tests/               # pytest 测试套件
├── legacy/              # 历史版本归档
├── main.py              # CLI 入口
├── server.py            # Web 服务器入口
├── manuscripts.txt      # URL 输入列表
└── manuscripts/         # 本地 PDF 目录
```

---

## 🚀 快速开始

### 环境要求

- Python 3.9+
- Chrome 浏览器 (用于 Selenium 下载)
- Poppler (用于 `pdf2image`，[Windows 下载](https://github.com/oschwartz10612/poppler-windows/releases))

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置环境变量

复制 `.env.example` 为 `.env` 并填写：

```env
# AI 提供商 (openrouter / dashscope / deepseek)
AI_PROVIDER=openrouter
OPENROUTER_API_KEY=your_key_here

# OCR 服务
OCR_API_URL=your_ocr_url
OCR_API_TOKEN=your_token
```

### CLI 运行

```bash
python main.py
```

### Web 仪表盘

```bash
python server.py
```

访问 http://localhost:9999

---

## 📥 输入方式

### 支持的输入模式

| 模式 | 行为 |
|------|------|
| `auto` | 优先使用本地 PDF，否则读取 URL 列表 (默认) |
| `txt` | 仅读取 `manuscripts.txt` |
| `folder` | 仅读取 `manuscripts/` 目录 |
| `mixed` | 同时合并 URL 和本地 PDF |

### manuscripts.txt 格式

```text
https://example.com/paper1.pdf
https://example.com/paper2.pdf
```

---

## 📊 Web API

| 端点 | 方法 | 描述 |
|------|------|------|
| `/api/health` | GET | 健康检查 |
| `/api/config` | GET | 运行配置 |
| `/api/manuscripts` | GET | 输入预览 |
| `/api/workflow/start` | POST | 启动工作流 |
| `/api/workflow/status` | GET | 查看状态 |
| `/api/workflow/stop` | POST | 停止工作流 |
| `/api/events` | GET | SSE 实时事件流 |
| `/api/output` | GET | 输出信息 |

### 启动工作流示例

```bash
curl -X POST http://localhost:9999/api/workflow/start \
  -H "Content-Type: application/json" \
  -d '{
    "date_str": "260414",
    "input_mode": "mixed",
    "refresh_inputs": true
  }'
```

---

## 📦 批次输出

每次运行生成日期目录 `YYMMDD/`：

```text
YYMMDD/
├── manuscripts.json     # 批次状态 (可恢复)
├── YYMMDD.docx         # 评审结果文档
├── *.pdf               # 论文 PDF 文件
└── *.png               # 首页截图
```

---

## 🧪 测试

```bash
# 运行全部测试
python -m pytest tests -v

# 运行特定测试
python -m pytest tests/test_workflow.py -v
```

---

## ⚙️ 配置选项

关键配置位于 `core/config.py`：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `max_concurrent_downloads` | 3 | 最大并发下载数 |
| `max_concurrent_ocr` | 2 | 最大并发 OCR 数 |
| `max_concurrent_llm` | 5 | 最大并发 LLM 数 |
| `max_retries` | 3 | 失败重试次数 |
| `ocr_timeout` | 300 | OCR 超时(秒) |
| `headless` | True | 浏览器无头模式 |

---

## 🛠️ 技术栈

- **Agent Framework**: LangGraph / LangChain
- **Web Framework**: FastAPI / Uvicorn / SSE
- **Browser Automation**: Selenium / webdriver-manager
- **PDF Processing**: PyPDF2 / pdf2image / Pillow
- **Document**: python-docx
- **Config**: Pydantic Settings / python-dotenv
- **Testing**: pytest / pytest-asyncio

---

## 📄 许可证

本项目采用 [MIT License](LICENSE) 开源协议。

---

<p align="center">
  Made with ❤️ for weary grad students
</p>
