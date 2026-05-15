from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from qa_assistant.app import PDFLearningAssistant, extract_file_paths, normalize_user_id


class FakeTool:
    def __init__(self, responses: dict[str, str] | None = None):
        self.responses = responses or {}
        self.calls = []

    def run(self, payload):
        self.calls.append(payload)
        action = payload.get("action")
        return self.responses.get(action, self.responses.get("*", "✅ ok"))


class PDFLearningAssistantTests(unittest.TestCase):
    def test_normalize_user_id_keeps_namespace_safe(self):
        self.assertEqual(normalize_user_id(" user A/中文 "), "user_A")
        self.assertEqual(normalize_user_id(""), "web_user")

    def test_extract_file_paths_supports_gradio_file_shapes(self):
        class FileLike:
            name = "demo.pdf"

        self.assertEqual(extract_file_paths("a.pdf"), ["a.pdf"])
        self.assertEqual(extract_file_paths([FileLike(), Path("b.pdf")]), ["demo.pdf", "b.pdf"])
        self.assertEqual(extract_file_paths(None), [])

    def test_load_documents_records_success_and_failure(self):
        with TemporaryDirectory() as temp_dir:
            pdf_file = Path(temp_dir) / "demo.pdf"
            pdf_file.write_bytes(b"%PDF-1.4\n")

            rag_tool = FakeTool({"add_document": "✅ 文档已添加到知识库"})
            memory_tool = FakeTool()
            assistant = PDFLearningAssistant(
                user_id="tester",
                rag_tool=rag_tool,
                memory_tool=memory_tool,
                report_dir=temp_dir,
            )

            result = assistant.load_documents([str(pdf_file), str(Path(temp_dir) / "missing.pdf")])

            self.assertTrue(result["success"])
            self.assertEqual(result["documents"], ["demo.pdf"])
            self.assertEqual(len(result["failed"]), 1)
            self.assertEqual(assistant.get_stats()["加载文档"], 1)
            self.assertEqual(rag_tool.calls[0]["namespace"], "pdf_tester")

    def test_ask_requires_loaded_document_then_calls_rag(self):
        rag_tool = FakeTool({"ask": "这是回答"})
        memory_tool = FakeTool()
        assistant = PDFLearningAssistant(
            user_id="tester",
            rag_tool=rag_tool,
            memory_tool=memory_tool,
        )

        self.assertIn("请先加载文档", assistant.ask("什么是RAG？"))

        assistant.current_documents.append("demo.pdf")
        answer = assistant.ask("什么是RAG？", use_advanced_search=False)

        self.assertEqual(answer, "这是回答")
        self.assertEqual(rag_tool.calls[-1]["action"], "ask")
        self.assertEqual(rag_tool.calls[-1]["namespace"], "pdf_tester")
        self.assertFalse(rag_tool.calls[-1]["enable_advanced_search"])
        self.assertEqual(assistant.get_stats()["提问次数"], 1)

    def test_generate_report_writes_json_file(self):
        with TemporaryDirectory() as temp_dir:
            assistant = PDFLearningAssistant(
                user_id="tester",
                rag_tool=FakeTool({"stats": "RAG正常"}),
                memory_tool=FakeTool({"summary": "记忆正常"}),
                report_dir=temp_dir,
            )

            report = assistant.generate_report(save_to_file=True)
            report_file = Path(report["report_file"])

            self.assertTrue(report_file.exists())
            saved = json.loads(report_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["session_info"]["user_id"], "tester")
            self.assertEqual(saved["memory_summary"], "记忆正常")
            self.assertEqual(assistant.rag_namespace, "pdf_tester")


if __name__ == "__main__":
    unittest.main()
