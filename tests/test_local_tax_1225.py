"""취득세 중과 판정·지방세 감면 판정·시기 규칙표 추가 줄 — 조문 문언 대조 시험(2026-12-25). 외부 호출 없음.
대조: 지방세법 제6조제19호·제11조·제13조·제13조의2·제13조의3·제16조, 같은 법 시행령 제27조·제28조의2~제28조의6,
지방세특례제한법 제36조의3·제177조의2·제178조·제180조, 지방세기본법 제35조·제38조·제39조·시행령 제19조,
소득세법 제98조·시행령 제162조, 상속세 및 증여세법 시행령 제24조."""
import asyncio
import itertools
import json

import pytest

from korean_tax_mcp import acquisition_surcharge as A
from korean_tax_mcp import local_tax_relief as R
from korean_tax_mcp import timing_rules as T
from korean_tax_mcp.server import mcp


def J(r):
    return {x["항목"]: x for x in r["판정"]}


def test_surcharge_overview_and_errors():
    r = A.guide()
    assert set(r["유형"]) == set(A.CASES) and r["중과기준세율"].startswith("2%")
    for kw in (dict(acquisition_date="2020-08-11", case="다주택"), dict(acquisition_date="2027-01-01", case="다주택"), dict(acquisition_date="2025/01/01", case="다주택"),
               dict(acquisition_date="2025-01-01", case="주택"), dict(acquisition_date="2025-01-01", case="다주택", house_count=0),
               dict(acquisition_date="2025-01-01", case="사치성재산", luxury_kind="요트"), dict(acquisition_date="2025-01-01", case="대도시 법인", standard_rate=40)):
        assert "error" in A.guide(**kw), kw


def test_multi_home_rates():
    g = lambda **k: A.guide("2025-05-01", "다주택", **k)
    # 제13조의2제1항제2호: 조정대상지역 2주택(일시적 2주택 제외)·그 밖 3주택 8%, 제3호: 조정대상지역 3주택 이상·그 밖 4주택 이상 12%
    assert g(house_count=2, adjusted_area=True, temporary_two_home=False)["세율"]["값"] == "8%"
    assert g(house_count=3, adjusted_area=False)["세율"]["값"] == "8%"
    assert g(house_count=3, adjusted_area=True)["세율"]["값"] == "12%"
    assert g(house_count=4, adjusted_area=False)["세율"]["값"] == "12%" and g(house_count=4)["세율"]["값"] == "12%"
    r = g(house_count=2, adjusted_area=False)
    assert r["결론"].startswith("중과 대상 아님") and r["세율"]["값"] is None and r["확인 필요"] == []
    assert g(house_count=1)["결론"].startswith("중과 대상 아님")
    r = g(house_count=2, adjusted_area=True, temporary_two_home=True)
    assert r["결론"].startswith("중과 대상 아님") and r["추징"] and any("제28조의5" in c for c in r["확인 필요"])
    assert g(house_count=2, adjusted_area=True)["결론"].startswith("확인 필요") and g(house_count=3)["결론"].startswith("확인 필요") and g()["결론"].startswith("확인 필요")
    # 계산 MCP 안내는 2025년 이후 개인 주택 매매만
    c = g(house_count=2, adjusted_area=True, temporary_two_home=False, official_price=500_000_000)["계산 다음 단계"][0]
    # 저가주택이 아니어도 시행령 제28조의2제2호~제9호가 남으므로 중과 제외 여부를 False로 확정하지 않는다
    assert c["인자"] == {"acquisition_date": "2025-05-01", "acquisition_type": "개인 주택 매매", "house_count": 2, "adjusted_area": True} and "surcharge_exception" in c["채울 인자"]
    r = g(house_count=2, adjusted_area=True, temporary_two_home=False, official_price=500_000_000)
    assert any("제2호 이하" in x and "사원 임대용" in x for x in r["확인 필요"]) and any("제6항제2호" in x for x in r["추징"]) and "전제" in r["결론"]
    # 주택 수로 대상이 아니면 저가주택 판정 줄도 남기지 않는다. 일시적 2주택이면 저가주택 질문은 남긴다
    r = g(house_count=1, official_price=150_000_000, in_capital_area=False)
    assert r["확인 필요"] == [] and all(x["항목"] != "저가주택 예외" for x in r["판정"])
    r = A.guide("2025-01-01", "다주택", house_count=2, adjusted_area=True, temporary_two_home=True, official_price=150_000_000, in_capital_area=False)   # 2025.1.1. 취득분은 대조 밖
    assert any("제28조의2제1호" in x for x in r["확인 필요"]) and any(x["항목"] == "저가주택 예외" for x in r["판정"])
    # 저가주택 예외 여부를 모르면 중과 제외 여부를 False로 넘기지 않는다
    c = g(house_count=2, adjusted_area=True, temporary_two_home=False)["계산 다음 단계"][0]
    assert "surcharge_exception" not in c["인자"] and "surcharge_exception" in c["채울 인자"]
    c = A.guide("2025-01-01", "다주택", house_count=2, adjusted_area=True, temporary_two_home=False, official_price=150_000_000, in_capital_area=False)["계산 다음 단계"][0]
    assert "surcharge_exception" not in c["인자"]
    c = g(house_count=2, adjusted_area=True, temporary_two_home=False, official_price=150_000_000, in_capital_area=False)["계산 다음 단계"][0]
    assert c["인자"]["surcharge_exception"] is True      # 2025.1.2. 이후 취득분은 수도권 밖 2억원 이하 예외(대통령령 제35477호 부칙 제2조)
    assert g(house_count=2, adjusted_area=True, temporary_two_home=True)["계산 다음 단계"][0]["인자"]["surcharge_exception"] is True
    # 일시적 2주택이면서 저가주택이면 처분 조건 없이 중과 제외
    r = g(house_count=2, adjusted_area=True, temporary_two_home=True, official_price=90_000_000)
    assert r["결론"].startswith("중과 제외 주택") and r["추징"] == [] and any("정비구역" in c for c in r["확인 필요"])
    assert A.guide("2024-05-01", "다주택", house_count=3, adjusted_area=True)["계산 다음 단계"] == []


def test_low_price_exception_by_version():
    g = lambda **k: A.guide("2025-05-01", "다주택", house_count=3, adjusted_area=False, **k)
    r = g(official_price=100_000_000)
    assert r["결론"].startswith("중과 제외 주택") and J(r)["저가주택 예외"]["판정"] == "해당" and len(r["확인 필요"]) == 1
    assert r["계산 다음 단계"][0]["인자"]["surcharge_exception"] is True       # 결론(중과 제외)과 넘길 인자가 같은 말을 한다
    r = A.guide("2025-05-01", "다주택", house_count=2, adjusted_area=True, temporary_two_home=False, official_price=100_000_000)
    assert r["결론"].startswith("중과 제외 주택") and r["계산 다음 단계"][0]["인자"]["surcharge_exception"] is True
    # 주택 수로 이미 대상이 아니면 저가주택 예외를 따지지 않는다
    r = A.guide("2025-05-01", "다주택", house_count=1, official_price=90_000_000)
    assert r["결론"].startswith("중과 대상 아님") and r["확인 필요"] == []
    # 중과 제외 여부가 정해지지 않았으면 계산 도구에 채울 인자로 알린다
    for d, kw in (("2025-05-01", dict(house_count=2, adjusted_area=True)), ("2025-01-01", dict(house_count=3, adjusted_area=False, official_price=150_000_000, in_capital_area=False))):
        c = A.guide(d, "다주택", **kw)["계산 다음 단계"][0]
        assert "surcharge_exception" not in c["인자"] and "surcharge_exception" in c["채울 인자"] and c["안내"]
    # 수도권 밖 1억 초과 2억 이하는 시행본에 따라 갈려 확인 필요
    r = A.guide("2025-01-01", "다주택", house_count=3, adjusted_area=False, official_price=150_000_000, in_capital_area=False)
    assert r["결론"].startswith("확인 필요") and r["세율"]["값"] is None and "8%" in r["결론"]
    assert g(official_price=150_000_000, in_capital_area=False)["결론"].startswith("중과 제외 주택")
    r = g(official_price=150_000_000)
    assert r["결론"].startswith("확인 필요") and "수도권 여부에 따라" in r["결론"] and any("in_capital_area" in c for c in r["확인 필요"])
    r = A.guide("2025-01-01", "다주택", house_count=3, adjusted_area=False, official_price=150_000_000)
    assert r["결론"].startswith("확인 필요") and "수도권 여부와" in r["결론"]
    assert g(official_price=150_000_000, in_capital_area=True)["세율"]["값"] == "8%"
    assert g(official_price=200_000_001, in_capital_area=False)["세율"]["값"] == "8%"


def test_low_price_by_acquisition_date():
    """저가주택 예외는 취득일에 시행 중인 시행본을 대조한 기간이면 그대로 판정한다."""
    kw = dict(house_count=3, adjusted_area=False, official_price=150_000_000, in_capital_area=False)
    assert A.guide("2026-12-10", "다주택", **kw)["결론"].startswith("중과 제외 주택")
    assert A.guide("2022-12-10", "다주택", **kw)["세율"]["값"] == "8%"
    assert A.guide("2025-01-01", "다주택", **kw)["결론"].startswith("확인 필요")
    assert A.guide("2025-05-01", "다주택", **kw)["결론"].startswith("중과 제외 주택")     # 대통령령 제35477호 부칙 제2조(2025.1.2. 이후 취득분)
    r = A.guide("2026-12-10", "다주택", house_count=3, adjusted_area=False, official_price=150_000_000)
    assert r["결론"].startswith("확인 필요") and "시행본" not in r["결론"] and any("in_capital_area" in x for x in r["확인 필요"])
    # 2주택·일시적 2주택이면 조정대상지역을 몰라도 중과 대상이 아니다
    r = A.guide("2025-05-01", "다주택", house_count=2, temporary_two_home=True)
    assert r["결론"].startswith("중과 대상 아님") and r["추징"]
    assert "미분양 아파트" not in " ".join(A.guide("2026-05-01", "다주택", house_count=3, adjusted_area=True)["확인 필요"]) and "미분양 아파트" in " ".join(A.guide("2025-05-01", "다주택", house_count=3, adjusted_area=True)["확인 필요"])
    assert any("상속" in x for x in A.guide("2025-05-01", "주택 무상취득", adjusted_area=True, official_price=400_000_000, donor_one_home_family=False)["확인 필요"])
    assert "error" not in A.guide("2025-05-01", "사치성재산", standard_rate=1, luxury_kind="고급주택")
    # 2% 미만 표준세율은 고급주택이 걸리는 유형에서만 받는다
    assert "error" in A.guide("2025-05-01", "대도시 법인", standard_rate=1, luxury_kind="고급주택")
    assert "error" in A.guide("2025-05-01", "사치성재산", standard_rate=1, luxury_kind="고급주택", is_housing=False)
    assert "error" in A.guide("2025-05-01", "본점·공장 신증설", standard_rate=1, luxury_kind="고급주택")
    for lk in ("고급주택", "별장"):       # 겹친 유형은 주택이라고 넣어야 2% 미만 세율을 받는다
        assert "error" in A.guide("2025-05-01", "대도시 법인+사치성재산", standard_rate=1, luxury_kind=lk, corp_event="설립", years_since_event=1)
    assert "error" not in A.guide("2025-05-01", "대도시 법인+사치성재산", standard_rate=1, luxury_kind="고급주택", is_housing=True, corp_event="설립", years_since_event=1)
    # 2주택·일시적 2주택에 조정대상지역을 모르면: 저가주택이면 추징 없이 제외, 아니면 조정대상지역 질문을 남긴다
    r = A.guide("2025-05-01", "다주택", house_count=2, temporary_two_home=True, official_price=90_000_000)
    assert r["결론"].startswith("중과 제외 주택") and r["추징"] == []
    r = A.guide("2025-05-01", "다주택", house_count=2, temporary_two_home=True)
    assert any("조정대상지역에 있는지" in x for x in r["확인 필요"]) and any("제28조의5" in x for x in r["확인 필요"])
    # 사치성재산이 정해지지 않으면 동시 적용 줄을 붙이지 않는다
    r = A.guide("2025-05-01", "대도시 법인+사치성재산", is_housing=True, corp_event="설립", years_since_event=6, city_factory=False)
    assert r["결론"].startswith("확인 필요") and "12%" in r["결론"] and all(x["항목"] != "동시 적용" for x in r["판정"]) and r["세율"]["값"] is None


def test_corporate_house_and_gift():
    r = A.guide("2021-03-01", "법인 주택", official_price=500_000_000)
    assert r["세율"]["값"] == "12%" and J(r)["법인의 주택 유상취득"]["근거"] == "지방세법 제13조의2제1항제1호" and r["계산 다음 단계"] == []
    g = lambda **k: A.guide("2025-05-01", "주택 무상취득", **k)
    assert g(adjusted_area=True, official_price=300_000_000, donor_one_home_family=False)["세율"]["값"] == "12%"       # 3억원 '이상'
    assert g(adjusted_area=True, official_price=299_999_999)["결론"].startswith("중과 대상 아님")
    assert g(adjusted_area=False)["결론"].startswith("중과 대상 아님")
    assert g(adjusted_area=True, official_price=500_000_000, donor_one_home_family=True)["결론"].startswith("중과 대상 아님")
    r = g(adjusted_area=True, official_price=500_000_000)
    assert r["결론"].startswith("확인 필요") and len(r["확인 필요"]) == 3 and any("제15조제1항제6호" in x for x in r["확인 필요"])


def test_metro_corporation_and_overlaps():
    kw = dict(corp_event="설립", years_since_event=2, excluded_industry=False)
    r = A.guide("2025-05-01", "대도시 법인", standard_rate=4, is_housing=False, **kw)
    assert r["세율"]["값"] == "8%" and "4%×3 − 2%×2" in r["세율"]["식"]            # 제13조제2항: 표준세율의 300% − 중과기준세율의 200%
    assert A.guide("2025-05-01", "대도시 법인", is_housing=True, **kw)["세율"]["값"] == "12%"   # 주택은 제13조의2제1항제1호 세율
    r = A.guide("2025-05-01", "대도시 법인", **kw)
    assert r["세율"]["값"] is None and "표준세율×3 − 2%×2" in r["세율"]["식"] and r["세율"]["안내"]
    assert A.guide("2025-05-01", "대도시 법인", corp_event="설립", years_since_event=5.5, city_factory=False)["결론"].startswith("대도시 법인 중과 대상 아님")
    # 공장 신설·증설(제2호) 여부를 모르면 아니라고 단정하지 않는다
    assert A.guide("2025-05-01", "대도시 법인", corp_event="설립", years_since_event=5.5)["결론"].startswith("확인 필요 — 설립·설치·전입(제13조제2항제1호)으로는 대상이 아니지만")
    r = A.guide("2025-05-01", "대도시 법인", corp_event="전입", years_since_event=1, excluded_industry=True)
    assert r["결론"].startswith("대도시 법인 중과 대상 아님") and any("제13조제3항" in x for x in r["추징"])
    assert A.guide("2025-05-01", "대도시 법인")["결론"].startswith("확인 필요")
    # 제13조제6항: 제1항+제2항 → 표준세율의 300%, 제7항: 제2항+제5항 → 표준세율의 300% + 중과기준세율의 200%
    r = A.guide("2025-05-01", "본점·공장 신증설+대도시 법인", standard_rate=2.8, **kw)
    assert r["세율"]["값"] == "8.4%" and "본점·공장 신증설" in J(r) and any("제16조제1항제1호" in x for x in r["추징"])
    r = A.guide("2025-05-01", "본점·공장 신증설+대도시 법인", standard_rate=2.8, corp_event="설립", years_since_event=6)
    assert r["세율"]["값"] is None and r["결론"].startswith("확인 필요") and J(r)["대도시 공장 신설·증설"]["판정"] == "확인 필요"
    r = A.guide("2025-05-01", "본점·공장 신증설+대도시 법인", standard_rate=2.8, corp_event="설립", years_since_event=6, city_factory=False)
    assert r["세율"]["값"] == "6.8%" and J(r)["본점·공장 신증설"]["판정"] == "해당"
    # 대도시 공장 신설·증설(제13조제2항제2호)은 5년과 관계없이 대상 — 제1항과 겹치면 표준세율의 300%
    r = A.guide("2025-05-01", "본점·공장 신증설+대도시 법인", standard_rate=2.8, years_since_event=6, city_factory=True, excluded_industry=False)
    assert r["세율"]["값"] == "8.4%" and any("제16조제6항제1호" in x for x in r["추징"])
    assert "error" in A.guide("2025-05-01", "대도시 법인+사치성재산", luxury_kind="고급선박")
    assert "error" in A.guide("2025-05-01", "주택 중과+사치성재산", luxury_kind="골프장")
    assert "error" in A.guide("2025-05-01", "대도시 법인+사치성재산", luxury_kind="골프장", is_housing=True)
    r = A.guide("2025-05-01", "대도시 법인+사치성재산", standard_rate=4, luxury_kind="골프장", corp_event="설립", years_since_event=1, excluded_industry=False)
    assert r["세율"]["값"] == "16%" and not any("is_housing" in x or "주택(제11조제1항제8호)인지" in x for x in r["확인 필요"])
    r = A.guide("2025-05-01", "대도시 법인+사치성재산", standard_rate=3, luxury_kind="고급주택", is_housing=True, corp_event="설립", years_since_event=1, excluded_industry=False)
    # 법인의 고급주택 유상취득은 제13조제7항 단서와 제13조의2제3항이 모두 걸려 세율을 확정하지 않는다
    assert r["세율"]["값"] is None and "20%" in r["세율"]["식"] and "15%" in r["세율"]["식"] and any("제13조의2제3항" in x for x in r["확인 필요"])
    # 대도시 법인 중과가 빠져도 법인의 주택 유상취득은 12%, 고급주택이면 20%
    kw5 = dict(corp_event="설립", years_since_event=6, city_factory=False)
    assert A.guide("2025-05-01", "대도시 법인", is_housing=True, **kw5)["세율"]["값"] == "12%"
    r = A.guide("2025-05-01", "대도시 법인", standard_rate=4, **kw5)
    assert r["세율"]["값"] is None and any("is_housing" in x for x in r["확인 필요"])
    assert A.guide("2025-05-01", "대도시 법인", standard_rate=4, is_housing=False, **kw5)["세율"]["값"] == "4%"
    assert A.guide("2025-05-01", "대도시 법인+사치성재산", luxury_kind="고급주택", is_housing=True, **kw5)["세율"]["값"] == "20%"
    # 대도시 공장 신설·증설은 제1항과 겹쳐 표준세율의 300% — case를 어느 쪽으로 넣어도 같다
    r = A.guide("2025-05-01", "대도시 법인", standard_rate=4, city_factory=True, excluded_industry=False)
    assert r["세율"]["값"] == "12%" and any("제13조제6항" in x["근거"] for x in r["판정"])
    r = A.guide("2025-05-01", "대도시 법인", standard_rate=4, corp_event="설립", years_since_event=6, is_housing=False)
    assert any("city_factory" in x for x in r["확인 필요"])
    assert any("주택 중과+사치성재산" in x for x in A.guide("2025-05-01", "사치성재산", luxury_kind="고급주택")["확인 필요"])
    assert "승계취득" in A.guide("2026-08-01", "사치성재산", luxury_kind="골프장")["판정"][0]["사유"]
    assert "승계취득" not in A.guide("2025-08-01", "사치성재산", luxury_kind="골프장")["판정"][0]["사유"]
    assert A.guide("2025-05-01", "대도시 법인+사치성재산", standard_rate=4, is_housing=False, luxury_kind="골프장", **kw)["세율"]["값"] == "16%"
    assert "2%×6" in A.guide("2025-05-01", "대도시 법인+사치성재산", is_housing=True, luxury_kind="고급주택", **kw)["세율"]["식"]
    # 사치성재산 종류를 넣지 않으면 세율을 확정하지 않는다. 삭제된 별장이면 대도시 법인 중과만 남는다
    r = A.guide("2025-05-01", "대도시 법인+사치성재산", standard_rate=4, is_housing=False, **kw)
    assert r["결론"].startswith("확인 필요") and r["세율"]["값"] is None and any("luxury_kind" in c for c in r["확인 필요"])
    assert "동시 적용" not in J(r) and "16%" in r["결론"]
    assert "주택이면" in A.guide("2025-05-01", "대도시 법인+사치성재산", standard_rate=4, **kw)["결론"]
    r = A.guide("2025-05-01", "대도시 법인+사치성재산", standard_rate=4, is_housing=False, luxury_kind="별장", **kw)
    assert r["세율"]["값"] == "8%" and "삭제" in r["결론"]
    r = A.guide("2022-05-01", "대도시 법인+사치성재산", standard_rate=4, is_housing=False, luxury_kind="별장", **kw)
    assert r["세율"]["값"] == "16%"          # 2023.3.14. 전 취득분은 삭제 전 별장 중과(부칙 제19230호 제2조) — 골프장과 같은 식
    r = A.guide("2025-05-01", "대도시 법인+사치성재산", standard_rate=4, is_housing=False, luxury_kind="고급오락장", **kw)
    assert any("60일" in c for c in r["확인 필요"]) and any("제16조제1항제3호" in x for x in r["추징"])
    # 대도시 법인 중과가 아니면 표준세율을 값으로, 2% 미만 표준세율은 주택 세율이라 받지 않는다
    assert A.guide("2025-05-01", "대도시 법인", standard_rate=4, corp_event="설립", years_since_event=6, is_housing=False, city_factory=False)["세율"]["값"] == "4%"
    assert A.guide("2025-05-01", "대도시 법인", standard_rate=4, corp_event="설립", years_since_event=6, is_housing=False)["세율"]["값"] is None
    assert "error" in A.guide("2025-05-01", "대도시 법인", standard_rate=1, is_housing=False, **kw)
    assert A.guide("2025-05-01", "대도시 법인", standard_rate=1, is_housing=True, **kw)["세율"]["값"] == "12%"
    assert A.guide("2025-05-01", "본점·공장 신증설", standard_rate=2.8)["세율"]["값"] == "6.8%"        # 제13조제1항


def test_luxury_and_villa_repeal():
    assert A.guide("2025-05-01", "사치성재산", standard_rate=4, luxury_kind="고급오락장")["세율"]["값"] == "12%"   # 제13조제5항: + 중과기준세율의 400%
    r = A.guide("2023-03-14", "사치성재산", luxury_kind="별장")
    assert r["결론"].startswith("중과 대상 아님") and "2023.3.14." in r["결론"]
    r = A.guide("2023-03-13", "사치성재산", standard_rate=4, luxury_kind="별장")
    assert r["결론"].startswith("중과 대상") and r["세율"]["값"] == "12%"     # 삭제 전 규정(시행 이후 납세의무 성립분부터 신법)
    assert "부칙 제19230호 제2조" in J(r)["사치성재산"]["근거"] and "지방세기본법 제34조제1항제1호" in J(r)["사치성재산"]["근거"]
    assert A.guide("2025-05-01", "사치성재산")["결론"].startswith("확인 필요")
    r = A.guide("2025-05-01", "주택 중과+사치성재산", luxury_kind="고급주택")
    assert "20% 또는 16%" in r["세율"]["식"] and J(r)["동시 적용"]["근거"] == "지방세법 제13조의2제3항"
    # 삭제된 별장과 주택 중과가 겹치면 사치성재산 가산만 빠지고 제13조의2 세율은 남는다
    r2 = A.guide("2025-05-01", "주택 중과+사치성재산", luxury_kind="별장")
    assert r2["결론"].startswith("사치성재산 가산은 없음") and "12% 또는 8%" in r2["세율"]["식"] and "2%×4" not in r2["세율"]["식"]
    r2 = A.guide("2022-05-01", "주택 중과+사치성재산", luxury_kind="별장")
    assert r2["결론"].startswith("중과 대상") and "20% 또는 16%" in r2["세율"]["식"]
    # 세율 안내는 standard_rate를 쓰는 유형에서 넣지 않았을 때만
    assert A.guide("2025-05-01", "다주택", house_count=1)["세율"]["안내"] is None and A.guide("2025-05-01", "사치성재산", luxury_kind="골프장")["세율"]["안내"]
    assert A.guide("2025-05-01", "사치성재산", standard_rate=4, luxury_kind="별장")["세율"] ["값"] == "4%"
    assert any("67㎡" in c for c in r["확인 필요"]) and not any("67㎡" in c for c in A.guide("2026-07-01", "사치성재산", luxury_kind="고급주택")["확인 필요"])


@pytest.mark.parametrize("case", A.CASES)
def test_surcharge_no_contradiction_over_inputs(case, monkeypatch):
    # 기준일은 한국 표준시. 날짜를 표시할 때마다 시스템 시간대 파일을 다시 읽지 않게 한다.
    monkeypatch.setenv("TZ", "KST-9")
    for hc, aa, tt, op, ca, dn, ev, ys, ex, ih, lk, sr in itertools.product(
            (None, 1, 2, 3), (None, True, False), (None, False), (None, 90_000_000, 150_000_000), (None, False), (None, True), (None, "설립"), (None, 2, 6),
            (None, True, False), (None, True), (None, "고급주택", "별장"), (None, 4)):
        r = A.guide("2022-06-01", case, sr, hc, aa, tt, op, ca, dn, ev, ys, ex, ih, lk)
        assert "error" not in r and r["결론"]
        if r["세율"]["값"]:
            assert not r["결론"].startswith("확인 필요") and not r["세율"]["값"].startswith("-")
        if r["결론"].startswith("확인 필요"):
            assert r["확인 필요"]


def test_relief_requirements_and_cap():
    ok = dict(acquisition_price=500_000_000, no_prior_home=True, paid_transfer=True, minor=False)
    r = R.guide("2025-05-01", small_home=False, computed_tax=5_000_000, **ok)
    assert r["결론"].startswith("감면 대상") and r["감면 계산"]["감면액"].startswith("2,000,000") and r["감면 계산"]["납부할 취득세"].startswith("3,000,000")
    r = R.guide("2025-05-01", small_home=True, computed_tax=2_500_000, **ok)
    assert r["감면 계산"]["납부할 취득세"].startswith("0") and "제177조의2제1항제2호" in r["최소납부"]
    # 2024.5.17. 시행본은 200만원 한 가지
    r = R.guide("2024-12-31", small_home=True, computed_tax=5_000_000, **ok)
    assert r["감면 한도"].startswith("200만원") and r["감면 계산"]["감면액"].startswith("2,000,000") and r["계산 다음 단계"] == []
    assert R.guide("2025-05-01", **ok)["결론"].startswith("감면 대상") and "300만원" in R.guide("2025-05-01", **ok)["감면 한도"]
    # 12억원 '이하'
    assert R.guide("2025-05-01", **dict(ok, acquisition_price=1_200_000_000))["결론"].startswith("감면 대상")
    r = R.guide("2025-05-01", **dict(ok, acquisition_price=1_200_000_001))
    assert r["결론"].startswith("감면 대상 아님") and r["확인 필요"] == [] and r["추징"] == [] and r["계산 다음 단계"] == []
    assert R.guide("2025-05-01", **dict(ok, minor=True))["결론"].startswith("감면 대상 아님")
    assert R.guide("2025-05-01", **dict(ok, paid_transfer=False))["결론"].startswith("감면 대상 아님")
    assert R.guide("2025-05-01", **dict(ok, no_prior_home=None))["결론"].startswith("확인 필요")
    for bad in (dict(acquisition_date="2024-05-16"), dict(acquisition_date="2027-01-01"), dict(acquisition_date="2025-05-01", acquisition_price=0)):
        assert "error" in R.guide(**bad)
    assert len(R.guide()["공통 규칙"]) == 3


def test_relief_review_fixes():
    ok = dict(no_prior_home=True, paid_transfer=True, minor=False)
    # 소형주택 여부를 모르면 최소납부도 두 갈래로, 계산 도구에 채울 인자로 알린다
    r = R.guide("2025-05-01", acquisition_price=500_000_000, **ok)
    assert "소형주택(제36조의3제1항제1호)이면" in r["최소납부"] and "first_home_special" in r["계산 다음 단계"][0]["채울 인자"]
    # 2025년 취득분: 6억원을 넘으면 소형주택이 아니어서 200만원 한도
    r = R.guide("2025-05-01", acquisition_price=900_000_000, small_home=True, computed_tax=27_000_000, **ok)
    assert r["감면 한도"].startswith("200만원") and r["감면 계산"]["감면액"].startswith("2,000,000") and J(r)["소형주택"]["판정"] == "미충족"
    assert r["계산 다음 단계"][0]["인자"]["first_home_special"] is False
    r = R.guide("2025-05-01", acquisition_price=900_000_000, **ok)
    assert r["감면 한도"].startswith("200만원") and r["결론"].startswith("감면 대상")
    assert R.guide("2025-05-01", acquisition_price=600_000_000, small_home=True, **ok)["감면 한도"].startswith("300만원")
    r = R.guide("2025-05-01", acquisition_price=1_300_000_000, small_home=True, **ok)        # 이미 탈락이면 소형주택 줄을 붙이지 않는다
    assert r["결론"].startswith("감면 대상 아님") and "소형주택" not in J(r) and r["감면 한도"] is None
    # 2026년: 인구감소지역 주택은 가액 기준이 없어 확인으로 남긴다
    r = R.guide("2026-07-01", acquisition_price=900_000_000, small_home=True, citizen=True, live_in=True, **ok)
    assert r["감면 한도"].startswith("300만원") and any("인구감소지역" in c for c in r["확인 필요"])
    # 2025.12.31. 개정 요건만으로 탈락하면 적용례 확인을 남긴다
    r = R.guide("2026-03-01", acquisition_price=500_000_000, small_home=False, citizen=False, live_in=True, **ok)
    assert r["결론"].startswith("감면 대상 아님") and len(r["확인 필요"]) == 1 and "2025.12.31. 개정" in r["확인 필요"][0]
    r = R.guide("2026-03-01", acquisition_price=500_000_000, small_home=False, citizen=False, live_in=True, **dict(ok, minor=True))
    assert r["확인 필요"] == []


def test_relief_2026_version():
    ok = dict(acquisition_price=500_000_000, no_prior_home=True, paid_transfer=True, minor=False, small_home=False)
    r = R.guide("2026-03-01", **ok)
    assert r["결론"].startswith("확인 필요") and {"대한민국 국민", "거주 목적"} <= set(J(r))
    r = R.guide("2026-03-01", citizen=True, live_in=True, **ok)
    assert r["결론"].startswith("감면 대상") and len(r["추징"]) == 1 and "3년 이내" in r["추징"][0] and any("as_of" in c for c in r["확인 필요"])
    assert R.guide("2026-03-01", citizen=False, live_in=True, **ok)["결론"].startswith("감면 대상 아님")
    r = R.guide("2025-12-31", **ok)
    assert "대한민국 국민" not in J(r) and len(r["추징"]) == 5 and "3개월 이내" in r["추징"][0]   # 넷째 줄: 2026.1.1. 이후 추징사유(부칙 제21309호 제5조②), 다섯째: 3개월 시한이 2026년에 걸침
    c = R.guide("2026-03-01", citizen=True, live_in=True, **dict(ok, small_home=True))["계산 다음 단계"][0]["인자"]
    assert c["first_home_eligible"] is True and c["first_home_special"] is True and c["acquisition_price"] == 500_000_000


def test_timing_rows_added():
    r = T.lookup(tax="양도", kind="양도·취득시기")
    by = {x["항목"]: x for x in r["규칙"]}
    assert len(by) == 12 and by["원칙"]["시기"].startswith("해당 자산의 대금을 청산한 날") and by["원칙"]["근거"] == "소득세법 제98조"
    assert "빠른 날" in by["재정경제부령이 정하는 장기할부조건"]["시기"] and by["상속·증여로 취득한 자산"]["근거"].endswith("제5호")
    assert all("여기서 기산" in x for x in r["규칙"]) and "안내" not in r
    r = T.lookup(tax="상증", kind="증여재산 취득시기")
    assert len(r["규칙"]) == 6 and any("등기·등록접수일" in x["시기"] for x in r["규칙"])
    r = T.lookup(tax="지방", kind="부과제척기간 기산일")
    by = {x["항목"]: x for x in r["규칙"]}
    assert len(by) == 4 and by["신고납부하도록 규정된 지방세"]["시기"] == "해당 지방세 신고기한의 다음 날" and by["신고납부하지 않는 지방세"]["시기"] == "해당 지방세의 납세의무성립일"
    assert all("10년" in x["여기서 기산"] and "7년" in x["여기서 기산"] and "5년" in x["여기서 기산"] for x in r["규칙"])
    assert len(T.lookup(tax="지방", kind="납세의무 확정")["규칙"]) == 3
    r = T.lookup(tax="지방", kind="징수권 소멸시효 기산일")
    assert len(r["규칙"]) == 3 and all("5천만원" in x["여기서 기산"] for x in r["규칙"])
    assert T.lookup(keyword="취득시기")["규칙"] and len(T._DATA["규칙"]) == 169


def test_tools_registered():
    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    assert {"acquisition_surcharge_guide", "local_tax_relief_guide"} <= names

    def call(name, **a):
        r = asyncio.run(mcp.call_tool(name, a)); r = r[0] if isinstance(r, tuple) else r
        return json.loads(getattr(r, "content", r)[0].text)
    assert call("acquisition_surcharge_guide", acquisition_date="2025-05-01", case="다주택", house_count=3, adjusted_area=True)["세율"]["값"] == "12%"
    assert call("local_tax_relief_guide", acquisition_date="2025-05-01", acquisition_price=500000000, no_prior_home=True, paid_transfer=True, minor=False, small_home=True)["결론"].startswith("감면 대상")
    en = call("acquisition_surcharge_guide", acquisition_date="2025-05-01", case="다주택", house_count=3, adjusted_area=True, lang="en")
    assert "conclusion" in en and "clawback" in en
