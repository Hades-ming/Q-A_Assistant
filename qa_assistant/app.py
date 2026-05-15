#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""智能文档问答助手的核心应用模块。"""

from __future__ import annotations

import json
import os
import re
import socket
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import gradio as gr
from dotenv import load_dotenv
from hello_agents.tools import MemoryTool, RAGTool

load_dotenv()

DEFAULT_USER_ID = "web_user"
DEFAULT_REPORT_DIR = "reports"
DEFAULT_KNOWLEDGE_BASE_DIR = "knowledge_base"
DEFAULT_RAG_CHUNK_SIZE = 500
DEFAULT_RAG_CHUNK_OVERLAP = 80


def parse_bool(value: str | None, default: bool = False) -> bool:
    """解析环境变量中的布尔值。"""
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def parse_int(value: str | None, default: int) -> int:
    """解析整数配置，解析失败时回退到默认值。"""
    try:
        return int(value) if value else default
    except (TypeError, ValueError):
        return default


def find_available_port(host: str, preferred_port: int, attempts: int = 20) -> int:
    """从首选端口开始寻找一个当前可绑定的端口。"""
    bind_host = host or "0.0.0.0"
    for port in range(preferred_port, preferred_port + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((bind_host, port))
            except OSError:
                continue
            return port
    raise OSError(f"未找到可用端口，已尝试范围: {preferred_port}-{preferred_port + attempts - 1}")


def normalize_user_id(user_id: str | None) -> str:
    """将用户 ID 规范化为适合作为命名空间的形式。"""
    raw_user_id = (user_id or DEFAULT_USER_ID).strip()
    normalized = re.sub(r"[^A-Za-z0-9_-]+", "_", raw_user_id).strip("_")
    return normalized or DEFAULT_USER_ID


def is_unsuccessful_tool_message(message: Any) -> bool:
    """根据 HelloAgents 工具返回文本判断是否失败。"""
    text = str(message).lstrip()
    return text.startswith("❌") or text.startswith("⚠️")


def extract_file_paths(files: Any) -> List[str]:
    """兼容 Gradio 不同版本的文件返回值，统一提取本地路径。"""
    if files is None:
        return []
    if isinstance(files, (str, Path)):
        return [str(files)]
    if not isinstance(files, Sequence):
        files = [files]

    paths: List[str] = []
    for file_item in files:
        if isinstance(file_item, (str, Path)):
            paths.append(str(file_item))
            continue
        file_name = getattr(file_item, "name", None)
        if file_name:
            paths.append(str(file_name))
    return paths


class PDFLearningAssistant:
    """智能文档问答助手。"""

    def __init__(
        self,
        user_id: str = "default_user",
        memory_tool: Any | None = None,
        rag_tool: Any | None = None,
        report_dir: str | Path | None = None,
        knowledge_base_path: str | Path | None = None,
    ):
        """初始化学习助手。

        Args:
            user_id: 用户 ID，用于隔离不同用户的数据。
            memory_tool: 可注入的记忆工具，主要用于测试或替换实现。
            rag_tool: 可注入的 RAG 工具，主要用于测试或替换实现。
            report_dir: 学习报告输出目录。
            knowledge_base_path: 本地知识库缓存目录。
        """
        self.user_id = user_id or DEFAULT_USER_ID
        self.namespace_user_id = normalize_user_id(self.user_id)
        self.rag_namespace = f"pdf_{self.namespace_user_id}"
        self.session_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.report_dir = Path(report_dir or os.getenv("REPORT_DIR", DEFAULT_REPORT_DIR))
        self.knowledge_base_path = Path(
            knowledge_base_path or os.getenv("KNOWLEDGE_BASE_PATH", DEFAULT_KNOWLEDGE_BASE_DIR)
        )

        self.memory_tool = memory_tool if memory_tool is not None else MemoryTool(user_id=self.user_id)
        self.rag_tool = (
            rag_tool
            if rag_tool is not None
            else RAGTool(
                knowledge_base_path=str(self.knowledge_base_path),
                collection_name=os.getenv("QDRANT_COLLECTION", "rag_knowledge_base"),
                rag_namespace=self.rag_namespace,
            )
        )

        self.stats = {
            "session_start": datetime.now(),
            "documents_loaded": 0,
            "questions_asked": 0,
            "concepts_learned": 0,
        }

        self.current_document: str | None = None
        self.current_documents: List[str] = []

    def _remember(self, payload: Dict[str, Any]) -> str:
        """写入学习记忆，失败时不阻断主流程。"""
        try:
            return str(self.memory_tool.run(payload))
        except Exception as exc:
            return f"⚠️ 记忆写入失败: {exc}"

    def load_document(self, pdf_path: str) -> Dict[str, Any]:
        """加载单个 PDF 文档到知识库。"""
        if not pdf_path:
            return {"success": False, "message": "文件路径不能为空"}
        if not os.path.exists(pdf_path):
            return {"success": False, "message": f"文件不存在: {pdf_path}"}

        start_time = time.time()
        document_name = os.path.basename(pdf_path)

        try:
            tool_result = self.rag_tool.run(
                {
                    "action": "add_document",
                    "file_path": pdf_path,
                    "namespace": self.rag_namespace,
                    "chunk_size": parse_int(os.getenv("RAG_CHUNK_SIZE"), DEFAULT_RAG_CHUNK_SIZE),
                    "chunk_overlap": parse_int(
                        os.getenv("RAG_CHUNK_OVERLAP"), DEFAULT_RAG_CHUNK_OVERLAP
                    ),
                }
            )

            if is_unsuccessful_tool_message(tool_result):
                return {
                    "success": False,
                    "message": str(tool_result),
                    "document": document_name,
                }

            process_time = time.time() - start_time
            self.current_document = document_name
            if document_name not in self.current_documents:
                self.current_documents.append(document_name)
            self.stats["documents_loaded"] += 1

            self._remember(
                {
                    "action": "add",
                    "content": f"加载了文档《{document_name}》",
                    "memory_type": "episodic",
                    "importance": 0.9,
                    "event_type": "document_loaded",
                    "session_id": self.session_id,
                }
            )

            return {
                "success": True,
                "message": f"加载成功！(耗时: {process_time:.1f}秒)",
                "document": document_name,
                "tool_message": str(tool_result),
            }
        except Exception as exc:
            return {
                "success": False,
                "message": f"加载失败: {exc}",
                "document": document_name,
            }

    def load_documents(self, pdf_paths: List[str]) -> Dict[str, Any]:
        """批量加载 PDF 文档到知识库。"""
        if not pdf_paths:
            return {"success": False, "message": "未选择PDF文件", "documents": [], "failed": []}

        start_time = time.time()
        loaded_documents = []
        failed_documents = []

        for pdf_path in pdf_paths:
            result = self.load_document(pdf_path)
            document_name = result.get("document") or os.path.basename(str(pdf_path))

            if result["success"]:
                loaded_documents.append(document_name)
            else:
                failed_documents.append(
                    {
                        "document": document_name,
                        "message": result["message"],
                    }
                )

        process_time = time.time() - start_time
        return {
            "success": len(loaded_documents) > 0,
            "message": (
                f"成功加载 {len(loaded_documents)} 个文档，"
                f"失败 {len(failed_documents)} 个，耗时 {process_time:.1f}秒"
            ),
            "documents": loaded_documents,
            "failed": failed_documents,
        }

    def ask(self, question: str, use_advanced_search: bool = True) -> str:
        """向已加载文档提问。"""
        question = (question or "").strip()
        if not self.current_documents:
            return "⚠️ 请先加载文档！支持一次上传一个或多个PDF文档。"
        if not question:
            return "⚠️ 请输入问题。"

        self._remember(
            {
                "action": "add",
                "content": f"提问: {question}",
                "memory_type": "working",
                "importance": 0.6,
                "session_id": self.session_id,
            }
        )

        try:
            answer = self.rag_tool.run(
                {
                    "action": "ask",
                    "question": question,
                    "namespace": self.rag_namespace,
                    "limit": 5,
                    "enable_advanced_search": use_advanced_search,
                    "enable_mqe": use_advanced_search,
                    "enable_hyde": use_advanced_search,
                }
            )
        except Exception as exc:
            return f"❌ 问答失败: {exc}"

        self._remember(
            {
                "action": "add",
                "content": f"关于'{question}'的学习",
                "memory_type": "episodic",
                "importance": 0.7,
                "event_type": "qa_interaction",
                "session_id": self.session_id,
            }
        )

        self.stats["questions_asked"] += 1
        return str(answer)

    def add_note(self, content: str, concept: Optional[str] = None) -> str:
        """添加学习笔记。"""
        content = (content or "").strip()
        if not content:
            return "❌ 笔记内容不能为空"

        result = self._remember(
            {
                "action": "add",
                "content": content,
                "memory_type": "semantic",
                "importance": 0.8,
                "concept": concept or "general",
                "session_id": self.session_id,
            }
        )

        self.stats["concepts_learned"] += 1
        return result

    def recall(self, query: str, limit: int = 5) -> str:
        """回顾学习历程。"""
        try:
            return str(
                self.memory_tool.run(
                    {
                        "action": "search",
                        "query": query,
                        "limit": limit,
                    }
                )
            )
        except Exception as exc:
            return f"❌ 回顾失败: {exc}"

    def get_stats(self) -> Dict[str, Any]:
        """获取学习统计。"""
        duration = (datetime.now() - self.stats["session_start"]).total_seconds()
        return {
            "会话时长": f"{duration:.0f}秒",
            "加载文档": self.stats["documents_loaded"],
            "提问次数": self.stats["questions_asked"],
            "学习笔记": self.stats["concepts_learned"],
            "当前文档": "、".join(self.current_documents) if self.current_documents else "未加载",
        }

    def generate_report(self, save_to_file: bool = True) -> Dict[str, Any]:
        """生成学习报告。"""
        memory_summary = self._run_tool(self.memory_tool, {"action": "summary", "limit": 10})
        rag_stats = self._run_tool(
            self.rag_tool, {"action": "stats", "namespace": self.rag_namespace}
        )
        duration = (datetime.now() - self.stats["session_start"]).total_seconds()

        report = {
            "session_info": {
                "session_id": self.session_id,
                "user_id": self.user_id,
                "start_time": self.stats["session_start"].isoformat(),
                "duration_seconds": duration,
            },
            "learning_metrics": {
                "documents_loaded": self.stats["documents_loaded"],
                "questions_asked": self.stats["questions_asked"],
                "concepts_learned": self.stats["concepts_learned"],
            },
            "documents": list(self.current_documents),
            "memory_summary": memory_summary,
            "rag_status": rag_stats,
        }

        if save_to_file:
            try:
                self.report_dir.mkdir(parents=True, exist_ok=True)
                report_file = self.report_dir / f"learning_report_{self.session_id}.json"
                with report_file.open("w", encoding="utf-8") as file_obj:
                    json.dump(report, file_obj, ensure_ascii=False, indent=2, default=str)
                report["report_file"] = str(report_file)
            except Exception as exc:
                report["save_error"] = str(exc)

        return report

    @staticmethod
    def _run_tool(tool: Any, payload: Dict[str, Any]) -> str:
        """运行外部工具并把异常转成可读状态。"""
        try:
            return str(tool.run(payload))
        except Exception as exc:
            return f"❌ 工具调用失败: {exc}"


def create_gradio_ui(
    assistant_factory: Callable[[str], PDFLearningAssistant] = PDFLearningAssistant,
) -> gr.Blocks:
    """创建 Gradio Web UI。"""
    assistant_state: Dict[str, PDFLearningAssistant | None] = {"assistant": None}

    def init_assistant(user_id: str) -> str:
        selected_user_id = (user_id or DEFAULT_USER_ID).strip() or DEFAULT_USER_ID
        assistant_state["assistant"] = assistant_factory(selected_user_id)
        return f"✅ 助手已初始化 (用户: {selected_user_id})"

    def load_pdf(pdf_files: Any) -> str:
        if assistant_state["assistant"] is None:
            return "❌ 请先初始化助手"

        pdf_paths = extract_file_paths(pdf_files)
        if not pdf_paths:
            return "❌ 请上传PDF文件"

        result = assistant_state["assistant"].load_documents(pdf_paths)
        if result["success"]:
            output = f"✅ {result['message']}"
            if result["documents"]:
                output += "\n\n📄 已加载文档:"
                for document in result["documents"]:
                    output += f"\n- {document}"
            if result["failed"]:
                output += "\n\n⚠️ 加载失败:"
                for failed in result["failed"]:
                    output += f"\n- {failed['document']}: {failed['message']}"
            return output

        output = f"❌ {result['message']}"
        for failed in result.get("failed", []):
            output += f"\n- {failed['document']}: {failed['message']}"
        return output

    def chat(message: str, history: List[Dict[str, str]] | None) -> Tuple[str, List[Dict[str, str]]]:
        history = history or []
        message = (message or "").strip()

        if assistant_state["assistant"] is None:
            return "", history + [
                {"role": "user", "content": message},
                {"role": "assistant", "content": "❌ 请先初始化助手并加载文档"},
            ]

        if not message:
            return "", history

        if any(keyword in message for keyword in ["之前", "学过", "回顾", "历史", "记得"]):
            response = assistant_state["assistant"].recall(message)
            response = f"🧠 **学习回顾**\n\n{response}"
        else:
            response = assistant_state["assistant"].ask(message)
            response = f"💡 **回答**\n\n{response}"

        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": response})
        return "", history

    def add_note_ui(note_content: str, concept: str) -> str:
        if assistant_state["assistant"] is None:
            return "❌ 请先初始化助手"
        result = assistant_state["assistant"].add_note(note_content, concept or None)
        if result.startswith("❌"):
            return result
        return f"✅ 笔记已保存: {(note_content or '').strip()[:50]}..."

    def get_stats_ui() -> str:
        if assistant_state["assistant"] is None:
            return "❌ 请先初始化助手"

        stats = assistant_state["assistant"].get_stats()
        result = "📊 **学习统计**\n\n"
        for key, value in stats.items():
            result += f"- **{key}**: {value}\n"
        return result

    def generate_report_ui() -> str:
        if assistant_state["assistant"] is None:
            return "❌ 请先初始化助手"

        report = assistant_state["assistant"].generate_report(save_to_file=True)
        result = "✅ 学习报告已生成\n\n"
        result += "**会话信息**\n"
        result += f"- 会话时长: {report['session_info']['duration_seconds']:.0f}秒\n"
        result += f"- 加载文档: {report['learning_metrics']['documents_loaded']}\n"
        result += f"- 提问次数: {report['learning_metrics']['questions_asked']}\n"
        result += f"- 学习笔记: {report['learning_metrics']['concepts_learned']}\n"

        if "report_file" in report:
            result += f"\n💾 报告已保存至: {report['report_file']}"
        if "save_error" in report:
            result += f"\n⚠️ 报告保存失败: {report['save_error']}"

        return result

    with gr.Blocks(title="智能文档问答助手") as demo:
        gr.Markdown(
            """
            # 📚 智能文档问答助手

            基于 HelloAgents 的智能文档问答系统，支持：
            - 📄 加载 PDF 文档并构建知识库
            - 💬 智能问答（基于 RAG）
            - 📝 学习笔记记录
            - 🧠 学习历程回顾
            - 📊 学习报告生成
            """
        )

        with gr.Tab("🏠 开始使用"):
            with gr.Row():
                user_id_input = gr.Textbox(
                    label="用户ID",
                    placeholder="输入你的用户ID（可选，默认为web_user）",
                    value=DEFAULT_USER_ID,
                )
                init_btn = gr.Button("初始化助手", variant="primary")

            init_output = gr.Textbox(label="初始化状态", interactive=False)
            init_btn.click(init_assistant, inputs=[user_id_input], outputs=[init_output])

            gr.Markdown("### 📄 加载PDF文档")
            pdf_upload = gr.File(
                label="上传PDF文件（可多选）",
                file_types=[".pdf"],
                type="filepath",
                file_count="multiple",
            )
            load_btn = gr.Button("加载文档", variant="primary")
            load_output = gr.Textbox(label="加载状态", interactive=False, lines=8)
            load_btn.click(load_pdf, inputs=[pdf_upload], outputs=[load_output])

        with gr.Tab("💬 智能问答"):
            gr.Markdown("### 向文档提问或回顾学习历程")
            chatbot = gr.Chatbot(
                label="对话历史",
                height=400,
                layout="bubble",
            )
            with gr.Row():
                msg_input = gr.Textbox(
                    label="输入问题",
                    placeholder="例如：什么是Transformer？ 或 我之前学过什么？",
                    scale=4,
                )
                send_btn = gr.Button("发送", variant="primary", scale=1)

            gr.Examples(
                examples=[
                    "什么是大语言模型？",
                    "Transformer架构有哪些核心组件？",
                    "如何训练大语言模型？",
                    "我之前学过什么内容？",
                    "回顾一下关于注意力机制的学习",
                ],
                inputs=msg_input,
            )

            msg_input.submit(chat, inputs=[msg_input, chatbot], outputs=[msg_input, chatbot])
            send_btn.click(chat, inputs=[msg_input, chatbot], outputs=[msg_input, chatbot])

        with gr.Tab("📝 学习笔记"):
            gr.Markdown("### 记录学习心得和重要概念")
            note_content = gr.Textbox(
                label="笔记内容",
                placeholder="输入你的学习笔记...",
                lines=3,
            )
            concept_input = gr.Textbox(
                label="相关概念（可选）",
                placeholder="例如：transformer, attention",
            )
            note_btn = gr.Button("保存笔记", variant="primary")
            note_output = gr.Textbox(label="保存状态", interactive=False)
            note_btn.click(add_note_ui, inputs=[note_content, concept_input], outputs=[note_output])

        with gr.Tab("📊 学习统计"):
            gr.Markdown("### 查看学习进度和统计信息")
            stats_btn = gr.Button("刷新统计", variant="primary")
            stats_output = gr.Markdown()
            stats_btn.click(get_stats_ui, outputs=[stats_output])

            gr.Markdown("### 生成学习报告")
            report_btn = gr.Button("生成报告", variant="primary")
            report_output = gr.Textbox(label="报告状态", interactive=False)
            report_btn.click(generate_report_ui, outputs=[report_output])

    return demo


def launch_app() -> None:
    """启动 Gradio Web 应用。"""
    demo = create_gradio_ui()
    server_name = os.getenv("GRADIO_SERVER_NAME", "0.0.0.0")
    preferred_port = parse_int(os.getenv("GRADIO_SERVER_PORT"), 7860)
    server_port = find_available_port(server_name, preferred_port)
    if server_port != preferred_port:
        print(f"端口 {preferred_port} 不可用，已自动改用 {server_port}。")

    demo.launch(
        server_name=server_name,
        server_port=server_port,
        share=parse_bool(os.getenv("GRADIO_SHARE"), default=False),
        show_error=True,
        theme=gr.themes.Soft(),
        prevent_thread_lock=True,
    )
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        demo.close()


def main() -> None:
    """命令行入口。"""
    print("\n" + "=" * 60)
    print("智能文档问答助手")
    print("=" * 60)
    print("正在启动Web界面...\n")
    launch_app()
