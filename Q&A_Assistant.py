#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""兼容旧文件名的启动入口。

推荐的新入口：
    python -m qa_assistant
"""

from qa_assistant.app import PDFLearningAssistant, create_gradio_ui, launch_app, main

__all__ = [
    "PDFLearningAssistant",
    "create_gradio_ui",
    "launch_app",
    "main",
]


if __name__ == "__main__":
    main()
