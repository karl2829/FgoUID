

def test_bond_extra_servants_uses_alignment_gender():
    """条件含〔秩序〕〔女性〕时，要能用阵营+性别匹配到（山鲁佐德这类 wiki 漏项）。"""
    from core import db

    ids = db.bond_bonus_ids_for_svt(503000)
    assert "2233" in ids          # 〔秩序〕且〔女性〕
    extra = {x["svt_id"] for x in db.bond_bonus_extra_servants("2233")}
    assert "503000" in extra
