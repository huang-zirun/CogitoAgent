# Cogito New 本地手稿与可重试批次根治计划

> Historical note: this plan was written before the refactored app was promoted to the repository root. References to `cogito_new` describe the pre-cutover layout.

## Summary

目标是在 `cogito_new` 内完成根治式改造：把系统从“读取 `manuscripts.txt` 的 URL 列表并追加 Word”升级为“收集输入源 -> 建立批次状态 -> 可重试处理 -> 从状态重新生成 Word”。

成功标准：

- `manuscripts/` 里有本地 PDF 时，默认处理本地 PDF，不被旧 `manuscripts.txt` 污染。
- 显式 `mixed` 模式才合并 `txt + folder`。
- 本地 PDF 的 Word 输出为：`文档名：xxx.pdf`、首页图、审稿意见；不写链接、不写本地路径。
- 普通重试读取当天 `yymmdd/manuscripts.json`，不重新扫描输入源，不重复下载/转换/审稿，不重复插入 Word。
- Word 每次从状态源重新生成，不追加旧 docx。
- 只改 `cogito_new`，不修改旧根目录流程。

## Key Changes

- 建立统一的论文输入模型：新增 `PaperRecord` / `ManuscriptSource`，字段包含 `id`、`source_type`、`source`、`display_name`、`filename`、`file_path`、`md5`、`png_filename`、`review`、`status`、`error_log`。`source_type` 只允许 `url` 和 `local_file`。
- 将 `manuscripts.json` 升级为批次状态源，使用 `schema_version: 2` 和 `papers: []`。旧的 `links/files` 结构只做读取兼容，新的保存统一写 v2。
- 新增输入收集服务，集中处理 `manuscripts.txt` 和 `manuscripts/`：
  - `auto` 默认模式：如果 `manuscripts/` 有 PDF，只用文件夹；否则读取 `manuscripts.txt`。
  - `txt`：只读文本链接。
  - `folder`：只读本地 PDF。
  - `mixed`：显式合并文本链接和本地 PDF。
  - 路径解析沿用当前习惯：先查当前目录，再查父目录，支持从 `cogito_new/` 启动。
- 本地 PDF 导入时复制到当天批次目录，例如 `260414/`，后续处理只依赖批次目录副本。用 MD5 对本地 PDF 去重；文件名冲突时生成稳定唯一文件名，避免覆盖。
- 工作流启动新增参数：`input_mode="auto"` 和 `refresh_inputs=False`。如果当天 `manuscripts.json` 已存在且没有显式刷新，则进入普通重试，只读取批次状态；如果显式刷新，则重新收集输入并合并新增项。
- 将单篇论文的第一步从“下载 URL”抽象为“获取 PDF”：
  - URL 来源：调用现有下载服务。
  - 本地来源：确认批次目录中的 PDF 副本存在并填充 `file_path/md5/size`。
  - 后续转换、OCR、审稿只依赖 `file_path`，不关心来源。
- 处理节点改为恢复友好：
  - 已有 PDF 则跳过获取。
  - 已有 PNG 则跳过转换。
  - 已有 review 则跳过 OCR/LLM。
  - 失败项保留错误并允许下次重试补做缺失阶段。
- Word 导出改为幂等生成：
  - 每次从空白 `Document()` 开始。
  - 根据 `manuscripts.json` 的 `papers` 全量渲染。
  - 保存时覆盖 `yymmdd/yymmdd.docx`，不打开旧文档追加。
  - URL 来源写超链接行和文档名行。
  - 本地 PDF 来源只写 `文档名：xxx.pdf`、首页图、审稿意见。
- API 与前端最小同步：
  - `/api/workflow/start` 接收 `input_mode` 和 `refresh_inputs`。
  - 启动前校验改为使用统一输入/批次服务，而不是只检查 `read_manuscripts_txt()`。
  - `/api/manuscripts` 返回 source-aware 预览，同时保留 `manuscripts` 字符串列表以兼容现有前端展示。
  - 进度展示使用 `display_name`，本地 PDF 显示文件名，URL 显示链接。

## Test Plan

- 输入收集测试：
  - `auto` 下文件夹有 PDF 时忽略旧 `manuscripts.txt`。
  - 文件夹为空时 `auto` 读取 `manuscripts.txt`。
  - `mixed` 同时包含 txt URL 和本地 PDF。
  - 本地 PDF 按 MD5 去重，URL 按规范化 URL 去重。
  - 从 `cogito_new/` 启动时能找到父目录的 `manuscripts/` 和 `manuscripts.txt`。
- 批次与重试测试：
  - 当天 `manuscripts.json` 已存在且 `refresh_inputs=False` 时，不重新扫描输入源。
  - `refresh_inputs=True` 只追加新增论文，不删除已有结果。
  - v1 `links/files` JSON 能被读取并规范化为 v2。
- 工作流节点测试：
  - 本地 PDF 不调用下载服务，直接进入转换。
  - 已有 `png_filename` 时跳过转换。
  - 已有 `review` 时跳过 OCR 和 LLM。
  - `save_node` 按 `paper id` 更新 `papers[]`，不再以 URL 作为唯一主键。
- Word 导出测试：
  - 连续导出两次，文档内容不重复。
  - 本地 PDF 输出不包含 URL、本地路径或超链接。
  - URL 输入仍保留超链接和文档名。
- API 测试：
  - `/api/workflow/start` 在只有本地 PDF 时可以启动。
  - 无输入且无批次 JSON 时返回 400。
  - 自定义 `input_mode` 和 `refresh_inputs` 被传入工作流。
  - `/api/manuscripts` 返回 `papers`、`count`、按来源统计，并保持旧 `manuscripts` 字段。

## Assumptions

- 继续使用一天一个 `yymmdd` 批次目录；不引入 `260414_001` 这类多批次目录。
- `manuscripts/` 是当前本地 PDF 收件箱，不是历史库；历史以批次目录和 `manuscripts.json` 为准。
- 默认行为选择安全优先：文件夹有 PDF 时忽略旧 txt，避免旧链接污染今天批次。
- 合并 `txt + folder` 必须显式使用 `mixed`。
- 旧根目录流程保持不动；所有根治开发只发生在 `cogito_new`。
- 禁止 ad-hoc patch：不能只在导出里判断文件夹，不能用本地路径假装 URL，不能把 Word 当状态源。
