"""用例执行器：通过命令行调用被测软件，解析回显，做（预期值，实际值）断言。

框架刻意 **不 import 被测项目的任何模块**，只认识两件事：
怎么起进程、回显 JSON 长什么样。这样被测代码重构不会让测试跟着改。
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from qa.framework.model import Case, Step
from qa.framework.settings import REPO_ROOT, RUN_DIR


@dataclass
class CheckResult:
    path: str
    expected: Any
    actual: Any
    ok: bool
    note: str = ""


@dataclass
class StepResult:
    description: str
    command: str
    exit_code: int
    expect_exit: int
    stdout: str
    stderr: str
    parsed: Any
    checks: list[CheckResult] = field(default_factory=list)
    ok: bool = True
    duration: float = 0.0
    error: str = ""


@dataclass
class CaseResult:
    case_id: str
    scenario_id: str
    story: str
    title: str
    steps: list[StepResult] = field(default_factory=list)
    ok: bool = True
    duration: float = 0.0
    error: str = ""

    @property
    def check_count(self) -> int:
        return sum(len(step.checks) for step in self.steps)


def resolve_path(document: Any, path: str) -> Any:
    """按 ``a.b.0.c`` 取值；取不到时抛 KeyError/IndexError，由调用方转成断言失败。"""
    if path in ("", "$"):
        return document
    current = document
    for part in path.split("."):
        if isinstance(current, dict):
            current = current[part]
        elif isinstance(current, list):
            current = current[int(part)]
        else:
            raise KeyError(part)
    return current


def compare(expected: Any, actual: Any) -> bool:
    """严格相等：类型也必须一致，避免 1 == True、3550 == "3550" 这类假通过。"""
    return type(expected) is type(actual) and expected == actual


class CaseRunner:
    def __init__(
        self,
        *,
        run_root: Path = RUN_DIR,
        python: str | None = None,
        step_timeout: float = 60.0,
    ) -> None:
        self.run_root = run_root
        self.python = python or sys.executable
        self.step_timeout = step_timeout

    # ---------------- 单步 ----------------
    def _run_step(self, case: Case, step: Step, case_dir: Path) -> StepResult:
        data_dir = case_dir / step.dir / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        env["BOOKKEEPING_DATA_DIR"] = str(data_dir)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"

        args = [self.python, "-m", "bookkeeping", *shlex.split(step.command)]
        started = time.perf_counter()
        try:
            completed = subprocess.run(  # noqa: S603 - 命令来自受控的场景文件
                args,
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=step.timeout or self.step_timeout,
            )
        except subprocess.TimeoutExpired:
            return StepResult(
                description=str(step),
                command=step.command,
                exit_code=-1,
                expect_exit=step.expect_exit,
                stdout="",
                stderr="",
                parsed=None,
                ok=False,
                duration=time.perf_counter() - started,
                error=f"命令超时（>{step.timeout or self.step_timeout}s）",
            )

        duration = time.perf_counter() - started
        result = StepResult(
            description=str(step),
            command=step.command,
            exit_code=completed.returncode,
            expect_exit=step.expect_exit,
            stdout=completed.stdout,
            stderr=completed.stderr,
            parsed=None,
            duration=duration,
        )

        if completed.returncode != step.expect_exit:
            result.checks.append(
                CheckResult(
                    path="<exit_code>",
                    expected=step.expect_exit,
                    actual=completed.returncode,
                    ok=False,
                    note="退出码不符",
                )
            )

        payload = completed.stdout.strip()
        if not payload:
            result.ok = False
            result.error = "回显为空（stdout 没有 JSON）"
            return result

        try:
            result.parsed = json.loads(payload)
        except json.JSONDecodeError as exc:
            result.ok = False
            result.error = f"回显不是合法 JSON：{exc}"
            return result

        for check in step.expect:
            try:
                actual = resolve_path(result.parsed, check.path)
            except (KeyError, IndexError, ValueError) as exc:
                result.checks.append(
                    CheckResult(
                        path=check.path or "<root>",
                        expected=check.expect,
                        actual=None,
                        ok=False,
                        note=f"路径不存在（{exc}）",
                    )
                )
                continue
            result.checks.append(
                CheckResult(
                    path=check.path or "<root>",
                    expected=check.expect,
                    actual=actual,
                    ok=compare(check.expect, actual),
                )
            )

        result.ok = result.ok and all(item.ok for item in result.checks)
        return result

    # ---------------- 单个用例 ----------------
    def run(self, case: Case) -> CaseResult:
        started = time.perf_counter()
        case_dir = self.run_root / case.id
        # 清洁起点：清掉上一次运行留下的数据，保证用例可重复执行
        shutil.rmtree(case_dir, ignore_errors=True)
        outcome = CaseResult(
            case_id=case.id,
            scenario_id=case.scenario_id,
            story=case.story,
            title=case.title,
        )

        for step in case.steps:
            step_result = self._run_step(case, step, case_dir)
            outcome.steps.append(step_result)
            if not step_result.ok:
                outcome.ok = False
                break  # 前一步失败后，后续步骤的前置状态已不可信

        outcome.duration = time.perf_counter() - started
        return outcome
