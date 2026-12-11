"""测试设计模型：故事 → 场景 → 用例。

场景是**可复用的模板**：把变量抽到 ``data`` 表里，一行数据展开成一个用例。
这样「同一条业务规则、多组边界值」不必复制粘贴步骤。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_PLACEHOLDER_FULL = re.compile(r"^\{([A-Za-z_]\w*)\}$")
_PLACEHOLDER_ANY = re.compile(r"\{([A-Za-z_]\w*)\}")


class ScenarioError(ValueError):
    """场景文件写错时抛出，提示具体文件和字段。"""


@dataclass(frozen=True, slots=True)
class Check:
    """一条（预期值，实际值）断言，``path`` 是回显 JSON 里的点号路径。"""

    path: str
    expect: Any

    def __str__(self) -> str:
        return f"{self.path or '<root>'} == {self.expect!r}"


@dataclass(frozen=True, slots=True)
class Step:
    """一次命令行调用，以及这次调用之后要验证的内容。"""

    command: str
    description: str = ""
    expect: tuple[Check, ...] = ()
    expect_exit: int = 0
    timeout: float = 60.0
    dir: str = "default"

    def __str__(self) -> str:
        return self.description or self.command


@dataclass(frozen=True, slots=True)
class Scenario:
    """一个测试场景：一条可独立验证的业务路径。"""

    story: str
    id: str
    title: str
    design: str
    given: tuple[str, ...]
    steps: tuple[Step, ...]
    data: tuple[dict[str, Any], ...] = ()
    tags: tuple[str, ...] = ()

    def expand(self) -> list[Case]:
        return expand(self)


@dataclass(frozen=True, slots=True)
class Case:
    """展开后的具体用例：没有占位符，可直接执行。"""

    story: str
    scenario_id: str
    id: str
    title: str
    steps: tuple[Step, ...]
    data: dict[str, Any] | None = None
    tags: tuple[str, ...] = ()


# ---------------- 变量替换 ----------------
def _substitute_value(value: Any, row: dict[str, Any]) -> Any:
    if isinstance(value, str):
        full = _PLACEHOLDER_FULL.match(value)
        if full and full.group(1) in row:
            return row[full.group(1)]  # 保留原始类型（int/bool 不被转成字符串）
        return _PLACEHOLDER_ANY.sub(
            lambda match: str(row.get(match.group(1), match.group(0))), value
        )
    if isinstance(value, dict):
        return {key: _substitute_value(item, row) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_substitute_value(item, row) for item in value]
    return value


def _substitute_step(step: Step, row: dict[str, Any]) -> Step:
    return Step(
        command=_substitute_value(step.command, row),
        description=_substitute_value(step.description, row),
        expect=tuple(
            Check(path=check.path, expect=_substitute_value(check.expect, row))
            for check in step.expect
        ),
        expect_exit=step.expect_exit,
        timeout=step.timeout,
        dir=step.dir,
    )


def expand(scenario: Scenario) -> list[Case]:
    """按 data 表把场景展开成若干用例；没有 data 的场景就是一个用例。"""
    if not scenario.data:
        return [
            Case(
                story=scenario.story,
                scenario_id=scenario.id,
                id=scenario.id,
                title=scenario.title,
                steps=scenario.steps,
                tags=scenario.tags,
            )
        ]

    cases: list[Case] = []
    for index, row in enumerate(scenario.data, start=1):
        label = str(row.get("label") or index)
        cases.append(
            Case(
                story=scenario.story,
                scenario_id=scenario.id,
                id=f"{scenario.id}-{index:02d}",
                title=f"{scenario.title} [{label}]",
                steps=tuple(_substitute_step(step, row) for step in scenario.steps),
                data=dict(row),
                tags=scenario.tags,
            )
        )
    return cases


# ---------------- 加载 ----------------
def _parse_check(raw: dict[str, Any], where: str) -> Check:
    if not isinstance(raw, dict) or "expect" not in raw:
        raise ScenarioError(f"{where}: 断言必须写成 {{'<路径>': 预期值}}")
    return Check(path=str(raw["path"]), expect=raw["expect"])


def _parse_step(raw: dict[str, Any], where: str) -> Step:
    if "cmd" not in raw:
        raise ScenarioError(f"{where}: 步骤缺少 cmd 字段")
    expect_raw = raw.get("expect") or {}
    if not isinstance(expect_raw, dict):
        raise ScenarioError(f"{where}: expect 必须是 {{'路径': 预期值}} 形式的对象")
    return Step(
        command=str(raw["cmd"]),
        description=str(raw.get("desc", "")),
        expect=tuple(Check(path=path, expect=value) for path, value in expect_raw.items()),
        expect_exit=int(raw.get("expect_exit", 0)),
        timeout=float(raw.get("timeout", 60.0)),
        dir=str(raw.get("dir", "default")),
    )


def _parse_scenario(raw: dict[str, Any], story: str, source: Path) -> Scenario:
    sid = raw.get("id")
    where = f"{source.name}:{sid or '<无 id>'}"
    if not sid:
        raise ScenarioError(f"{source.name}: 场景缺少 id")
    steps_raw = raw.get("steps") or []
    if not steps_raw:
        raise ScenarioError(f"{where}: 场景至少要有一个步骤")
    return Scenario(
        story=story,
        id=str(sid),
        title=str(raw.get("title", sid)),
        design=str(raw.get("design", "")),
        given=tuple(str(item) for item in raw.get("given", ())),
        steps=tuple(
            _parse_step(item, f"{where} 步骤 {index}")
            for index, item in enumerate(steps_raw, start=1)
        ),
        data=tuple(raw.get("data") or ()),
        tags=tuple(str(item) for item in raw.get("tags", ())),
    )


def load_scenarios(directory: Path) -> list[Scenario]:
    """读取目录下全部 *.json 场景文件。"""
    scenarios: list[Scenario] = []
    seen: dict[str, Path] = {}
    for path in sorted(directory.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        story = payload.get("story")
        if not story:
            raise ScenarioError(f"{path.name}: 缺少 story 字段")
        for raw in payload.get("scenarios", []):
            scenario = _parse_scenario(raw, str(story), path)
            if scenario.id in seen:
                raise ScenarioError(
                    f"场景 id 重复：{scenario.id}（{seen[scenario.id].name} 与 {path.name}）"
                )
            seen[scenario.id] = path
            scenarios.append(scenario)
    return scenarios


def load_cases(directory: Path) -> list[Case]:
    """读取 ``qa generate`` 产出的具体用例（用于评审或只跑已生成用例）。"""
    if not directory.exists():
        return []
    cases: list[Case] = []
    for path in sorted(directory.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        for raw in payload.get("cases", []):
            cases.append(
                Case(
                    story=str(raw["story"]),
                    scenario_id=str(raw["scenario_id"]),
                    id=str(raw["id"]),
                    title=str(raw["title"]),
                    steps=tuple(
                        _parse_step(item, f"{path.name}:{raw['id']}") for item in raw["steps"]
                    ),
                    data=raw.get("data"),
                    tags=tuple(str(item) for item in raw.get("tags", ())),
                )
            )
    return cases
