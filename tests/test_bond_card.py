

def test_bond_extra_servants_uses_alignment_gender():
    """条件含〔秩序〕〔女性〕时：逐形态能匹配，名单已收录则不重复报缺。"""
    from core import db

    ids = db.bond_bonus_ids_for_svt(503000)
    assert "2233" in ids          # 〔秩序〕且〔女性〕
    listed = {str(r["svt_id"]) for r in db.bond_bonus_servants("2233")}
    extra = {x["svt_id"] for x in db.bond_bonus_extra_servants("2233")}
    assert "503000" in listed or "503000" in extra
    assert not (listed & extra)   # 名单已收录的不应再作为 extra 重复返回


def test_two_shi_costume_forms_use_single_marker_four():
    """两仪式兽科：三套简易灵衣是同一种非阶段组合，头像只挂 ④，图例展开全部。"""
    from core import bond_card

    pages = bond_card.pages_for("1949", show_all=True)
    row = next(r for page in pages for _, rows in page for r in rows
               if r["name"] == "两仪式")
    assert len(row["form_labels"]) == 3
    html = bond_card._sec_html("剑士", [row])
    assert '<div class="fm">④</div>' in html
    assert "①②" not in html
    assert "战斗形象「简易灵衣：斩首兔女郎（第一再临）」" in html
    assert "战斗形象「简易灵衣：斩首兔女郎（第三再临）」" in html
