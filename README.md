# Bookkeeping 核心层

个人记账应用的核心层：领域模型 + SQLite 存储 + 业务服务，**不含任何界面代码**。
桌面端（PySide6）和 Web 端（FastAPI）都可以直接搭在它上面，换界面不用动核心。

## 目录结构

```
bookkeeping/
├─ src/bookkeeping/
│  ├─ paths.py              数据目录（代码与数据分离）
│  ├─ domain/               纯业务概念，不依赖数据库
│  │  ├─ money.py           金额值对象（内部一律「分」，拒绝 float）
│  │  ├─ enums.py           收支 / 分类 / 账户类型
│  │  └─ errors.py          领域异常
│  ├─ storage/
│  │  ├─ tables.py          SQLAlchemy 表定义（结构唯一来源）
│  │  └─ database.py        建库、会话、迁移升级、备份/还原
│  ├─ services/ledger.py    账本用例：记账、转账、余额、统计
│  ├─ cli.py                命令行适配层（黑盒入口，输出 JSON）
│  └─ migrations/           Alembic 迁移脚本
├─ tests/                   pytest 单元测试
├─ qa/                      自动化测试框架（独立黑盒，见 qa/README.md）
├─ alembic.ini              迁移命令行配置
└─ pyproject.toml           依赖与工具配置
```

## 快速开始

```powershell
cd bookkeeping
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

pytest                       # 跑测试
ruff check . --fix           # 静态检查
ruff format .                # 格式化
alembic upgrade head         # 手动升级数据库结构
```

### 用工作区自带的工具链

本机没有全局 Python / Git，工具放在工作区的 `.tools/` 里（便携版，免安装）：

| 工具 | 位置 | 版本 |
|---|---|---|
| Python | `.venv`（由 LTS 运行时创建的虚拟环境） | 3.12 |
| Git（MinGit） | `.tools/git/cmd/git.exe` | 2.56.1 |

一次性把 PATH 配好：

```powershell
# cmd.exe
call scripts\dev.cmd

# PowerShell（需允许执行脚本）
. .\scripts\dev.ps1
```

如果 PowerShell 报「禁止运行脚本」，用免策略的一行替代：

```powershell
$env:Path = "$PWD\..\.tools\git\cmd;$PWD\.venv\Scripts;$env:Path"
```

> `.tools`、`.venv` 都在工作区里，不进版本库；换机器需要重新安装/重建。

## 命令行接口

核心层之上有一层薄薄的黑盒入口，既方便日常快速记账，也是自动化测试的被测对象：

```powershell
python -m bookkeeping account add --name 现金
python -m bookkeeping category add --name 餐饮 --kind expense
python -m bookkeeping expense add --amount 35.50 --date 2026-12-01 --account 现金 --category 餐饮 --note 午饭
python -m bookkeeping balance --account 现金
python -m bookkeeping summary --start 2026-12-01 --end 2026-12-31
```

约定：stdout 只有一行 JSON，stderr 只放内部异常堆栈；退出码 `0` 成功、
`2` 校验失败、`3` 引用对象不存在、`1` 内部错误。默认库路径可用
`BOOKKEEPING_DATA_DIR` 覆盖，测试就是靠它做到用例之间互不干扰。

## 自动化测试

两套，职责不同：

| 套件 | 位置 | 跑法 | 验证对象 |
|---|---|---|---|
| 单元测试 | `tests/` | `pytest` | 领域模型、服务层、迁移与备份 |
| 自动化测试 | `qa/` | `python -m qa run` | 命令行契约：回显 JSON + 退出码 |

`qa/` 是独立黑盒框架，只依赖标准库，按「故事 → 场景 → 用例」组织，
断言写成 `(预期值, 实际值)` 对比，详见 [qa/README.md](qa/README.md)。

## 数据放在哪

程序目录和数据目录严格分离，覆盖安装或卸载都不影响账目：

- 默认：`%LOCALAPPDATA%\Bookkeeping\bookkeeping.db`
- 备份：`%LOCALAPPDATA%\Bookkeeping\backups\`
- 可用环境变量 `BOOKKEEPING_DATA_DIR` / `BOOKKEEPING_DB` 覆盖（测试与便携模式用）

升级流程固定为：**先备份 → 再迁移**。`init_database()` 建成库后会执行
`alembic upgrade head`，已是最新版则不做任何事。

## 设计约定

1. **金额只用整数分**。`Money` 拒绝 `float` 入参，避免 0.1+0.2 的二进制误差。
2. **表结构只由 `storage/tables.py` 定义**，改动必须同步写一个 Alembic 迁移；
   `tests/test_schema.py` 会比较 ORM 与实际库结构，防止两边漂移。
3. **核心层不依赖界面**：服务层只抛 `ValidationError` / `NotFoundError`，
   界面层据此提示用户，不把 SQL 或会话泄漏出去。
4. **时间统一存 UTC**，展示时再转本地时区；`occurred_on` 是自然日，不带时区。

## 开发环境说明（本机沙箱）

本工作区运行在 DSH 的 Windows 沙箱中，`tempfile.mkdtemp` 用 0o700 建目录会切断
父目录继承的写权限，导致 pip / pytest 报 `PermissionError`。因此 `.venv` 内放了
`sitecustomize.py` 把 `mkdtemp` 换成继承父级权限的实现。该文件在 `.venv` 里，
已被 `.gitignore` 忽略，不影响正式打包产物。

## 下一步

界面形态（桌面 / Web）尚未确定，核心层已按「两可」实现：

- 桌面：PySide6 直接调用 `Ledger`
- Web：FastAPI 把 `Ledger` 包成接口

建议先补齐：导入/导出（CSV）、预算、多币种（可选）。
