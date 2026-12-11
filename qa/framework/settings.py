"""框架内的路径常量。所有目录都相对本文件推导，不依赖当前工作目录。"""

from __future__ import annotations

from pathlib import Path

QA_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = QA_DIR.parent

STORY_DIR = QA_DIR / "stories"
SCENARIO_DIR = QA_DIR / "scenarios"
GENERATED_DIR = QA_DIR / "cases" / "generated"
RUN_DIR = QA_DIR / ".runs"
REPORT_DIR = QA_DIR / "reports"
