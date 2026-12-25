"""시기 규칙표(2026-12-25): 납세의무 확정, 제척기간·시효 기산일, 빠진 성립 줄, 지방세 성립, 부가가치세 과세기간·신고기한.

조문 원문(국세기본법 제21조·제22조·제27조, 시행령 제12조의3, 지방세기본법 제34조, 부가가치세법 제5조·제48조~제50조·제59조·제66조·제67조,
시행령 제7조·제28조~제30조·제107조)과 대조한 줄만 넣었다.
"""
import asyncio
import json

from korean_tax_mcp import timing_rules as T
from korean_tax_mcp.server import mcp


def _item(item, **kw):
    rows = [r for r in T.lookup(**kw)["규칙"] if r["항목"] == item]
    assert len(rows) == 1, item
    return rows[0]


def _one(**kw):
    rows = T.lookup(**kw)["규칙"]
    assert len(rows) == 1, [r["항목"] for r in rows]
    return rows[0]


def test_fixed_by_return_lists_the_nine_taxes_and_the_proviso():
    r = _one(kind="납세의무 확정", keyword="신고로")
    for tax in ("소득세", "법인세", "부가가치세", "개별소비세", "주세", "증권거래세", "교육세", "교통·에너지·환경세", "종합부동산세"):
        assert tax in r["정의"]
    assert "상속세" not in r["정의"] and "결정·경정" in r["예외"] and r["근거"].endswith("제22조제2항")


def test_inheritance_and_gift_tax_are_fixed_by_government_decision():
    r = _item("정부 결정으로 확정되는 국세", kind="납세의무 확정")
    assert "상속세·증여세" in r["정의"] and r["근거"].endswith("제22조제3항")
    assert "정부가 결정하는 때에 확정(제22조제3항)" in _one(kind="납세의무 성립", keyword="상속세")["여기서 기산"]


def test_fixed_on_arising_matches_article_22_4():
    d = _one(kind="납세의무 확정", keyword="성립과 동시")["정의"]
    for word in ("인지세", "원천징수하는 소득세·법인세", "납세조합", "중간예납하는 법인세", "지정납부기한 후"):
        assert word in d
    assert "중간예납하는 소득세" not in d   # 제22조제4항제4호는 법인세만


def test_assessment_period_start_excludes_interim_and_preliminary_deadlines():
    rows = [r for r in T.lookup(kind="부과제척기간 기산일")["규칙"] if r["세목"] == "공통"]      # 지방세 줄은 test_local_tax_1225.py
    assert [r["근거"][-12:] for r in rows] == ["제12조의3제1항제1호", "제12조의3제1항제2호", "제12조의3제2항제1호", "제12조의3제2항제2호", "제12조의3제2항제3호"]
    assert "중간예납·예정신고기한과 수정신고기한" in rows[0]["예외"]
    assert rows[1]["항목"] == "종합부동산세·인지세" and "성립한 날" in rows[1]["시기"]


def test_collection_prescription_starts_the_day_after_the_due_date():
    rows = [r for r in T.lookup(kind="징수권 소멸시효 기산일")["규칙"] if r["세목"] == "공통"]
    assert len(rows) == 3 and all("다음 날" in r["시기"] for r in rows)
    assert "5억원 이상의 국세 10년" in rows[0]["정의"] and "가산세를 뺀" in rows[0]["정의"]


def test_missing_establishment_rows_are_present():
    items = [r["항목"] for r in T.lookup(kind="납세의무 성립")["규칙"]]
    for item in ("개별소비세·주세·교통·에너지·환경세", "인지세", "증권거래세", "교육세", "농어촌특별세", "가산세(그 밖의 가산세)"):
        assert item in items
    bases = {r["근거"] for r in T.lookup(tax="국기", kind="납세의무 성립")["규칙"]}
    for mok in "가나다라마바":
        assert f"국세기본법 제21조제2항제11호{mok}목" in bases


def test_stamp_tax_and_property_holding_tax_count_from_the_day_liability_arises():
    assert "납세의무 성립일부터" in _one(kind="납세의무 성립", keyword="과세문서")["여기서 기산"]
    assert "납세의무 성립일부터" in _one(tax="종부", kind="납세의무 성립")["여기서 기산"]


def test_local_tax_establishment_table():
    r = T.lookup(tax="지방")
    assert len(r["규칙"]) == 25
    r = T.lookup(tax="지방", kind="납세의무 성립")
    assert len(r["규칙"]) == 15 and all(x["근거"].startswith("지방세기본법 제34조") for x in r["규칙"])
    by = {x["항목"]: x for x in r["규칙"]}
    assert by["취득세"]["시기"] == "과세물건을 취득하는 때"
    assert by["재산세"]["시기"] == "과세기준일"
    assert "납기가 있는 달의 1일" in by["자동차세"]["시기"]
    assert "원천징수하는 때" in by["지방소득세"]["예외"]
    assert "소득금액변동통지서를 받은 날" in by["주민세"]["예외"]
    assert T.lookup()["세목별 건수"]["지방"] == 25
    assert T.lookup(tax="local") .get("error")   # 영어 이름은 서버에서 바꿔 준다


def test_vat_closing_period_and_deadline():
    period = _one(tax="부가", kind="과세기간", keyword="폐업")
    assert period["시기"] == "폐업일이 속하는 과세기간의 개시일부터 폐업일까지" and "실질적으로 폐업하는 날" in period["정의"]
    final = _item("확정신고", tax="부가", kind="신고기한")
    assert "폐업일이 속한 달의 다음 달 25일" in final["예외"] and final["근거"] == "부가가치세법 제49조제1항"


def test_vat_new_business_preliminary_and_early_refund():
    assert "사업 개시일부터" in _one(tax="부가", kind="과세기간", keyword="신규")["시기"]
    pre = _one(tax="부가", kind="신고기한", keyword="예정신고기간(제1기")
    assert "25일 이내" in pre["시기"] and "최초 예정신고기간" in pre["예외"]
    early = _item("조기환급 신고", tax="부가")
    assert "매월 또는 매 2월" in early["시기"] and "15일 이내" in early["정의"]
    assert len(T.lookup(tax="부가", kind="과세기간")["규칙"]) == 6


def test_vat_supply_timing_rows_checked_against_the_decree():
    assert "90일 이내" in _one(tax="부가", keyword="선하증권")["예외"]            # 시행령 제30조제4호
    assert "수입신고 수리일" in _one(tax="부가", keyword="조달청")["시기"]        # 시행령 제28조제8항
    assert _one(tax="부가", keyword="시설대여업자")["근거"].endswith("제28조제11항")
    assert _one(tax="부가", keyword="민간투자법")["근거"].endswith("제29조제2항제4호")


def test_every_rule_has_tax_kind_item_timing_and_basis():
    for r in T._DATA["규칙"]:
        assert all(r.get(k) for k in ("세목", "구분", "항목", "시기", "근거")), r
        assert r["세목"] in ("공통", "법인", "소득", "부가", "지방")
        assert (r["세목"] == "공통") == ("관련 세목" in r), r["항목"]


def test_tool_accepts_local_in_korean_and_english():
    def call(**a):
        r = asyncio.run(mcp.call_tool("timing_rules", a)); r = r[0] if isinstance(r, tuple) else r
        return json.loads(getattr(r, "content", r)[0].text)
    assert len(call(tax="지방")["규칙"]) == 25
    en = call(tax="local", lang="en")
    assert len(en["rules"]) == 25 and en["tax"] == "local tax"
