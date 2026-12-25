"""가업상속공제·명의신탁 증여의제·부가가치세 면세·영세율 도구의 새해 대비.

2026-11-14 뒤 연혁 행은 2026-12-24 법제처 연혁의 공포번호·공포일·시행일을 옮긴 고정 응답이고, 그 전 행은 자리만 채운 값이다(실네트워크 없음).
"""
import pytest

from korean_tax_mcp import family_business_succession, law, nominee_trust, vat_exempt_zero_rate


def _rows(spec):
    return [{"시행일자": e, "공포일자": p, "공포번호": n} for e, p, n in spec]


ROWS = {
    "상속세 및 증여세법": _rows([
        ("20260102", "20251223", "21219"), ("20270101", "20261222", "22150"), ("20270701", "20261222", "22150"),
        ("20280101", "20261222", "22150"),
    ]),
    "상속세 및 증여세법 시행령": _rows([("20261001", "20261001", "36741")]),
    "국세기본법": _rows([
        ("20261002", "20260922", "21950"), ("20270101", "20261222", "22143"), ("20270401", "20261222", "22143"),
        ("20270623", "20261222", "22143"), ("20280101", "20261222", "22143"), ("20280101", "20251223", "21212"),
    ]),
    "부동산 실권리자명의 등기에 관한 법률": _rows([("20200324", "20200324", "17091")]),
    "부가가치세법": _rows([("20260102", "20251223", "21215"), ("20270101", "20261222", "22149"), ("20270701", "20261222", "22149")]),
    "부가가치세법 시행령": _rows([("20260401", "20260227", "36133")]),
    "부가가치세법 시행규칙": _rows([("20260401", "20260320", "00009")]),
    "조세특례제한법": _rows([
        ("20260918", "20260818", "21850"), ("20270101", "20221231", "19199"), ("20270101", "20231231", "19936"),
        ("20270101", "20251223", "21223"), ("20270101", "20261222", "22159"), ("20270101", "20261222", "22158"),
        ("20270101", "20261222", "22152"), ("20270316", "20260915", "21927"), ("20270617", "20260616", "21796"),
        ("20270701", "20261222", "22152"), ("20270909", "20260908", "21901"), ("20280101", "20261222", "22152"),
    ]),
    "조세특례제한법 시행령": _rows([
        ("20260918", "20260818", "36587"), ("20261203", "20261201", "36878"), ("20261203", "20261202", "36902"),
        ("20270101", "20260227", "36127"),
    ]),
}


@pytest.fixture
def history(monkeypatch):
    rows = {name: [dict(row) for row in editions] for name, editions in ROWS.items()}
    monkeypatch.setattr(law, "_versions", lambda name: rows.get(name, []))
    monkeypatch.setattr(law, "today", lambda: "20280105")
    return rows


CALLS = {
    "가업상속": lambda day: family_business_succession.guide(day, "중소기업"),
    "명의신탁": lambda day: nominee_trust.guide("타인명의", "비상장주식", registration_date=day),
    "부가세": lambda day: vat_exempt_zero_rate.guide(day, "미가공식료품"),
    "부가세 국민주택": lambda day: vat_exempt_zero_rate.guide(day, "국민주택 공급"),
}
# 도구마다 답하는 마지막 날과 막히는 첫 날 — 대조하지 않은 시행분이 시행되는 날부터 막는다
EDGES = {
    "가업상속": ("2027-12-31", "2028-01-01"),         # 제18조의2 본문 개정(2027-07-01 이후 상속개시분)은 반영했고 2028-01-01 시행분은 대조하지 않았다
    "명의신탁": ("2027-12-31", "2028-01-01"),         # 제60조제1항제1호·제63조·제68조 개정 시행
    "부가세": ("2028-01-05", None),                   # 2027-07-01 시행분은 판정하는 조문이 아니다
    "부가세 국민주택": ("2027-12-31", "2028-01-01"),  # 2027년 뒤쪽 조세특례제한법 개정은 제106조에 닿지 않는다(2026-12-25 대조)
}


@pytest.mark.parametrize("scope", list(CALLS))
def test_range_end_and_new_year_day(history, monkeypatch, scope):
    first = CALLS[scope]("2027-01-01")
    assert "error" not in first and first["연혁 재확인"]["확인 끝일"] == "2027-01-01"
    assert first["연혁 재확인"]["반영한 개정"]
    monkeypatch.setattr(law, "_versions", lambda name: pytest.fail("범위 안에서는 연혁을 조회하지 않는다"))
    last = CALLS[scope]("2026-12-31")
    assert "error" not in last and "연혁 재확인" not in last and "2027.1.1. 달라진 것" not in last


@pytest.mark.parametrize("scope", list(CALLS))
def test_unreviewed_effective_dates_block(history, scope):
    last, blocked = EDGES[scope]
    assert "연혁 재확인" in CALLS[scope](last)
    if blocked:
        result = CALLS[scope](blocked)
        assert "error" in result and "확인되지 않았습니다" in str(result)


@pytest.mark.parametrize("scope", list(CALLS))
def test_future_new_amendment_and_lookup_failure_block(history, monkeypatch, scope):
    monkeypatch.setattr(law, "today", lambda: "20261224")
    ahead = CALLS[scope]("2027-01-01")["연혁 재확인"]
    assert ahead["앞날 기준일"].startswith("2026-12-24 현재 공포된 개정 기준") and ahead["확인한 날"] == "2026-12-24"
    last, blocked_from = EDGES[scope]
    blocked_from = blocked_from if blocked_from and blocked_from < "2028" else "2028-01-01"   # 대조하지 않은 해는 앞날로 답하지 않는다
    assert "확인되지 않았습니다" in str(CALLS[scope](blocked_from))
    assert "앞날 기준일" in CALLS[scope](min(last, "2027-12-31"))["연혁 재확인"]
    monkeypatch.setattr(law, "today", lambda: "20270102")
    assert "앞날 기준일" not in CALLS[scope]("2027-01-01")["연혁 재확인"]
    monkeypatch.setattr(law, "today", lambda: "20261224")   # 아래 막힘은 앞날 기준일에서도 같다
    name = "부가가치세법 시행령" if scope.startswith("부가세") else "상속세 및 증여세법 시행령"
    history[name] += _rows([("20270101", "20261231", "37100")])
    assert "확인되지 않았습니다" in str(CALLS[scope]("2027-01-01"))

    def broken(name):
        raise OSError("연혁 조회 실패")

    monkeypatch.setattr(law, "_versions", broken)
    assert "확인되지 않았습니다" in str(CALLS[scope]("2027-01-01"))


def test_vat_housing_only_looks_at_special_tax_act(history):
    # 조세특례제한법에 대조하지 않은 개정이 나타나면 국민주택 공급만 막힌다
    history["조세특례제한법"] += _rows([("20270101", "20261230", "22400")])
    assert "연혁 재확인" in CALLS["부가세"]("2027-01-01")
    assert "확인되지 않았습니다" in str(CALLS["부가세 국민주택"]("2027-01-01"))
    assert "확인되지 않았습니다" in str(vat_exempt_zero_rate.guide("2027-01-01"))   # 유형을 주지 않으면 전부 본다


def test_vat_rules_carry_over_with_notice(history):
    new, old = CALLS["부가세"]("2027-01-01"), CALLS["부가세"]("2026-12-31")
    assert new["판정"] == old["판정"]
    notice = {x["항목"]: x["근거"] for x in new["2027.1.1. 달라진 것"]}
    assert "제26조제1항제10호·제27조제14호 삭제" in notice["담배 면세 삭제"] and "제17호" in notice["문학관 입장 면세"]
    acts = {x["법령"]: x for x in CALLS["부가세 국민주택"]("2027-01-01")["연혁 재확인"]["반영한 개정"] if x["시행일"] == "2027-01-01"}
    assert acts["조세특례제한법"]["공포번호"] == "19199, 19936, 21223, 22159, 22158, 22152"
    assert "제1항제4호는 그대로" in acts["조세특례제한법"]["개정 조문"]


def test_nominee_trust_wording_from_2027(history):
    new, old = CALLS["명의신탁"]("2027-01-01"), CALLS["명의신탁"]("2026-12-31")
    assert "증여세·강제징수비를 체납" in str(new) and "증여세·가산금·강제징수비를 체납" in str(old)
    assert "가산금" not in str(new["2027.1.1. 달라진 것"][0]["내용"]).split("가 '")[1]
    assert "제63조제2항제4호" in new["2027.1.1. 달라진 것"][1]["근거"]
    assert new["판정"] == old["판정"]
    # 명의개서해태: 취득일 다음 해 말일의 다음 날이 증여의제일 — 2025년 취득분은 2027-01-01
    late = nominee_trust.guide("명의개서해태", "비상장주식", acquisition_date="2025-03-01")
    assert late["증여의제일"] == "2027-01-01" and late["연혁 재확인"]["확인 끝일"] == "2027-01-01"


def test_family_business_succession_2027_first_half(history):
    new, old = CALLS["가업상속"]("2027-06-30"), CALLS["가업상속"]("2026-12-31")
    assert new["요건"] == old["요건"] and new["조문"] == old["조문"]
    assert any("제18조의2제10항" in x for x in new["한계"]) and not any("제18조의2제10항" in x for x in old["한계"])
    assert {"법령": "상속세 및 증여세법", "공포번호": "22150", "공포일": "2026-12-22", "시행일": "2027-07-01"} in new["연혁 재확인"]["시행 예정 개정"]
