# -*- coding: utf-8 -*-
"""指令合并：统一入口的解析表，以及旧写法的兼容。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _src() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "commands").glob("*.py")))


def test_settings_dispatch_table_covers_all_items():
    src = _src()
    block = src[src.index("SETTING_ITEMS = {"):src.index("}", src.index("SETTING_ITEMS = {"))]
    for item in ("语言", "画质", "技能", "限频", "公告"):
        assert item in block, f"设置项缺 {item}"
    for item in ("出图", "图片", "image", "fgo_set_image"):
        assert item not in block, f"设置项已移除出图：{item}"


def test_settings_dispatch_calls_each_handler():
    src = _src()
    for fn in ("fgo_set_lang", "fgo_set_quality",
               "fgo_set_skill", "fgo_set_rate", "fgo_set_notice"):
        assert f'"{fn}"' in src or f"{fn}" in src
    assert "fgo_set_image" not in src


def test_only_unified_settings_entry_remains():
    """旧的单指令（fgo设置出图 之类）已下线，只保留 fgo设置 <项> <值>。"""
    src = _src()
    # 前缀由 Plugins(force_prefix=["fgo"]) 统一处理，注册里不再写 fgo
    for cmd in ("设置出图", "设置语言", "设置画质", "设置技能", "设置限频", "设置公告"):
        assert f'@sv.on_command("{cmd}"' not in src, f"旧指令 {cmd} 还在注册"
    assert '@sv.on_command("设置", block=True)' in src
    assert 'force_prefix=["fgo"]' in src


def test_blacklist_actions_merged():
    src = _src()
    start = src.index('@sv.on_command(("拉黑"')
    blk = src[start:]
    blk = blk[blk.index("\n", blk.index("async def fgo_block")):]   # 跳过装饰器本身
    blk = blk[:blk.index("@sv.on_command")]
    for act in ("解除", "解黑", "列表"):
        assert act in blk, f"拉黑缺动作 {act}"


def test_help_card_shows_unified_forms():
    from core import help_card

    html = help_card.help_html(help_card.help_model())
    assert "fgo设置 &lt;项&gt; &lt;值&gt;" in html
    assert "fgo拉黑" in html or "fgo问题" in html


def test_summary_strict_window_and_rebuilds_for_new_users():
    src = (ROOT / "commands" / "summary.py").read_text(encoding="utf-8")
    assert "year != open_year" in src
    assert "summary_mod.restore_model" in src
    assert "summary_mod.no_data_text" in src
    assert "resolve_year" not in src
    assert "游戏只在当年度同步时保留明细" not in src
    assert "可以看今年的" not in src


def test_sync_archives_previous_year_for_new_user_in_window():
    src = (ROOT / "commands" / "runtime.py").read_text(encoding="utf-8")
    assert '_summary_mod.window_year()' in src
    assert 'meta["prev_model"] = tmp' in src
    assert 'old_model is None or old_year > open_year' in src


def test_logout_clears_session():
    """fgo登出 必须把会话一起作废，否则再 fgo登录 会被「仍然有效」挡住。"""
    src = _src()
    start = src.index('async def fgo_logout')
    body = src[start:start + 900]
    assert "_drop_session(qq)" in body
    assert "_PENDING_CONFIRM.pop(qq" in body


def test_region_parse_from_confirm_text():
    """fgo确认 后面能指定区服；不写就自动探测。"""
    from core.parsing import parse_region

    assert parse_region("") == ""
    assert parse_region("苹果") == "ios"
    assert parse_region("ios") == "ios"
    assert parse_region("安卓") == "android"
    assert parse_region("渠道") == "uo"
    assert parse_region("随便") == ""


def test_confirm_accepts_region_argument():
    """fgo确认 苹果 也要能触发（用 on_command，不是 on_fullmatch）。"""
    src = _src()
    assert '@sv.on_command(("确认", "继续", "登录确认", "登陆确认"), block=True)' in src
    assert '@sv.on_fullmatch(("确认"' not in src


def test_refresh_can_finish_interrupted_first_sync():
    """没有档案但有授权时，fgo刷新 要走全量同步并顺手绑定，而不是让用户再发一次 fgo刷新。"""
    src = _src()
    start = src.index("async def fgo_refresh")
    end = src.index('@sv.on_fullmatch(("登录"', start)
    body = src[start:end]
    assert "first = not account" in body
    assert "_refresh_job" in body
    # 后台刷新函数现在在 commands/runtime.py（同样包含在拼接源码中）
    assert "profile_store.bind(" in src
    assert "直接发 fgo刷新 继续" not in body


def test_teams_count_argument_range():
    """fgo阵容 数字：1~8 控制数量，默认 4；不再有翻页。"""
    src = _src()
    assert "TEAMS_PER_PAGE = 4" in src
    assert "TEAMS_MIN, TEAMS_MAX = 1, 8" in src
    assert "per_page = max(TEAMS_MIN, min(" in src
    assert "下一页" not in src.split("async def fgo_teams")[1][:1200]


def test_alias_shortcut_keeps_set_no():
    """fgo玛修 2 走别名捷径时必须把套号带过去（否则多形态/多宝具永远出第 1 套）。"""
    src = _src()
    start = src.index("if alias_store.find(scope, query) or alias_targets(query)")
    chunk = src[start:start + 400]
    call = chunk[chunk.index("_reply_matches("):]
    call = call[:call.index(")") + 1]
    assert "set_no=set_no" in call, call


def test_entity_queries_no_candidate_list():
    """实体名称多命中不再列候选：统一走默认（从者>礼装>御主衣服、本体最低编号）。"""
    src = _src()
    for retired in (
        "candidate_text",
        "_entity_rows",
        "个候选，请写清楚",
        "匹配到 {total} 条",
        "有 {len(rows)} 张礼装",
        "有 {len(rows)} 件御主衣服",
        "位从者，请写全名",
    ):
        assert retired not in src, retired
    assert "searcher.pick_default" in src
    assert "searcher.pick_default_row" in src
    assert "is_override_alias" in src


def test_servant_class_split_uses_real_parser():
    """fgo玉藻前 术 这种「名字+职阶」两段式，解析器在 core/db.py；别再 import core.card。"""
    src = _src()
    assert "from .core.card import parse_servant_query" not in src
    assert "parse_servant_query" in src


def test_parse_servant_query_returns_three_values():
    """fgo_any 里「名字+职阶」拆分要按 3 元组接（名字/职阶/星级），别按 2 元组解包。"""
    from core.db import parse_servant_query

    nm, cls, star = parse_servant_query("术 玉藻前")
    assert nm and cls == "caster" and star is None


def test_space_dispatch_covers_lineup():
    """fgo 阵容 1001 6（前缀后多空格）要能分发回 阵容 指令。"""
    src = _src()
    start = src.index("_SPACE_CMD = {")
    block = src[start:src.index("_SPACE_TOKENS", start)]
    assert '"阵容": "fgo_teams"' in block
    assert '"从者": "fgo_servant"' in block
    assert '"我的羁绊": "fgo_bond_level_list"' in block
    assert '"我的通关": "fgo_my_quests"' in block
    assert '"我的free本": "fgo_my_quests"' in block
    assert '@sv.on_command(" ", block=False)' in src


def test_full_chinese_class_names_parse():
    from core.db import parse_servant_query

    for word, cls in (("伪装者", "pretender"), ("裁定者", "ruler"),
                      ("月之癌", "mooncancer"), ("降临者", "foreigner"),
                      ("他人格", "alterego"), ("暗杀者", "assassin"), ("盾兵", "shielder")):
        nm, c, _ = parse_servant_query(f"{word} 所罗门")
        assert c == cls, word


def test_year_pick_config_exists():
    """年度自选：国服五次可自选机会（2000万/6周年永久/FSN/3000万/1亿），并记录可选范围。"""
    import json
    from pathlib import Path

    p = Path(__file__).resolve().parent.parent / "overrides" / "year_pick.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    expected = {
        "2021": (25, "2000万下载"),
        "2022": (32, "六周年"),
        "2024": (7, "Fate/stay night"),
        "2025": (41, "3000万下载"),
        "2026": (43, "1亿下载"),
    }
    for year, (n, campaign) in expected.items():
        y = d.get(year) or {}
        assert isinstance(y, dict) and int(y.get("count") or 0) == 1
        assert y.get("start") and campaign in str(y.get("campaign") or "")
        assert len(y.get("eligible") or []) == n
    assert d["2022"].get("end") == "" and d["2022"].get("permanent") is True
    assert 100100 in d["2024"]["eligible"]
    assert 200100 in d["2024"]["eligible"]
    assert d["2026"].get("end")
    assert 2801200 in (d["2026"].get("gift_servants") or [])
    assert 2801200 not in (d["2026"].get("eligible") or [])


def test_login_shows_all_records_by_default():
    """扫码登录成功后默认发「全部抽卡记录」卡，而不是当年记录。"""
    src = _src()
    i = src.index("async def _login_sync_job")
    body = src[i:i + 6000]
    assert 'userprofile_load(account, "all")' in body
    assert "已导出全部抽卡记录" in body


def test_login_sync_send_uses_bot_not_self_recursion():
    """回归：登录同步里的 _send 必须调用 bot.send，不能递归调用自己。"""
    src = _src()
    i = src.index("async def _login_sync_job")
    body = src[i:src.index("def get_year_span", i)]
    assert "await bot.send(payload)" in body
    assert "await _send(payload)\n        except" not in body

def test_import_defaults_to_all_records_and_has_help():
    """导入成功后默认发「全部抽卡记录」卡；fgo导入帮助 返回步骤。"""
    src = _src()
    i = src.index("async def fgo_import(")
    body = src[i:src.index('@sv.on_fullmatch(("日常"', i)]
    assert 'userprofile_load(account, "all")' in body
    assert '_summon_text(all_model, "all")' in body
    assert '_summon_text(model, "year")' not in body
    assert "IMPORT_HELP_TEXT" in body
    hstart = src.index("IMPORT_HELP_TEXT = (")
    help_text = src[hstart:src.index("\nHELP_TEXT = (", hstart)]
    for needle in ("toplogin", "ac.php", "/message", "私聊", "已收到文件",
                   "fgo导入", "全部抽卡记录", "fgo登录"):
        assert needle in help_text, needle
    hstart = src.index("\nHELP_TEXT = (", hstart)
    assert "fgo导入帮助" in src[hstart:src.index("@sv.on_fullmatch", hstart)]


def test_art_command_registered_and_routed():
    src = _src()
    assert '@sv.on_command("立绘", block=True)' in src
    assert 'query.endswith("立绘")' in src
    assert 'name.endswith("立绘")' in src
    assert "async def _send_servant_art" in src
    block = src[src.index("KNOWN_SUBCOMMANDS = ("):src.index(")", src.index("KNOWN_SUBCOMMANDS = ("))]
    assert '"立绘"' in block


def test_split_quest_servant_keeps_class_word_for_schedule_variant():
    from core import parsing
    assert parsing.parse_class_filter("骑") == "rider"
    src = _src()
    start = src.index("def _split_quest_servant(")
    body = src[start:start + 1200]
    assert "parse_class_filter(parts[-1])" in body


def test_team_lookup_network_calls_use_to_thread():
    src = _src()
    assert "await asyncio.to_thread(chaldea.grand_quest, qpart)" in src
    assert "await asyncio.to_thread(chaldea.search_next_quests, qpart)" in src


def test_notice_test_requires_admin():
    src = _src()
    assert '@sv.on_fullmatch(("公告测试", "推送测试"), block=True)\n@admin_only' in src

def test_profile_accepts_my_archive_alias():
    src = _src()
    assert '("档案", "我的档案", "御主档案")' in src
    assert '"我的档案": "fgo_profile"' in src
    assert '"我的": "fgo_profile"' not in src


def test_gacha_rank_alias_and_known_subcommands():
    """fgo抽卡排行 / fgo抽卡群排行 都注册，并纳入 fgo_any 内置命令跳过表。"""
    src = _src()
    assert '@sv.on_command(("抽卡排行", "抽卡群排行"), block=True)' in src
    block = src[src.index("KNOWN_SUBCOMMANDS = ("):
                src.index(")", src.index("KNOWN_SUBCOMMANDS = ("))]
    assert '"抽卡排行"' in block and '"抽卡群排行"' in block
    space = src[src.index("_SPACE_CMD = {"):src.index("_SPACE_TOKENS", src.index("_SPACE_CMD = {"))]
    assert '"抽卡排行": "fgo_gacha_rank"' in space
    assert '"抽卡群排行": "fgo_gacha_rank"' in space


def test_year_rebuild_attached_only_to_year_cards_and_text_has_labels():
    """年卡命令链路：非全部模式挂侧车；全部记录不带重建摘要。"""
    src = _src()
    i = src.index("async def _send_summon_card")
    body = src[i:src.index("def userprofile_load", i)]
    assert 'if mode != "all":' in body
    assert "year_rebuild.load(uid)" in body
    assert "年度重建（" not in src
    assert "display_confirmed" in src and "display_inferred" in src
    assert "history_model" in src and "_historical_rebuild" in src
    gsrc = (ROOT / "commands" / "gacha_history.py").read_text(encoding="utf-8")
    assert "data['window']['five']" in gsrc
    assert "年度重建" not in gsrc
