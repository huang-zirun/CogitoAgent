# Cogito - 自动化审稿系统

Cogito: Rescue weary grad students from the purgatory of peer review.

## 功能说明

本系统实现了自动化审稿流程，包含以下5个主要功能：

1. **初始化项目结构**：读取`manuscripts.txt`文件，创建JSON配置文件、日期文件夹和docx文件
2. **自动下载PDF**：模拟浏览器访问审稿链接，自动下载PDF文件，计算MD5码，支持重试机制
3. **提取PDF首页**：将所有PDF的第一页转换为PNG图片
4. **生成审稿意见**：使用PaddleOCR-VL提取PDF文本，通过OpenRouter API调用OpenAI模型生成审稿意见
5. **生成Word文档**：将审稿结果格式化插入到docx文件中

## 安装依赖

```bash
pip install -r requirements.txt
```

**注意**：
- 需要安装Chrome浏览器（用于Selenium）
- 需要安装poppler（用于pdf2image），Windows用户可以从 [这里](https://github.com/oschwartz10612/poppler-windows/releases) 下载
- 需要设置环境变量 `OPENROUTER_API_KEY` 用于调用OpenRouter API

## 使用方法

1. **准备审稿链接**：
   - 创建或编辑 `manuscripts.txt` 文件
   - 每行输入一个审稿链接

2. **设置API密钥**：
   ```bash
   # Windows PowerShell
   $env:OPENROUTER_API_KEY="your_api_key_here"
   
   # Linux/Mac
   export OPENROUTER_API_KEY="your_api_key_here"
   ```

3. **运行主程序**：
   ```bash
   python main.py
   ```

## 配置文件

可以在 `config.py` 中修改以下配置：
- `MAX_RETRIES`: 最大重试次数（默认3次）
- `RETRY_DELAY`: 重试延迟（默认5秒）
- `HEADLESS`: 是否使用无头浏览器模式
- `OPENROUTER_MODEL`: 使用的AI模型（默认openai/gpt-4-turbo-preview）

## 输出文件

- `manuscripts.json`: 存储所有审稿信息和元数据
- `yymmdd/`: 日期文件夹，包含下载的PDF和PNG文件
- `yymmdd.docx`: 最终生成的审稿文档

## 注意事项

- 确保网络连接正常，能够访问审稿链接
- 下载大文件时可能需要较长时间
- OCR处理可能需要一些时间，请耐心等待
- 确保有足够的磁盘空间存储PDF和图片文件
