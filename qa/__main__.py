"""测试框架的命令行入口：``python -m qa <命令>``。

命令：
    stories            列出用户故事
    scenarios          列出场景，以及每个场景能展开出几个用例
    generate           把场景展开成具体用例，写入 cases/generated/
    cases              列出当前可执行的用例
    run                执行用例并断言回显
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys

from qa.framework.generator import write_cases
from qa.framework.model import Case, load_scenarios
from qa.framework.report import print_case, print_summary, summarize, write_json_report
from qa.framework.runner import CaseRunner
from qa.framework.settings import GENERATED_DIR, REPORT_DIR, SCENARIO_DIR, STORY_DIR


def _load_cases(story: str | None = None) -> list[Case]:
    scenarios = load_scenarios(SCENARIO_DIR)
    cases: list[Case] = []
    for scenario in scenarios:
        if story and scenario.story != story:
            continue
        cases.extend(scenario.expand())
    return cases


def _story_titles() -> dict[str, str]:
    titles: dict[str, str] = {}
    for path in sorted(STORY_DIR.glob("*.md")):
        parts = path.stem.split("-")
        story_id = "-".join(parts[:2]) if len(parts) >= 2 else path.stem
        first_line = ""
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("#"):
                first_line = line.lstrip("#").strip()
                break
        titles[story_id] = first_line or path.stem
    return titles


def cmd_stories(_args: argparse.Namespace) -> int:
    titles = _story_titles()
    if not titles:
        print("还没有故事文件（qa/stories/*.md）")
        return 0
    for story_id, title in titles.items():
        print(f"{story_id:<12} {title}")
    return 0


def cmd_scenarios(args: argparse.Namespace) -> int:
    scenarios = load_scenarios(SCENARIO_DIR)
    if args.story:
        scenarios = [item for item in scenarios if item.story == args.story]
    if not scenarios:
        print("没有匹配的场景")
        return 0
    for scenario in scenarios:
        count = len(scenario.expand())
        print(f"{scenario.id:<14} [{scenario.story}] {scenario.title}  → {count} 个用例")
        if args.verbose and scenario.design:
            print(f"               设计说明: {scenario.design}")
    print(f"\n共 {len(scenarios)} 个场景，展开 {sum(len(s.expand()) for s in scenarios)} 个用例")
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    cases = _load_cases(args.story)
    if not cases:
        print("没有可生成的用例")
        return 1
    written = write_cases(cases, GENERATED_DIR)
    print(f"已生成 {len(cases)} 个用例，写入 {len(written)} 个文件：")
    for path in written:
        print(f"  {path.relative_to(GENERATED_DIR.parent.parent)}")
    return 0


def cmd_cases(args: argparse.Namespace) -> int:
    cases = _load_cases(args.story)
    for case in cases:
        print(f"{case.id:<18} [{case.story}] {case.title}  ({len(case.steps)} 步)")
    print(f"\n共 {len(cases)} 个用例")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    cases = _load_cases(args.story)
    if args.case:
        cases = [item for item in cases if item.id == args.case or item.id.startswith(args.case)]
    if args.tag:
        cases = [item for item in cases if args.tag in item.tags]
    if not cases:
        print("没有匹配的用例")
        return 1

    runner = CaseRunner(step_timeout=args.timeout)
    results = []
    for case in cases:
        result = runner.run(case)
        results.append(result)
        print_case(result)
        if not result.ok and args.fail_fast:
            print("\n(fail-fast：遇到失败即停止)")
            break

    print_summary(results)
    stats = summarize(results)

    report_path = REPORT_DIR / "latest.json"
    write_json_report(
        results,
        report_path,
        meta={"story": args.story, "case": args.case, "tag": args.tag},
    )
    print(f"报告: {report_path}")

    if args.json:
        print(json.dumps(stats, ensure_ascii=False))
    return 0 if stats["failed"] == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="qa", description="记账项目自动化测试框架（黑盒 CLI）")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("stories", help="列出用户故事")

    scenarios = sub.add_parser("scenarios", help="列出测试场景")
    scenarios.add_argument("--story")
    scenarios.add_argument("-v", "--verbose", action="store_true")

    generate = sub.add_parser("generate", help="展开并生成具体用例")
    generate.add_argument("--story")

    cases = sub.add_parser("cases", help="列出用例")
    cases.add_argument("--story")

    run = sub.add_parser("run", help="执行用例")
    run.add_argument("--story")
    run.add_argument("--case", help="按 id 或前缀筛选")
    run.add_argument("--tag")
    run.add_argument("--timeout", type=float, default=60.0)
    run.add_argument("--fail-fast", action="store_true")
    run.add_argument("--json", action="store_true", help="额外输出机器可读汇总")
    return parser


HANDLERS = {
    "stories": cmd_stories,
    "scenarios": cmd_scenarios,
    "generate": cmd_generate,
    "cases": cmd_cases,
    "run": cmd_run,
}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    return HANDLERS[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
