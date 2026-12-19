"""FGOUID — FGO 查询插件（GsCore 指令版）。

指令实现按模块拆分在 commands/；本文件只负责按原注册顺序装配。
"""

from .commands import runtime as _runtime  # noqa: F401
from .commands import help as _mod_help  # noqa: F401
from .commands import admin as _mod_admin  # noqa: F401
from .commands import wiki as _mod_wiki  # noqa: F401
from .commands import teams as _mod_teams  # noqa: F401
from .commands import fun_settings as _mod_fun_settings  # noqa: F401
from .commands import personal as _mod_personal  # noqa: F401
from .commands import ops as _mod_ops  # noqa: F401
from .commands import login as _mod_login  # noqa: F401
from .commands import records as _mod_records  # noqa: F401
from .commands import misc as _mod_misc  # noqa: F401
