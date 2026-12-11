# 自动化测试框架（qa/）

一个**与被测项目解耦**的黑盒自动化测试框架：只通过命令行驱动软件，
解析 stdout 的 JSON 回显，对「预期值 / 实际值」做断言。

- 仅依赖 Python 标准库，不需要 pytest，也不 import `src/bookkeeping` 的任何模块
- 测试对象是 `python -m bookkeeping`（见 `src/bookkeeping/cli.py`）
- 设计主线：**故事（Story）→ 场景（Scenario）→ 用例（Case）**

## 目录结构

```
qa/
├─ stories/            用户故事 + 验收标准（Markdown，给人看的）
├─ scenarios/          测试场景（JSON，可带数据表，是唯一事实来源）
├─ cases/generated/    由场景展开出的具体用例（JSON，落盘供评审）
├─ framework/          框架实现（模型、执行器、断言、报告、生成器）
├─ .runs/              运行时数据目录（每个用例一份独立数据库，已忽略）
├─ reports/            最近一次运行的 JSON 报告（已忽略）
└─ __main__.py         命令行入口
```

## 命令

```powershell
python -m qa stories                     # 列出故事
python -m qa scenarios [-v] [--story S]  # 列出场景及展开后的用例数
python -m qa generate [--story S]        # 场景 → 用例，写入 cases/generated/
python -m qa cases [--story S]           # 列出可执行用例
python -m qa run [--story S] [--case ID] [--tag T] [--fail-fast] [--json]
```

`run` 的退出码：全部通过 `0`，有失败 `1`——可直接用于 CI。

## 三层模型

| 层 | 回答的问题 | 载体 | 谁看 |
|---|---|---|---|
| Story | 用户要什么、怎样算做对了 | `stories/*.md` | 产品 / 开发 / 测试 |
| Scenario | 用哪条业务路径来验证某条验收标准 | `scenarios/*.json` | 测试 |
| Case | 具体执行哪几条命令、断言哪些字段 | `cases/generated/*.json` | 机器 |

一个场景可以通过 `data` 数据表展开成多个用例，例如「非法金额被拒绝」用
`0 / -1 / abc` 三行数据，得到三个边界用例，而步骤只写一遍。

## 场景文件格式

```json
{
  "story": "STORY-001",
  "scenarios": [
    {
      "id": "SC-001-02",
      "title": "记录收入后余额增加",
      "design": "AC-2：收入为正、余额增加",
      "given": ["账户「现金」已创建"],
      "tags": ["money", "boundary"],
      "data": [
        { "label": "整千", "amount": "8000", "shown": "8000.00", "cents": 800000 }
      ],
      "steps": [
        {
          "desc": "记录 {amount} 元收入",
          "cmd": "income add --amount {amount} --date 2026-12-10 --account 现金 --category 工资",
          "expect_exit": 0,
          "expect": {
            "ok": true,
            "transaction.amount": "{shown}",
            "transaction.amount_cents": "{cents}"
          }
        }
      ]
    }
  ]
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `story` | 是 | 所属故事 ID，与 `stories/` 文件名前缀一致 |
| `id` / `title` | 是 | 场景编号与标题 |
| `design` | 否 | 这条场景验证的是哪条验收标准，便于评审 |
| `given` | 否 | 前置条件描述（不参与执行，只作说明） |
| `data` | 否 | 数据表；有 `data` 时按行展开成多个用例 |
| `steps[].cmd` | 是 | 命令参数（**不含** `bookkeeping` 前缀） |
| `steps[].expect_exit` | 否 | 预期退出码，默认 0 |
| `steps[].expect` | 否 | `{点号路径: 预期值}`，逐条断言 |
| `steps[].dir` | 否 | 数据目录分组名，默认 `default`；用于验证隔离 |
| `tags` | 否 | 便于 `--tag` 过滤 |

## 断言机制

- **路径寻址**：`transaction.amount_cents`、`accounts.1.name`、`by_category.餐饮`
- **严格类型**：`3550` 不等于 `"3550"`，`1` 不等于 `true`，避免假通过
- **退出码也是断言**：`<exit_code>` 会作为一条检查项参与比较
- **空回显 / 非法 JSON**：直接判失败并给出原因，不会静默跳过
- **失败即停**：用例内某一步失败后，后续步骤不再执行（前置状态已不可信）

失败输出示例：

```
[FAIL] SC-999-01  自检：故意写错的预期值必须被判失败
       第 1 步: 创建现金账户
         命令: bookkeeping account add --name 现金
         - 断言 account.name
            预期: '错误的名字'
            实际: '现金'
         回显: {"ok": true, "account": {"id": 1, "name": "现金", "kind": "cash"}}
```

## 数据隔离与可重复执行

- 每个用例分配独立数据目录 `qa/.runs/<用例ID>/default/data`
  （通过 `BOOKKEEPING_DATA_DIR` 注入，被测程序无需感知）
- 用例开始前会清空该目录，因此**同一套用例可以反复跑**，结果稳定
- 同一步骤里用 `"dir": "alt"` 可以切到第二个数据目录，用来验证隔离性

## 报告

每次 `run` 覆盖写 `qa/reports/latest.json`，包含汇总、每个用例的每一步、
每条断言的预期值与实际值、原始回显与 stderr，便于排查与归档。

## 新增一个测试的流程

1. 在 `stories/` 写故事与验收标准（一条 AC 一条，可判定对错）
2. 在 `scenarios/` 为每条 AC 写场景；边界值放进 `data` 表
3. `python -m qa generate` 生成用例，人工看一眼 `cases/generated/`
4. `python -m qa run --story STORY-00X` 跑通
5. 提交时把 `stories/`、`scenarios/`、`cases/generated/` 一起提交

## 设计取舍

- **为什么黑盒**：测试只依赖 CLI 契约（stdout JSON + 退出码）。
  核心层重构、换数据库、换界面都不会让这些用例失效；反过来，
  一旦契约被破坏，测试会立刻失败。
- **为什么不直接用 pytest**：pytest 适合验证函数，这里的验证对象是
  「进程 + 回显 + 退出码」；自建执行器能把场景、数据表、报告串成一条线，
  并且不把测试依赖塞进开发用的虚拟环境。
- **已知限制**：每次命令都会执行一次数据库迁移（约 0.5s），
  整套 19 个用例约 90s；用例覆盖的是命令行接口，不覆盖将来的桌面/Web 界面。
