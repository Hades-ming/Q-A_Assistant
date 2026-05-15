# 架构说明

## 模块划分

项目现在分为三层：

- `qa_assistant.app.PDFLearningAssistant`：业务核心，负责文档加载、问答、笔记、回顾和报告。
- `qa_assistant.app.create_gradio_ui`：界面层，负责把业务能力暴露为 Gradio 页面。
- `Q&A_Assistant.py` 与 `qa_assistant.__main__`：入口层，分别兼容旧运行方式和标准模块运行方式。

## 数据流

1. 用户在 Gradio 页面上传 PDF。
2. `PDFLearningAssistant.load_documents` 逐个调用 `RAGTool`，把文档分块并写入向量知识库。
3. 用户提问时，`PDFLearningAssistant.ask` 调用 `RAGTool` 检索上下文并生成回答。
4. 文档加载、提问和笔记会写入 `MemoryTool`，用于后续学习回顾。
5. 生成报告时，应用汇总会话统计、记忆摘要和 RAG 状态，并写入 `reports` 目录。

## 设计取舍

当前项目保持单应用部署形态，没有引入数据库访问层、认证系统或复杂前后端拆分。这样做的好处是启动成本低、调试路径短，适合个人学习助手和原型验证。

如果后续要面向多用户长期运行，建议进一步补充：

- 用户认证与权限隔离
- 文档解析任务队列
- 后端 API 服务与前端分离
- 对 Qdrant 和模型服务的健康检查
- 结构化日志与监控指标
