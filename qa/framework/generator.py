"""把场景表展开成「一次性看得懂」的具体用例，落盘供评审。"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from qa.framework.model import Case


def case_to_dict(case: Case) -> dict[str, Any]:
    return {
        "id": case.id,
        "scenario_id": case.scenario_id,
        "story": case.story,
        "title": case.title,
        "tags": list(case.tags),
        "data": case.data,
        "steps": [
            {
                "desc": step.description,
                "cmd": step.command,
                "expect_exit": step.expect_exit,
                "dir": step.dir,
                "expect": {check.path: check.expect for check in step.expect},
            }
            for step in case.steps
        ],
    }


def write_cases(cases: list[Case], output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    grouped: dict[str, list[Case]] = defaultdict(list)
    for case in cases:
        grouped[case.story].append(case)

    written: list[Path] = []
    for story, story_cases in sorted(grouped.items()):
        payload = {
            "story": story,
            "count": len(story_cases),
            "cases": [case_to_dict(case) for case in story_cases],
        }
        path = output_dir / f"{story}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append(path)
    return written
