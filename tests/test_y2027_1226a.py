"""2027.1.1. 시행 조세특례제한법 개정(법률 제22152호) 안내 — 창업감면 권역별 감면율, 특별세액감면, 통합고용, 연구·인력개발비."""
from korean_tax_mcp import employment_requirements as E
from korean_tax_mcp import rnd_requirements as R
from korean_tax_mcp import sme_incentives as S


def test_startup_2027_rate_is_not_2026_table():
    r = S.guide(founded_on="20270102", region="수도권 밖", youth=False, industry="제조업")["창업중소기업 세액감면"]
    assert r["해당"] == "확인 필요" and "감면율" not in r and "4권역 70%" in str(r["확인할 것"]) and "부칙 제1조·제40조" in str(r["근거"])
    r = S.guide(founded_on="20261231", region="수도권 밖", youth=False, industry="제조업")["창업중소기업 세액감면"]
    assert r["해당"] == "해당" and r["감면율"] == "50%"


def test_startup_2027_youth_in_overconcentration_area():
    r = S.guide(founded_on="20270102", region="수도권과밀억제권역", youth=True, industry="제조업")["창업중소기업 세액감면"]
    assert r["해당"] == "해당" and r["감면율"] == "50%" and "부칙 제1조·제40조" in str(r["근거"])
    r = S.guide(founded_on="20270102", region="수도권과밀억제권역", youth=False, industry="제조업")["창업중소기업 세액감면"]
    assert r["해당"] == "확인 필요" and "1권역에서 제외" in str(r["확인할 것"])


def test_rate_table_splits_2027():
    when = [x["창업 시기"] for x in S.RATE_TABLE]
    assert "2026.1.1.~2026.12.31." in when and "2027.1.1.~2027.12.31." in when


def test_venture_confirmed_after_2027_follows_new_rule():
    r = S.guide(founded_on="20260301", region="수도권과밀억제권역", youth=False, industry="제조업", venture_confirmed_on="20270501")
    v = r["창업벤처중소기업"]
    assert v["해당"] == "확인 필요" and "4권역 80%" in v["감면"] and "제6조제2항" not in str(v["근거"]) and "부칙 제1조·제40조" in str(v["근거"])
    v = S.guide(founded_on="20270102", region="수도권 밖", youth=False, industry="제조업")["창업벤처중소기업"]
    assert v["해당"] == "확인 필요" and "4권역 80%" in v["감면"] and "제6조제2항" not in str(v["근거"])
    v = S.guide(founded_on="20260301", region="수도권과밀억제권역", youth=False, industry="제조업")["창업벤처중소기업"]
    assert "제6조제2항" in str(v["근거"]) and "부칙 제40조제2항" in v["2027.1.1. 이후 확인분"]
    v = S.guide(founded_on="20240301", region="수도권과밀억제권역", youth=False, industry="제조업", venture_confirmed_on="20270501")["창업벤처중소기업"]
    assert v["해당"] == "대상 아님"
    r = S.guide(founded_on="20240301", region="수도권과밀억제권역", youth=False, industry="제조업", venture_confirmed_on="20260501")
    assert "2027.1.1. 이후 확인분" not in r["창업벤처중소기업"]


def test_special_reduction_2027_note():
    r = S.guide(founded_on="20200301", region="수도권", industry="제조업", size="중기업")["중소기업 특별세액감면"]
    note = r["2027.1.1. 이후 개시하는 과세연도"]
    assert "15%" in note["달라지는 것"][0] and "부칙 제2조제1항" in note["적용"]
    assert "2027.1.1. 이후 개시하는 과세연도" in S.guide()["중소기업 특별세액감면"]
    assert "4권역 80%" in S.guide()["창업벤처중소기업"]["2027.1.1. 이후 확인분"]


def test_employment_2027():
    r = E.guide(year=2027)
    assert r["error"] and "중소기업·중견기업" in r["2027.1.1. 시행 개정"] and "2017년 이전" not in str(r["문제"])
    assert "2027.1.1. 시행 개정" in E.guide(year=2026, credit="통합고용", size="일반")
    assert "2027.1.1. 시행 개정" not in E.guide(year=2025, credit="통합고용", size="일반")
    assert "2017년 이전" in str(E.guide(year=2010)["문제"])
    assert "2028.12.31." in E.guide(year=2030)["2027.1.1. 시행 개정"] and "2028.12.31." not in r["2027.1.1. 시행 개정"]


def test_rnd_2027():
    assert "지방우대권역" in str(R.guide(year=2027)) and "지방우대권역" in R.guide(year=2026)["2027.1.1. 시행 개정"]
    assert "2027.1.1. 시행 개정" not in R.guide(year=2025)
