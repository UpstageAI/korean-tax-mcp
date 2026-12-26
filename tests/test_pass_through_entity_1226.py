"""foreign_pass_through_entity_guide — 신청·신고일 경계(2023.1.1.), 요건별 판정, 효과·포기. 네트워크 호출 없음."""
from korean_tax_mcp import pass_through_entity as P

OK = dict(investor="내국법인", entity_form="외국법인", established_abroad=True, investors_directly_liable=True, applied=True,
          tiered=False, still_meets_requirements=True)


def _row(r, item):
    return next(x for x in r["판정"] if x["항목"] == item)


def test_summary_and_errors():
    r = P.guide()
    assert len(r["요건"]) == 3 and "한계" in r
    assert "error" in P.guide("2024-13-01") and "error" in P.guide("2027-01-01")
    assert "error" in P.guide("2024-01-01", investor="개인") and "error" in P.guide("2024-01-01", entity_form="신탁")


def test_start_date_boundary():
    r = P.guide("2022-12-31", **OK)
    assert r["결론"].startswith("해당 없음") and "부칙 제19191호 제1조·제5조" in r["판정"][0]["근거"]
    assert "벌칙 적용에 종전 제34조의2" in r["판정"][0]["사유"]
    assert P.guide("2023-01-01", **OK)["결론"].startswith("적용")


def test_requirements_each():
    assert P.guide("2024-03-31", **(OK | {"investor": "비거주자·외국법인"}))["결론"].startswith("적용 안 됨")
    assert P.guide("2024-03-31", **(OK | {"established_abroad": False}))["결론"].startswith("적용 안 됨")
    assert P.guide("2024-03-31", **(OK | {"applied": False}))["결론"].startswith("적용 안 됨")
    r = P.guide("2024-03-31", **(OK | {"investors_directly_liable": False, "no_tax_on_anyone": False}))
    assert r["결론"].startswith("적용 안 됨") and r["효과"] == []
    # 개인·법인 소득 전부에 과세하지 않는 나라면 출자자 직접 납세의무로 봄(시행령 제70조의2제1항)
    r = P.guide("2024-03-31", **(OK | {"investors_directly_liable": None, "no_tax_on_anyone": True}))
    assert _row(r, "현지 세법상 출자자 직접 납세의무")["판정"] == "충족"
    # 투자신탁등은 내국법인으로 봄(제5항)
    assert _row(P.guide("2024-03-31", **(OK | {"investor": "투자신탁등"})), "신청할 수 있는 출자자")["판정"] == "충족"
    r = P.guide("2024-03-31")
    assert r["결론"].startswith("확인 필요") and len(r["확인 필요"]) == 5


def test_effects_and_withdrawal():
    r = P.guide("2025-05-31", **OK)
    bases = [e["근거"] for e in r["효과"]]
    assert bases[0] == "제34조의2제2항" and "제34조의2제9항" in bases and any("제70조의2제9항" in b for b in bases)
    assert _row(r, "포기")["판정"] == "해당 없음"
    assert _row(P.guide("2025-05-31", **(OK | {"still_meets_requirements": False})), "포기")["판정"] == "해당"
    s = _row(P.guide("2025-05-31", **(OK | {"tiered": True})), "적용 신청")["사유"]
    assert "이어진 국외투과단체 전부를 신청한 것으로 봄" in s and "신청 기한은 대조한 문언에서 찾지 못함" in s


def test_requirements_lost_and_exclusion():
    r = P.guide("2025-01-01", **(OK | {"still_meets_requirements": False}))
    assert r["결론"].startswith("요건 상실") and _row(r, "포기")["판정"] == "해당"
    r = P.guide("2025-01-01", **(OK | {"tiered": True, "exclusion_filed": True}))
    assert "제6항 단서" in _row(r, "적용 신청")["사유"]
    r = P.guide("2025-01-01", **(OK | {"exclusion_filed": True}))
    assert any("exclusion_filed" in c for c in r["확인 필요"])
    # 두 직접 납세의무 입력이 함께 참이어도 충족
    r = P.guide("2025-01-01", **(OK | {"no_tax_on_anyone": True}))
    assert _row(r, "현지 세법상 출자자 직접 납세의무")["판정"] == "충족"
