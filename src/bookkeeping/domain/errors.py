"""领域异常。服务层只抛这几种，界面层据此提示用户。"""

from __future__ import annotations


class BookkeepingError(Exception):
    """所有业务异常的基类。"""


class ValidationError(BookkeepingError, ValueError):
    """输入不合法，例如金额为负、分类与收支方向不匹配。"""


class NotFoundError(BookkeepingError, LookupError):
    """引用的账户/分类/账目不存在。"""
