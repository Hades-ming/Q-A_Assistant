# 智能文档问答助手

这是一个基于 HelloAgents 和 Gradio 的 PDF 文档问答项目。它可以上传一个或多个 PDF，构建检索增强生成知识库，并围绕文档进行问答、笔记记录、学习回顾和报告生成。

## 功能

- 多 PDF 上传与知识库构建
- 基于 RAG 的文档问答
- 学习笔记写入语义记忆
- 学习历史回顾
- 学习统计与 JSON 报告生成

## 项目结构

```text
.
├── qa_assistant/          # 可导入的应用包
│   ├── app.py             # 核心业务逻辑与 Gradio 界面
│   ├── __init__.py
│   └── __main__.py        # python -m qa_assistant 入口
├── tests/                 # 单元测试
├── docs/                  # 项目文档
├── scripts/               # 常用脚本
├── data/                  # 本地测试数据，可自行放 PDF
├── knowledge_base/        # RAG 本地缓存目录
├── reports/               # 学习报告输出目录
├── Q&A_Assistant.py       # 兼容旧入口
├── pyproject.toml         # 项目元数据与工具配置
├── requirements.txt       # 运行依赖
└── .env.example           # 环境变量模板
```

## 快速开始

1. 创建并激活虚拟环境。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. 安装依赖。

```powershell
pip install -r requirements.txt
```

3. 复制环境变量模板并填写密钥。

```powershell
Copy-Item .env.example .env
```

4. 启动应用。

```powershell
python -m qa_assistant
```

也可以继续使用旧入口：

```powershell
python ".\Q&A_Assistant.py"
```

默认访问地址为 `http://localhost:7860`。如果在局域网或容器中访问，应用默认监听 `0.0.0.0:7860`。

## 环境变量

核心配置在 `.env.example` 中。最少需要配置：

- `LLM_MODEL_ID`：模型名称
- `LLM_API_KEY`：模型服务 API 密钥
- `LLM_BASE_URL`：模型服务地址
- `QDRANT_URL`：Qdrant 向量数据库地址
- `QDRANT_API_KEY`：Qdrant API 密钥，本地服务可留空

常用本项目配置：

- `GRADIO_SERVER_NAME`：Gradio 监听地址，默认 `0.0.0.0`
- `GRADIO_SERVER_PORT`：Gradio 端口，默认 `7860`
- `GRADIO_SHARE`：是否启用 Gradio 分享链接，默认 `false`
- `KNOWLEDGE_BASE_PATH`：本地知识库缓存目录，默认 `knowledge_base`
- `REPORT_DIR`：学习报告输出目录，默认 `reports`

## 测试与检查

项目包含不依赖真实模型和数据库的单元测试。当前测试使用标准库 `unittest`，无需额外安装测试框架。

```powershell
python -m unittest discover -s tests
python -m py_compile ".\Q&A_Assistant.py" ".\qa_assistant\app.py" ".\qa_assistant\__init__.py" ".\qa_assistant\__main__.py"
```

也可以运行脚本：

```powershell
.\scripts\check.ps1
```

## 开发建议

生产或团队协作时，建议不要提交 `.env`、`memory_data`、`knowledge_base` 和 `reports` 中的运行时数据。真正需要版本化的是代码、配置模板、文档和测试。
