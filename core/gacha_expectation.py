# -*- coding: utf-8 -*-
"""抽卡期望模型（公共 wiki，不读登录快照）。

数据源：``fgo.db.gacha_probability``（由 ``tools/sync_gacha_probability.py`` 从
fgo-wiki ``data/gacha_probability.json`` 同步；运行期只读）。

口径：
  * 只计算单 UP 目标从者的 N 份（5★ 1~6 份，四星 1~10 份）；
  * 每份等待时间：五星为上限 ``pity.threshold_summons``（330）的截断几何分布，四星无 330 保底；
  * N 份为 N 个独立同分布等待时间之和；分位为累计概率首次达到阈值的最小抽数；
  * 抽数包含十连的额外 1 抽；期望圣晶石按全十连取整 ``30 * E[ceil(S / total_draws)]``。
"""
from __future__ import annotations

import json
import math
import sqlite3

from .db import DB_PATH

SCHEMA_VERSION = 2
SUPPORTED_SCHEMA_VERSIONS = (1, 2)
PROBABILITIES = (0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99)
PROBABILITY_LABELS = ("10%", "25%", "50%", "75%", "90%", "95%", "99%")
TARGET_COPIES = {5: 6, 4: 10}
RARITY_LABELS = {5: "五星", 4: "四星"}
HEADERS = ("目标数量", *PROBABILITY_LABELS, "100%", "期望抽数", "圣晶石数")
FULL_COINS = 900
APPEND_SKILL_COINS = 600
LEVEL_COINS = 300
FIVE_STAR_COIN_EACH = 90
LIMITED_FOUR_COIN_EACH = 50
BOND_14_COINS = 360
BOND_15_COINS = 420


class GachaExpectationError(RuntimeError):
    """DB 未同步/契约异常时抛出，入口层回用户可读提示。"""


def parse_rarity(text: str) -> int | None:
    """解析命令参数：空/五星 → 5；四星 → 4；其他返回 None。"""
    value = (text or "").strip()
    if value in ("", "五星", "5星", "5★"):
        return 5
    if value in ("四星", "4星", "4★"):
        return 4
    return None


def _connect():
    try:
        return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise GachaExpectationError(f"数据库不可用：{exc}") from exc


def load_contract() -> dict:
    """读取同步后的全局概率契约；缺表/坏 schema 报错。"""
    con = _connect()
    try:
        row = con.execute(
            "SELECT schema_version, data FROM gacha_probability WHERE id = 1"
        ).fetchone()
    except sqlite3.Error as exc:
        raise GachaExpectationError("抽卡概率数据尚未同步，请稍后重试") from exc
    finally:
        con.close()
    if not row:
        raise GachaExpectationError("抽卡概率数据尚未同步，请稍后重试")
    try:
        schema_version = int(row[0])
    except (TypeError, ValueError):
        schema_version = 0
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise GachaExpectationError("抽卡概率数据版本不兼容，请稍后重试")
    try:
        contract = json.loads(row[1])
    except (TypeError, ValueError) as exc:
        raise GachaExpectationError("抽卡概率数据格式异常") from exc
    if not isinstance(contract, dict):
        raise GachaExpectationError("抽卡概率数据格式异常")
    return contract


def _config(contract: dict, rarity: int) -> tuple[float, int | None, int, int, int | None]:
    """从契约取 (单抽概率, 保底抽数 or None, 十连总抽数, 十连石数, 保底等价石数)。"""
    try:
        p = float(contract["pickup_rates"]["servant"][str(rarity)]["1"])
        ten = contract["summon"]["ten_pull"]
        draws = int(ten["total_draws"])
        cost = int(ten["cost_quartz"])
    except (KeyError, TypeError, ValueError) as exc:
        raise GachaExpectationError("抽卡概率数据缺少当前稀有度的单 UP 概率") from exc
    if not (0.0 < p < 1.0) or draws <= 0 or cost <= 0:
        raise GachaExpectationError("抽卡概率数据中的概率/十连参数非法")
    cap = None
    cap_cost = None
    if rarity == 5:
        try:
            pity = contract["pity"]
            if pity.get("target") != "featured_5star_servant" or pity.get("scope") != "limited_pickup":
                raise ValueError
            cap = int(pity["threshold_summons"])
            cap_cost = int(pity["equivalent_cost_quartz_at_ten_pull"])
        except (KeyError, TypeError, ValueError) as exc:
            raise GachaExpectationError("抽卡概率数据缺少五星 330 抽保底规则") from exc
        if cap <= 0 or cap_cost <= 0:
            raise GachaExpectationError("抽卡概率数据中的保底参数非法")
    return p, cap, draws, cost, cap_cost


def _capped_rows(p: float, cap: int, max_copies: int, draws: int, cost: int) -> list[dict]:
    """有 330 保底：截断几何分布的 N 重卷积。"""
    q = 1.0 - p
    pmf = [0.0] * (cap + 1)
    for t in range(1, cap):
        pmf[t] = p * (q ** (t - 1))
    pmf[cap] = q ** (cap - 1)
    single_expected = sum(t * pmf[t] for t in range(1, cap + 1))

    rows = []
    dist = [1.0]
    for n in range(1, max_copies + 1):
        new = [0.0] * (len(dist) + cap)
        for s, ps in enumerate(dist):
            if ps == 0.0:
                continue
            for t in range(1, cap + 1):
                new[s + t] += ps * pmf[t]
        dist = new
        quantiles = _quantiles_of(dist)
        rows.append({
            "copies": n,
            "quantiles": quantiles,
            "certain": cap * n,
            "expected_draws": n * single_expected,
            "expected_stones": _expected_stone_from_dist(dist, draws, cost),
        })
    return rows


def _quantiles_of(dist: list[float]) -> list[int]:
    result = []
    cdf = 0.0
    qi = 0
    for t, prob in enumerate(dist):
        cdf += prob
        while qi < len(PROBABILITIES) and cdf >= PROBABILITIES[qi] - 1e-15:
            result.append(t)
            qi += 1
        if qi >= len(PROBABILITIES):
            break
    if len(result) != len(PROBABILITIES):
        raise GachaExpectationError("概率分布无法达到目标分位")
    return result


def _expected_stone_from_dist(dist: list[float], draws: int, cost: int) -> float:
    """E[ceil(S/draws)] * cost；S 为总抽数。"""
    cdf = 0.0
    blocks = 0.0
    for s, prob in enumerate(dist):
        cdf += prob
        if s % draws == 0:
            blocks += 1.0 - cdf
    return blocks * cost


def _binom_less(t: int, n: int, p: float) -> float:
    """P(Binomial(t, p) <= n-1)，等价于 N 份目标的几何和超过 t 的概率。"""
    if t < n:
        return 1.0
    q = 1.0 - p
    total = 0.0
    for k in range(n):
        total += math.comb(t, k) * (p ** k) * (q ** (t - k))
    return min(1.0, max(0.0, total))


def _uncapped_rows(p: float, max_copies: int, draws: int, cost: int) -> list[dict]:
    """无保底：N 个几何分布之和（负二项），分位用二项尾概率计算。"""
    rows = []
    for n in range(1, max_copies + 1):
        quantiles = []
        qi = 0
        t = n
        # 99% 分位在 p=2.1%、N=10 时约 890；逐轮搜索足够快
        while qi < len(PROBABILITIES):
            cdf = 1.0 - _binom_less(t, n, p)
            while qi < len(PROBABILITIES) and cdf >= PROBABILITIES[qi] - 1e-14:
                quantiles.append(t)
                qi += 1
            t += 1
            if t > 20000:
                raise GachaExpectationError("概率分布无法达到目标分位")
        blocks = 0.0
        t = 0
        while True:
            surv = _binom_less(t, n, p)
            blocks += surv
            if surv < 1e-14:
                break
            t += draws
        rows.append({
            "copies": n,
            "quantiles": quantiles,
            "certain": None,
            "expected_draws": n / p,
            "expected_stones": blocks * cost,
        })
    return rows


def build(rarity: int, *, contract: dict | None = None) -> dict:
    """构造某稀有度的抽卡期望模型；不读登录快照。"""
    if rarity not in TARGET_COPIES:
        raise GachaExpectationError(f"不支持的稀有度：{rarity}")
    if contract is None:
        contract = load_contract()
    p, cap, draws, cost, cap_cost = _config(contract, rarity)
    max_copies = TARGET_COPIES[rarity]
    rows = (_capped_rows(p, cap, max_copies, draws, cost) if cap
            else _uncapped_rows(p, max_copies, draws, cost))
    label = RARITY_LABELS[rarity]
    pity_text = (f"{cap} 抽保底（{cap_cost} 石）" if cap else "无 330 抽保底")
    subtitle = f"目标 {max_copies} 份 · 单抽 UP {p * 100:.2f}% · {pity_text}"
    if rarity == 5:
        six_copies = 6 * FIVE_STAR_COIN_EACH
        coin_note = (
            f"满配硬币 {FULL_COINS}（5 追加技能 {APPEND_SKILL_COINS} + 120 级 {LEVEL_COINS}）："
            f"5★ 每份 {FIVE_STAR_COIN_EACH} 币，6 份 {six_copies} + 14 绊 {BOND_14_COINS} = "
            f"{six_copies + BOND_14_COINS}，故目标取 6 份。"
        )
    else:
        ten_copies = 10 * LIMITED_FOUR_COIN_EACH
        coin_note = (
            f"满配硬币 {FULL_COINS}（5 追加技能 {APPEND_SKILL_COINS} + 120 级 {LEVEL_COINS}）："
            f"限定 4★ 每份 {LIMITED_FOUR_COIN_EACH} 币，10 份 {ten_copies} + 15 绊 {BOND_15_COINS} = "
            f"{ten_copies + BOND_15_COINS}（≥{FULL_COINS}），故目标取 10 份。"
        )
    notes = [
        coin_note,
        "概率列为达到该概率的最少抽数；「100%」五星 = N×330 抽（N×900 石），四星无保底显示 —。",
        "圣晶石按全十连折算；仅计单 UP 目标，11 连保底槽按不改变目标概率计。",
    ]
    return {
        "rarity": rarity,
        "rarity_label": label,
        "title": f"抽卡期望 · {label}",
        "subtitle": subtitle,
        "pill": f"{max_copies} 个目标",
        "rate": p,
        "rate_text": f"{p * 100:.2f}%",
        "has_pity": bool(cap),
        "pity_summons": cap,
        "pity_stone_cost": cap_cost,
        "ten_pull_draws": draws,
        "ten_pull_cost": cost,
        "max_copies": max_copies,
        "probabilities": list(PROBABILITIES),
        "probability_labels": list(PROBABILITY_LABELS),
        "headers": list(HEADERS),
        "rows": rows,
        "notes": notes,
    }


def _fmt_draws(value: float) -> str:
    return f"{value:.2f}"


def _fmt_stones(value: float) -> str:
    return f"{value:.1f}"


def format_text(model: dict) -> str:
    """图片关闭/失败的降级文字表。"""
    lines = [f"【{model['title']}】", model["subtitle"],
             " | ".join(model["headers"])]
    for row in model["rows"]:
        cells = [str(row["copies"])]
        cells.extend(str(x) for x in row["quantiles"])
        cells.append("—" if row["certain"] is None else str(row["certain"]))
        cells.append(_fmt_draws(row["expected_draws"]))
        cells.append(_fmt_stones(row["expected_stones"]))
        lines.append(" | ".join(cells))
    lines.extend(("", *model["notes"]))
    return "\n".join(lines)
