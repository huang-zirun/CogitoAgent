# 贡献指南

感谢您对 Cogito Agent System 的兴趣！我们欢迎各种形式的贡献。

## 如何贡献

### 报告问题

如果您发现了 bug 或有功能建议，请通过 GitHub Issues 提交：

1. 检查是否已有类似 issue
2. 使用清晰的标题和详细描述
3. 提供复现步骤（如果是 bug）
4. 标注环境信息（Python 版本、操作系统等）

### 提交代码

1. Fork 本仓库
2. 创建功能分支：`git checkout -b feature/your-feature`
3. 提交更改：`git commit -am 'Add some feature'`
4. 推送分支：`git push origin feature/your-feature`
5. 创建 Pull Request

### 代码规范

- 遵循 PEP 8 代码风格
- 添加必要的类型注解
- 编写清晰的 docstring
- 确保通过所有测试：`pytest tests/`

### 提交信息规范

```
<type>: <subject>

<body>
```

类型：
- `feat`: 新功能
- `fix`: 修复
- `docs`: 文档
- `style`: 格式调整
- `refactor`: 重构
- `test`: 测试
- `chore`: 构建/工具

## 开发环境

```bash
# 克隆仓库
git clone https://github.com/yourusername/cogito.git
cd cogito

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 运行测试
pytest tests/
```

## 联系方式

如有疑问，欢迎通过 GitHub Discussions 交流。
