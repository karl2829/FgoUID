

def test_bond_extra_servants_uses_alignment_gender():
    """条件含〔秩序〕〔女性〕时：逐形态能匹配，名单已收录则不重复报缺。"""
    from core import db

    ids = db.bond_bonus_ids_for_svt(503000)
    assert "2233" in ids          # 〔秩序〕且〔女性〕
    listed = {str(r["svt_id"]) for r in db.bond_bonus_servants("2233")}
    extra = {x["svt_id"] for x in db.bond_bonus_extra_servants("2233")}
    assert "503000" in listed or "503000" in extra
    assert not (listed & extra)   # 名单已收录的不应再作为 extra 重复返回
