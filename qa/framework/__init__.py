"""自动化测试框架（黑盒、命令行驱动，仅依赖标准库）。

设计主线：故事（Story）→ 场景（Scenario）→ 用例（Case）。
测试对象是被测软件的命令行入口，断言落在 stdout 的 JSON 回显上。
"""

from __future__ import annotations

from qa.framework.model import Case, Check, Scenario, Step, expand, load_scenarios
from qa.framework.report import summarize, write_json_report
from qa.framework.runner import CaseResult, CaseRunner, CheckResult, StepResult

__all__ = [
    "Case",
    "CaseResult",
    "CaseRunner",
    "Check",
    "CheckResult",
    "Scenario",
    "Step",
    "StepResult",
    "expand",
    "load_scenarios",
    "summarize",
    "write_json_report",
]
