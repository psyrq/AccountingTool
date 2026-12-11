"""结果输出：控制台可读报告 + 机器可读 JSON 报告。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from qa.framework.runner import CaseResult


def _status(ok: bool) -> str:
    return "PASS" if ok else "FAIL"


def print_case(result: CaseResult) -> None:
    line = (
        f"[{_status(result.ok)}] {result.case_id:<16} {result.title}"
        f"  ({len(result.steps)} 步 / {result.check_count} 断言, {result.duration:.2f}s)"
    )
    print(line)
    if result.ok:
        return

    if result.error:
        print(f"       用例错误: {result.error}")

    for index, step in enumerate(result.steps, start=1):
        if step.ok:
            continue
        print(f"       第 {index} 步: {step.description}")
        print(f"         命令: bookkeeping {step.command}")
        if step.error:
            print(f"         错误: {step.error}")
        if step.stderr.strip():
            print(f"         stderr: {step.stderr.strip().splitlines()[-1]}")
        for check in step.checks:
            if check.ok:
                continue
            mark = "!" if check.note else "-"
            print(f"         {mark} 断言 {check.path}")
            print(f"            预期: {check.expected!r}")
            print(f"            实际: {check.actual!r}")
            if check.note:
                print(f"            说明: {check.note}")
        if step.stdout.strip():
            print(f"         回显: {step.stdout.strip()[:300]}")


def print_summary(results: list[CaseResult]) -> None:
    stats = summarize(results)
    print()
    print("=" * 72)
    print(
        f"用例 {stats['total']} 个：通过 {stats['passed']}，失败 {stats['failed']}，"
        f"通过率 {stats['pass_rate']:.1%}，总耗时 {stats['duration']:.1f}s"
    )
    if stats["failed"]:
        print("失败用例：" + "、".join(item["case_id"] for item in stats["failures"]))
    print("=" * 72)


def summarize(results: list[CaseResult]) -> dict[str, Any]:
    total = len(results)
    passed = sum(1 for item in results if item.ok)
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": (passed / total) if total else 0.0,
        "duration": sum(item.duration for item in results),
        "failures": [
            {"case_id": item.case_id, "title": item.title} for item in results if not item.ok
        ],
    }


def to_dict(result: CaseResult) -> dict[str, Any]:
    return {
        "case_id": result.case_id,
        "scenario_id": result.scenario_id,
        "story": result.story,
        "title": result.title,
        "ok": result.ok,
        "duration": round(result.duration, 4),
        "error": result.error,
        "steps": [
            {
                "description": step.description,
                "command": step.command,
                "exit_code": step.exit_code,
                "expect_exit": step.expect_exit,
                "ok": step.ok,
                "duration": round(step.duration, 4),
                "error": step.error,
                "stderr": step.stderr.strip(),
                "stdout": step.stdout.strip(),
                "checks": [
                    {
                        "path": check.path,
                        "expected": check.expected,
                        "actual": check.actual,
                        "ok": check.ok,
                        "note": check.note,
                    }
                    for check in step.checks
                ],
            }
            for step in result.steps
        ],
    }


def write_json_report(
    results: list[CaseResult], path: Path, meta: dict[str, Any] | None = None
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "meta": meta or {},
        "summary": summarize(results),
        "cases": [to_dict(item) for item in results],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
