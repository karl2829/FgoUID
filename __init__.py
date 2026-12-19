"""FGOUID — FGO 查询插件（GsCore 指令版）。

指令实现按 docs/modules 的模块归属拆分在 commands/；
本文件只负责按文档模块加载，并在最后按原顺序完成指令注册。
"""

from .commands import runtime as _runtime  # noqa: F401

from .commands import wiki_data as _mod_wiki_data  # noqa: F401
from .commands import alias as _mod_alias  # noqa: F401
from .commands import bond_bonus as _mod_bond_bonus  # noqa: F401
from .commands import gacha_event as _mod_gacha_event  # noqa: F401
from .commands import material_drop as _mod_material_drop  # noqa: F401
from .commands import chaldea as _mod_chaldea  # noqa: F401
from .commands import login_import as _mod_login_import  # noqa: F401
from .commands import gacha_history as _mod_gacha_history  # noqa: F401
from .commands import profile as _mod_profile  # noqa: F401
from .commands import fun as _mod_fun  # noqa: F401
from .commands import summary as _mod_summary  # noqa: F401
from .commands import settings as _mod_settings  # noqa: F401
from .commands import ops as _mod_ops  # noqa: F401
from .commands import search_routing as _mod_search_routing  # noqa: F401

_runtime.flush_registrations()
