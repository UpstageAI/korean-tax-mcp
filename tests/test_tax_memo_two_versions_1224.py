"""지급 검토 메모 두 벌(세무사용·대표용)과 '드러날 가능성' 등급 — build_tax_memo(payment_review=...).

두 벌이 같은 판정에서 나오는지(행·금액·등급·세율), 근거 조문 없는 등급이 없는지, 대표용에 조문 번호·세무 용어가 없는지,
payment_review를 주지 않으면 메모 도구가 전과 같은지 본다. 외부 호출 없음(연혁 행은 고정 응답).
등급 근거 조문은 법제처 2026.12.24. 시행본 대조(2026-12-24).
"""
import asyncio
import copy
import itertools
import json
import re
import zipfile

import pytest

from korean_tax_mcp import law, payment_memo, sponsorship, tax_memo
from korean_tax_mcp.server import mcp
from test_sponsorship_1224 import ROWS

D = "2026-11-10"
HEAD = {"head": {"prepared_by": "작성자", "date": "2026-11-20", "re": "협찬비 지급 검토", "scope": "2026년 11월 지급분"}}
SAMPLE = [
    {"이름": "가", "받는_사람": "국내개인", "금액": 500_000, "게시_의무": True, "계속_반복": True, "물적시설_고용": False},
    {"이름": "나", "받는_사람": "국내개인", "금액": 300_000, "게시_의무": True},
    {"이름": "다", "받는_사람": "국내과세사업자", "금액": 1_000_000, "게시_의무": True},
    {"이름": "라", "받는_사람": "해외개인", "금액": 2_000_000, "게시_의무": True, "국가": "미국"},
    {"이름": "마", "받는_사람": "국내개인", "형태": "판매연동수수료", "게시_의무": True},
    {"이름": "바", "받는_사람": "국내개인", "금액": 100_000, "게시_의무": True, "계속_반복": False},
]


def _matrix():
    """받는 쪽·형태·사실 값의 조합 — 도구가 낼 수 있는 행 종류를 고루 만든다."""
    rows = []
    for rec, fac, ob, amt in itertools.product((True, False, None), (True, False, None), (True, None), (40_000, 700_000, None)):
        row = {"받는_사람": "국내개인"}
        for k, v in (("계속_반복", rec), ("물적시설_고용", fac), ("게시_의무", ob), ("금액", amt)):
            if v is not None: row[k] = v
        rows.append(row)
    for who, place, lic in itertools.product(("해외개인", "해외법인"), ("국내", "국외", None), (True, False, None)):
        row = {"받는_사람": who, "국가": "미국", "금액": 3_000_000, "게시_의무": True}
        if place: row["용역_제공_장소"] = place
        if lic is not None: row["콘텐츠_이용허락"] = lic
        rows.append(row)
    rows += [{"받는_사람": "국내과세사업자", "금액": 1_100_000, "게시_의무": True}, {"받는_사람": "국내과세사업자"},
             {"받는_사람": "국내개인", "형태": "제품", "게시_의무": True}, {"받는_사람": "국내개인", "형태": "제품", "게시_의무": False},
             {"받는_사람": "국내개인", "형태": "판매연동수수료"}, {"받는_사람": "해외개인", "형태": "제품", "국가": "미국"},
             {"받는_사람": "국내개인", "금액": 50_000, "게시_의무": False}, {"받는_사람": "해외법인", "금액": 10_000},
             *[{"받는_사람": w, "형태": "제품", "금액": 90_000, **({} if o is None else {"게시_의무": o}), **({} if g is None else {"견본품": g})}
               for w in ("국내개인", "국내과세사업자", "국내면세사업자") for o in (True, False, None) for g in (True, False, None)],
             {"받는_사람": "국내면세사업자", "금액": 800_000, "게시_의무": True}, {"받는_사람": "국내면세사업자", "금액": 800_000, "물적시설_고용": False},
             {"받는_사람": "국내면세사업자", "금액": 800_000, "게시_의무": True, "물적시설_고용": True},
             {"받는_사람": "해외개인", "국가": "미국", "금액": 20_000_000, "미화_금액": 15_000, "게시_의무": True}]
    return [{"이름": f"r{n}", **r} for n, r in enumerate(rows, 1)]


MATRIX = _matrix()
CHUNKS = [MATRIX[i:i + sponsorship.MAX_ROWS] for i in range(0, len(MATRIX), sponsorship.MAX_ROWS)]


@pytest.fixture
def history(monkeypatch):
    monkeypatch.undo()   # conftest가 꺼 둔 연혁 재확인을 이 시험에서는 켠다
    monkeypatch.setattr(law, "_versions", lambda name: [dict(r) for r in ROWS.get(name, [])])
    monkeypatch.setattr(law, "today", lambda: "20261224")


def _two(rows=SAMPLE, day=D):
    r = payment_memo.two_versions(day, copy.deepcopy(rows))
    assert "error" not in r, r
    return r


# ── 기본 출력은 그대로 ──
NEW_KEYS = {"세무사용", "대표용", "대조", "대표용 글", "대표용 분량", "paths"}


def test_ordinary_memo_is_untouched_without_the_new_arguments(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(payment_memo, "build", lambda *a, **k: seen.append(a))
    r = tax_memo.build(tax_memo.example("ko"), check_only=True)
    assert r["ok"] and not r["warnings"] and not NEW_KEYS & set(r)
    r = tax_memo.build(tax_memo.example("ko"))                      # 파일을 쓰는 기본 길
    assert r["ok"] and not NEW_KEYS & set(r) and not seen           # 두 벌 쪽으로 가지 않는다
    assert [p.name for p in tmp_path.rglob("*.docx")] == [r["path"].rsplit("/", 1)[-1]]
    assert "_세무사용" not in r["path"] and "_대표용" not in r["path"]
    assert "드러날 가능성" not in _docx_text(r["path"])


def test_new_arguments_default_to_the_ordinary_memo():
    tool = next(t for t in asyncio.run(mcp.list_tools()) if t.name == "build_tax_memo")
    props = tool.input_schema["properties"]
    assert props["audience"]["default"] == "" and props["payment_review"]["default"] is None
    assert tool.input_schema["required"] == ["structure"]


def test_audience_alone_checks_the_ordinary_memo():
    """지급 검토 입력 없이 audience만 주면 일반 메모의 두 벌(test_tax_memo_owner_1225) — 구조가 모자라면 파일을 만들지 않는다."""
    r = tax_memo.build(HEAD, audience="owner")
    assert r["errors"] and "paths" not in r


# ── 두 벌이 같은 판정에서 나온다 ──
@pytest.mark.parametrize("rows", CHUNKS + [SAMPLE])
def test_two_versions_agree_on_every_row_kind(rows):
    r = _two(rows)
    assert r["대조"] == {"일치": True, "어긋남": []}
    tool = sponsorship.guide(D, copy.deepcopy(rows))
    a, o = r["세무사용"], r["대표용"]
    assert [d["결론"] for d in a["2. 행별 판정과 근거"]] == [e.get("결론", "") for e in tool["행"]]   # 판정은 도구 결과 그대로
    assert a["6. 질문 목록"] == tool["질문 목록"] and a["요약"] == tool["요약"]
    assert len(o["지금 할 일"]) + len(o["판단하지 않은 것"]) == len(rows)


def test_2027_rate_reaches_both_versions(history):
    r = _two([SAMPLE[0], SAMPLE[1]], "2027-01-05")
    assert r["대조"]["일치"]
    assert "지급액의 2%" in r["대표용"]["지금 할 일"][0]["할 일"] and "2%" in r["세무사용"]["2. 행별 판정과 근거"][0]["결론"]
    assert "지급액의 2%" in r["대표용"]["답해 주실 질문"][0]["답에 따라 달라지는 것"]


def test_owner_amounts_are_the_tool_amounts():
    r = _two()
    todo = {t["대상"]: t for t in r["대표용"]["지금 할 일"]}
    assert {"항목": "떼어 둘 소득세(판정 확인용)", "금액": "15,000원"} in todo["가"]["금액"]          # 500,000 × 3%
    assert {"항목": "세금계산서를 받지 않았을 때 가산세", "금액": "20,000원"} in todo["다"]["금액"]     # 1,000,000 × 2%
    assert [a["금액"] for a in todo["나"]["금액"]] == ["300,000원", "9,000원", "24,000원"]              # 두 결과의 세액을 모두 싣는다
    assert r["대표용"]["한 줄 결론"].startswith("협찬 지급·제공 6건 가운데 처리 방법이 정해진 것은 3건, 답을 주셔야 정해지거나 일부만 판단한 것은 2건, 이번에 판단하지 않은 것은 1건")


@pytest.mark.parametrize("damage, word", [
    (lambda o: o["지금 할 일"][0]["금액"].__setitem__(1, {"항목": "떼어 둘 소득세(판정 확인용)", "금액": "16,000원"}), "금액"),
    (lambda o: o["지금 할 일"][0].__setitem__("드러날 가능성", "낮음"), "등급"),
    (lambda o: o["지금 할 일"][0].__setitem__("할 일", "줄 때 지급액의 5%를 세금으로 뗍니다."), "5%"),
    (lambda o: o.__setitem__("한 줄 결론", o["한 줄 결론"].replace("3건", "4건")), "건수"),
    (lambda o: o["지금 할 일"].pop(), "1:1"),
    (lambda o: o["판단하지 않은 것"][0].__setitem__("까닭", "소득세법 제129조에 따라 판단하지 않았습니다."), "조문"),
    (lambda o: o["지금 할 일"][2].__setitem__("할 일", "원천징수는 하지 않습니다."), "세무 용어"),
    (lambda o: o["답해 주실 질문"][0].__setitem__("답에 따라 달라지는 것", "계속하는 일이면 지급액의 8%를 뗍니다."), "8%"),
    (lambda o: o["지금 할 일"][0].__setitem__("할 일", "세금 15,000원을 뗍니다."), "금액 칸"),
])
def test_cross_check_catches_a_version_that_drifts(damage, word):
    r = _two()
    owner = copy.deepcopy(r["대표용"])
    damage(owner)
    found = payment_memo.cross_check(r["세무사용"], owner)
    assert not found["일치"] and any(word in x for x in found["어긋남"]), found


def test_cross_check_catches_a_grade_without_basis():
    r = _two()
    adviser = copy.deepcopy(r["세무사용"])
    for basis in ("", "지급 내역이 세무서에 제출됨"):                # 비었거나 조문 번호 없는 설명뿐
        adviser["4. 드러날 가능성"]["행"][0]["항목"][0]["근거"] = basis
        found = payment_memo.cross_check(adviser, r["대표용"])
        assert not found["일치"] and any("근거 조문" in x for x in found["어긋남"])


# ── 등급 ──
def test_every_grade_names_the_records_and_a_statute():
    for key, x in payment_memo.EXPOSURE.items():
        assert x["어긋나는 경우"], key
        assert any(w in x["맞춰 보는 자료"] for w in ("↔", "제출되는 자료가 아님", "횟수")), key
        assert re.search(r"제\d+조", x["근거"]), key
        assert x["등급"] in payment_memo.GRADES or (x["등급"] is None and x["등급을 붙이지 않은 까닭"]), key
    assert set(payment_memo.GRADE_DEF) == set(payment_memo.GRADES)


def test_grades_by_row_kind():
    r = _two()
    by = {x["행"]: x for x in r["세무사용"]["4. 드러날 가능성"]["행"]}
    kinds = lambda name: [(i["구분"], i.get("등급")) for i in by[name]["항목"]]
    assert kinds("가") == [("사업소득 신고", "높음"), ("국내 사실", "낮음")] and by["가"]["등급"] == "높음"
    assert kinds("다") == [("세금계산서", "높음")]
    assert kinds("라") == [("해외 지급", None), ("해외 사실", "낮음")] and by["라"]["등급"] == "낮음"     # 통보 범위를 대조하지 않아 등급 없음
    todo = {t["대상"]: t["드러날 가능성"] for t in r["대표용"]["지금 할 일"]}
    assert todo["라"] == "낮음 · 일부는 등급 없음" and todo["가"] == "높음"                                # 등급을 못 붙인 항목을 대표용에서도 숨기지 않는다
    assert kinds("바") == [("반복 지급", "중간")]                                                          # 뗄 세액이 없는 행
    assert "마" not in by                                                                                  # 해석 미확보 행에는 등급 없음
    assert "외국환거래규정 제4-8조제1항제4호" in by["라"]["항목"][0]["등급을 붙이지 않은 까닭"]


@pytest.mark.parametrize("usd, grade", [(None, None), (10_000, None), (10_000.01, "높음"), (15_000, "높음")])
def test_overseas_grade_follows_the_bank_report_threshold(usd, grade):
    """외국환거래규정 제4-8조제1항제4호 — 한 건에 미화 1만불을 '초과'할 때만 통보 대상(1만불 이하·모름은 등급 없음)."""
    row = {"이름": "해외", "받는_사람": "해외법인", "국가": "미국", "금액": 20_000_000, "게시_의무": True, "용역_제공_장소": "국외", "콘텐츠_이용허락": False}
    r = _two([{**row, **({"미화_금액": usd} if usd is not None else {})}])
    pay = r["세무사용"]["4. 드러날 가능성"]["행"][0]["항목"][0]
    assert pay.get("등급") == grade and ("외국환거래규정 제4-8조" in pay["근거"]) == (grade is not None)
    assert r["대조"]["일치"] and (r["대표용"]["지금 할 일"][0]["드러날 가능성"] == "높음") == (grade is not None)


def test_overseas_rows_without_the_usd_amount_get_no_grade_from_the_payment_records():
    """미화 금액을 모르는 해외 행은 해외 지급 쪽 등급이 없고, 행 등급은 질문·조사로 확인하는 사실(낮음)에서만 온다."""
    rows = [r for r in MATRIX if r["받는_사람"].startswith("해외") and r.get("형태") is None and "미화_금액" not in r]
    assert len(rows) >= 18
    got = _two(rows)
    by = {x["행"]: x for x in got["세무사용"]["4. 드러날 가능성"]["행"]}
    judged = [d["행"] for d in got["세무사용"]["2. 행별 판정과 근거"] if d["상태"] != "판정하지 않음"]
    assert judged and set(by) == set(judged)
    for x in by.values():
        assert [(i["구분"], i.get("등급")) for i in x["항목"]] == [("해외 지급", None), ("해외 사실", "낮음")] and x["등급"] == "낮음"
    assert {t["드러날 가능성"] for t in got["대표용"]["지금 할 일"]} == {"낮음 · 일부는 등급 없음"}


@pytest.mark.parametrize("rows", CHUNKS)
def test_grade_is_kept_apart_from_amounts_and_never_predicts_enforcement(rows):
    r = _two(rows)
    text = json.dumps(r, ensure_ascii=False)
    for x in r["세무사용"]["4. 드러날 가능성"]["행"]:
        assert not re.search(r"\d{1,3}(,\d{3})+원", json.dumps(x, ensure_ascii=False))
    for word in ("추징됩니다", "추징될", "적발", "처벌", "세무조사를 받"):
        assert word not in text
    assert "추징·제재가 있을지는 이 도구가 말하지 않습니다" in r["세무사용"]["4. 드러날 가능성"]["주의"]


# ── 대표용은 쉬운 말 ──
@pytest.mark.parametrize("rows", CHUNKS)
def test_owner_version_has_no_citation_or_jargon(rows):
    o = _two(rows)["대표용"]
    shown = [o["한 줄 결론"], o["안내"]] + [t["할 일"] for t in o["지금 할 일"]] + [t["까닭"] for t in o["판단하지 않은 것"]] \
        + [q["답에 따라 달라지는 것"] for q in o["답해 주실 질문"]] + [q["질문"] for q in o["답해 주실 질문"]] \
        + [a["항목"] for t in o["지금 할 일"] for a in t["금액"]]
    shown.append(payment_memo.as_text("지급 검토", payment_memo.owner_sections(o)))          # 문서에 실리는 글 전체
    for text in shown:
        assert not re.search(r"제\s*\d+\s*조|시행령|\[\^", text), text
        assert not [w for w in payment_memo.JARGON if w in text], text


@pytest.mark.parametrize("rows", CHUNKS)
def test_every_owner_question_has_a_plain_wording_with_the_same_numbers(rows):
    r = _two(rows)
    original = {}
    for q in r["세무사용"]["6. 질문 목록"]:
        original.setdefault(q["질문"], []).append(q["답에 따라 바뀌는 것"])
    assert r["대표용"]["답해 주실 질문"]
    for q in r["대표용"]["답해 주실 질문"]:
        assert q["질문"] in payment_memo.PLAIN_CHANGES, q["질문"]                # 쉬운 말이 없는 질문이 대표용에 가지 않는다
        assert q["답에 따라 달라지는 것"] not in original[q["질문"]]
        nums = set(re.findall(r"\d+", q["답에 따라 달라지는 것"]))
        assert any(nums <= set(re.findall(r"\d+", src)) for src in original[q["질문"]]), q


def test_questions_of_undecided_rows_stay_in_the_adviser_version():
    r = _two()
    assert all("마" not in q["대상"] for q in r["대표용"]["답해 주실 질문"])
    undecided = r["세무사용"]["5. 판정하지 않은 것"][0]
    assert undecided["행"] == "마" and undecided["확인할 사실"] and undecided["내용"]["구분"] == "판매연동수수료"


def test_same_name_on_a_judged_and_an_undecided_row():
    """같은 사람에게 현금과 판매 연동 수수료를 따로 준 경우 — 판단하지 않은 행의 질문이 대표용으로 넘어가지 않는다."""
    rows = [{"이름": "가", "받는_사람": "국내개인", "금액": 500_000, "게시_의무": True, "계속_반복": True, "물적시설_고용": False},
            {"이름": "가", "받는_사람": "국내개인", "형태": "판매연동수수료"}]
    r = _two(rows)
    assert r["대조"]["일치"] and r["세무사용"]["5. 판정하지 않은 것"][0]["확인할 사실"]
    assert r["대표용"]["답해 주실 질문"] == [] and [t["세무사용 행"] for t in r["대표용"]["판단하지 않은 것"]] == [2]
    owner = copy.deepcopy(r["대표용"])
    q = r["세무사용"]["6. 질문 목록"][0]
    owner["답해 주실 질문"].append({"질문": q["질문"], "답에 따라 달라지는 것": "처리가 달라집니다.", "대상": ["가"], "세무사용 행": [2]})
    assert any("판단하지 않은 행의 질문" in x for x in payment_memo.cross_check(r["세무사용"], owner)["어긋남"])


def test_rows_with_the_same_action_share_one_line():
    rows = [{"이름": f"사업자{n}", "받는_사람": "국내과세사업자", "금액": 1_000_000 * n, "게시_의무": True} for n in (1, 2, 3)]
    r = _two(rows)
    table = payment_memo.owner_sections(r["대표용"])[1]["table"]
    assert len(table["rows"]) == 1 and len(r["대표용"]["지금 할 일"]) == 3
    assert "지급액 합계 6,000,000원(3건)" in table["rows"][0]["cells"][2]


# ── 파일 ──
def _docx_text(path):
    return re.sub(r"<[^>]+>", "", zipfile.ZipFile(path).read("word/document.xml").decode("utf-8"))


def test_build_writes_both_files_from_the_same_review():
    r = tax_memo.build(HEAD, payment_review={"payment_date": D, "rows": SAMPLE})
    assert r["errors"] == [] and r["대조"]["일치"] and set(r["paths"]) == {"세무사용", "대표용"}
    adviser, owner = _docx_text(r["paths"]["세무사용"]), _docx_text(r["paths"]["대표용"])
    assert "소득세법 제129조제1항제3호" in adviser and "드러날 가능성" in adviser and "질문 목록" in adviser
    assert "제129조" not in owner and "원천징수" not in owner and "지금 할 일" in owner and "15,000원" in owner
    assert r["대표용 글"].startswith("# 지급 검토 메모 — 대표용(한 장)")


def test_audience_picks_one_file_and_check_only_writes_none(tmp_path):
    review = {"payment_date": D, "rows": SAMPLE[:1]}
    r = tax_memo.build(HEAD, payment_review=json.dumps(review, ensure_ascii=False), audience="owner")
    assert list(r["paths"]) == ["대표용"] and r["path"].endswith("_대표용.docx") and r["ok"]
    r = tax_memo.build(HEAD, payment_review=review, check_only=True)
    assert "paths" not in r and r["path"] == "" and r["대표용"]["지금 할 일"]
    assert sorted(p.name for p in tmp_path.rglob("*.docx")) == ["세무메모_협찬비_지급_검토_대표용.docx"]


def test_adviser_only_and_unknown_audience(tmp_path):
    review = {"payment_date": D, "rows": SAMPLE}
    r = tax_memo.build(HEAD, payment_review=review, audience="adviser")
    assert list(r["paths"]) == ["세무사용"] and [p.name for p in tmp_path.rglob("*.docx")] == ["세무메모_협찬비_지급_검토_세무사용.docx"]
    r = tax_memo.build(HEAD, payment_review=review, audience="client")
    assert "audience" in r["error"] and len(list(tmp_path.rglob("*.docx"))) == 1


def test_owner_version_keeps_everything_when_it_fits_one_page():
    r = tax_memo.build(HEAD, payment_review={"payment_date": D, "rows": SAMPLE}, check_only=True)
    assert r["ok"] and r["대표용 분량"]["세무사용으로 넘긴 것"] == [] and r["대표용 분량"]["어림 쪽수"] <= payment_memo.OWNER_PAGES
    assert "넘긴 것" not in r["대표용 글"] and all(q["답에 따라 달라지는 것"] in r["대표용 글"] for q in r["대표용"]["답해 주실 질문"])


def test_owner_version_says_what_it_moved_to_the_adviser_version(monkeypatch):
    """한 장을 넘으면 뺀 것과 그것이 세무사용의 어느 절에 있는지 문서에 적는다. 할 일·등급·질문·판단하지 않은 것은 빼지 않는다."""
    o = _two()["대표용"]
    for level in (1, 2):
        text = payment_memo.as_text("x", payment_memo.owner_sections(o, level))
        for t in o["지금 할 일"]: assert t["할 일"] in text and t["드러날 가능성"] in text
        for q in o["답해 주실 질문"]: assert q["질문"] in text
        for t in o["판단하지 않은 것"]: assert t["까닭"] in text
        assert "세무사용 메모로 넘긴 것" in text and all(m in text for m in payment_memo.MOVES[1:level + 1])
    monkeypatch.setattr(payment_memo, "OWNER_PAGES", 0.85)
    r = tax_memo.build(HEAD, payment_review={"payment_date": D, "rows": SAMPLE}, check_only=True)
    assert r["ok"] and r["대표용 분량"]["세무사용으로 넘긴 것"] == list(payment_memo.MOVES[1:]) and "세무사용 메모로 넘긴 것" in r["대표용 글"]


def test_owner_version_without_questions_does_not_claim_it_moved_them(monkeypatch):
    monkeypatch.setattr(payment_memo, "OWNER_PAGES", 0.1)
    r = tax_memo.build(HEAD, payment_review={"payment_date": D, "rows": SAMPLE[:1]}, check_only=True)
    assert r["대표용"]["답해 주실 질문"] == [] and r["대표용 분량"]["세무사용으로 넘긴 것"] == [payment_memo.MOVES[1]]
    assert "질문마다" not in r["대표용 글"]


def test_owner_version_that_cannot_fit_is_flagged(monkeypatch):
    monkeypatch.setattr(payment_memo, "OWNER_PAGES", 0.3)
    r = tax_memo.build(HEAD, payment_review={"payment_date": D, "rows": SAMPLE}, check_only=True)
    assert not r["ok"] and any("한 장을 넘을 수 있습니다" in w for w in r["warnings"]) and r["대조"]["일치"]


def test_owner_line_height_does_not_depend_on_the_font():
    """줄 높이를 고정해 글꼴이 바뀌어도 쪽수가 같다 — 모든 문단이 exact이고 글자 크기의 1.33배보다 크다(맑은 고딕이 잘리지 않음)."""
    r = tax_memo.build(HEAD, payment_review={"payment_date": D, "rows": SAMPLE}, audience="owner")
    xml = zipfile.ZipFile(r["path"]).read("word/document.xml").decode("utf-8")
    paras = re.findall(r"<w:p>.*?</w:p>", xml, re.S)
    assert paras
    for p in paras:
        m = re.search(r'w:line="(\d+)" w:lineRule="exact"', p)
        assert m, p[:200]
        sizes = [int(x) for x in re.findall(r'<w:sz w:val="(\d+)"/>', p)]
        assert not sizes or int(m.group(1)) >= max(sizes) * 10 * 1.33


@pytest.mark.parametrize("structure, review, word", [
    ({"head": {"date": "2026-11-20"}}, {"payment_date": D, "rows": SAMPLE}, "head.prepared_by"),
    (HEAD, {"payment_date": D, "rows": SAMPLE, "extra": 1}, "알 수 없는 키"),
    (HEAD, {"payment_date": "2025-06-01", "rows": SAMPLE}, "2025.12.31. 이전"),
    (HEAD, {"payment_date": D, "rows": [{"받는_사람": "누구"}]}, "받는_사람"),
    (HEAD, {}, "payment_date"),
    (HEAD, [1], "객체"),
])
def test_bad_input_writes_nothing(structure, review, word, tmp_path):
    r = tax_memo.build(structure, payment_review=review)
    assert word in json.dumps(r, ensure_ascii=False) and not r.get("paths")
    assert not list(tmp_path.rglob("*.docx"))


@pytest.mark.parametrize("structure", ["[]", None, [1], "x"])
def test_structure_that_is_not_an_object_is_an_error_response(structure, tmp_path):
    from korean_tax_mcp import server
    tool = getattr(server.build_tax_memo, "fn", server.build_tax_memo)
    r = tool(structure=structure, payment_review={"payment_date": D, "rows": SAMPLE})
    assert "structure" in r["error"] and not list(tmp_path.rglob("*.docx"))


def test_english_request_is_answered_in_korean_with_a_warning():
    r = tax_memo.build(HEAD, lang="en", payment_review={"payment_date": D, "rows": SAMPLE[:1]}, check_only=True)
    assert any("국문으로만" in w for w in r["warnings"]) and r["lang"] == "ko"


def test_structure_content_beyond_head_is_reported_not_used():
    s = {**HEAD, "summary": [{"conclusion": "원천징수 5%", "basis": "x"}]}
    r = tax_memo.build(s, payment_review={"payment_date": D, "rows": SAMPLE[:1]}, check_only=True)
    assert any("head만" in w for w in r["warnings"]) and "5%" not in json.dumps(r["대표용"], ensure_ascii=False)
