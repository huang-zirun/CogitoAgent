# Cogito - 自动化审稿系统

Cogito: Rescue weary grad students from the purgatory of peer review.

## 功能说明

本系统实现了自动化审稿流程，包含以下5个主要功能：

1. **初始化项目结构**：读取`manuscripts.txt`文件，创建JSON配置文件、日期文件夹和docx文件
2. **自动下载PDF**：模拟浏览器访问审稿链接，自动下载PDF文件，计算MD5码，支持重试机制
3. **提取PDF首页**：将所有PDF的第一页转换为PNG图片
4. **生成审稿意见**：使用PaddleOCR-VL提取PDF文本，通过AI API（支持OpenRouter/阿里百炼/深度求索）生成审稿意见
5. **生成Word文档**：将审稿结果格式化插入到docx文件中

## 安装依赖

```bash
pip install -r requirements.txt
```

**注意**：
- 需要安装Chrome浏览器（用于Selenium）
- 需要安装poppler（用于pdf2image），Windows用户可以从 [这里](https://github.com/oschwartz10612/poppler-windows/releases) 下载
- 需要设置环境变量或创建 `.env` 文件来配置API密钥

## 使用方法

1. **准备审稿链接**：
   - 创建或编辑 `manuscripts.txt` 文件
   - 每行输入一个审稿链接

2. **配置API密钥**：

   ### 方法1：使用环境变量
   ```bash
   # Windows PowerShell
   $env:AI_PROVIDER="openrouter"  # 可选: openrouter, dashscope, deepseek
   $env:OPENROUTER_API_KEY="your_openrouter_api_key"
   # 或使用阿里百炼
   # $env:AI_PROVIDER="dashscope"
   # $env:DASHSCOPE_API_KEY="your_dashscope_api_key"
   # 或使用深度求索
   # $env:AI_PROVIDER="deepseek"
   # $env:DEEPSEEK_API_KEY="your_deepseek_api_key"
   
   # Linux/Mac
   export AI_PROVIDER="openrouter"
   export OPENROUTER_API_KEY="your_openrouter_api_key"
   ```

   ### 方法2：创建 .env 文件
   在项目根目录创建 `.env` 文件，内容如下：
   ```
   # 选择AI提供商
   AI_PROVIDER=openrouter
   
   # OpenRouter配置
   OPENROUTER_API_KEY=your_openrouter_api_key
   
   # 或阿里百炼配置
   # AI_PROVIDER=dashscope
   # DASHSCOPE_API_KEY=your_dashscope_api_key
   
   # 或深度求索配置
   # AI_PROVIDER=deepseek
   # DEEPSEEK_API_KEY=your_deepseek_api_key
   
   # 可选：OCR配置（如果需要自定义）
   # OCR_API_URL=your_ocr_api_url
   # OCR_API_TOKEN=your_ocr_api_token
   ```

3. **运行主程序**：
   ```bash
   python main.py
   ```

## 配置文件

可以在 `config.py` 中修改以下配置：

### 核心配置
- `DATE_FORMAT`: 日期格式（默认"%y%m%d"）
- `DOWNLOAD_TIMEOUT`: 下载超时时间（秒）
- `MAX_RETRIES`: 最大重试次数（默认3次）
- `RETRY_DELAY`: 重试延迟（秒）
- `HEADLESS`: 是否使用无头浏览器模式

### AI提供商配置
支持三种AI提供商：
- **OpenRouter**: 默认使用
  - `OPENROUTER_MODEL`: AI模型（默认openai/gpt-4-turbo-preview）
- **阿里百炼 (DashScope)**:
  - `DASHSCOPE_MODEL`: 可选模型 (qwen-turbo, qwen-plus, qwen-max)
- **深度求索 (DeepSeek)**:
  - `DEEPSEEK_MODEL`: 可选模型 (deepseek-chat, deepseek-reasoner)

### OCR配置
- `OCR_LANG`: OCR识别语言（默认"en"）
- `OCR_API_URL`: PaddleOCR API地址
- `OCR_API_TOKEN`: PaddleOCR API令牌

### 日志配置
- `LOG_LEVEL`: 日志级别（默认"INFO"）
- `LOG_DIR_NAME`: 日志目录名

### 审稿提示词
- `SYSTEM_PROMPT`: 系统提示词，定义审稿风格
- `USER_PROMPT_TEMPLATE`: 用户提示词模板，定义审稿格式

## 输出文件

- `manuscripts.json`: 存储所有审稿信息和元数据
- `yymmdd/`: 日期文件夹，包含下载的PDF和PNG文件
- `yymmdd.docx`: 最终生成的审稿文档

## 注意事项

- 确保网络连接正常，能够访问审稿链接
- 下载大文件时可能需要较长时间
- OCR处理可能需要一些时间，请耐心等待
- 确保有足够的磁盘空间存储PDF和图片文件
