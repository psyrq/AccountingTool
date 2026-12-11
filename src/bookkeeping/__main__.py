"""让 `python -m bookkeeping` 可直接调用命令行接口。"""

from __future__ import annotations

from bookkeeping.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
