"""research_issue — 시행일이 없는 조문을 같은 시행본으로 보지 않고, 확보한 조문 범위를 남기는지.

모든 조문 본문은 합성 문장이다(실제 법령 원문 아님). 네트워크를 부르지 않는다.
"""
from urllib.error import URLError

import pytest

from korean_tax_mcp import net, server, solar, timeline

LAW = "가상세법"
ART = "제10조"
OLD = "제10조(합성) ① 세율은 100분의 10으로 한다."
NEW = "제10조(합성) ① 세율은 100분의 12로 한다."


def _row(body, ef, where=None):
    row = {"법령": LAW, "조": ART, "본문": body}
    if ef is not None:
        row["적용 시행일"] = ef
    if where:
        row["원문 위치"] = where
    return row


def _fail():
    return net.Unreachable("law.go.kr", "timeout", 1)


@pytest.fixture
def setup(drf, law_today, monkeypatch):
    law_today("20261204")
    monkeypatch.setattr(solar, "available", lambda: False)
    monkeypatch.setattr(timeline.ntis, "basic_rules", lambda *a: {})
    monkeypatch.setattr(timeline.ntis, "exec_standards", lambda *a: {})

    def install(base, now, by_date, dates=("20260301",)):
        for as_of, row in [("20251231", base), *by_date.items(), ("20261204", now)]:
            if isinstance(row, Exception):
                drf.edition(LAW, as_of, as_of)
                key = drf.key("lawService.do", f"target=eflaw&MST={as_of}&efYd={as_of}&JO=001000")
                drf.responses[key] = row
                continue
            day = row["적용 시행일"]
            mst = row.get("원문 위치", day).split("lsiSeq=")[-1]
            if mst not in drf.documents:
                drf.statute(LAW, ART, row["본문"], mst=mst, effective=day)
                if "원문 위치" in row:
                    drf.editions[LAW][-1]["법령상세링크"] = row["원문 위치"]
        monkeypatch.setattr(timeline.ntis, "search", lambda *a: [{"문서번호": f"합성-{i}", "일자": d}
                                                                for i, d in enumerate(dates)])
    return install


@pytest.fixture
def compare_snapshots(drf, setup, monkeypatch):
    """기준일 조회 뒤 원자료가 정정된 상황. 각 묶음은 실제 요청과 응답 파서를 거친다."""
    registered = "20260701"
    batch = net.batch

    def record(row):
        where = row.get("원문 위치", "")
        mst = where.split("lsiSeq=")[-1] if where else "1"
        # DRF 연혁의 시행일은 문자열이다. 빈 칸도 그대로 조회한다.
        effective = str(row.get("적용 시행일", ""))
        edition = {"법령일련번호": mst, "시행일자": effective, "법령상세링크": where}
        drf.history(lambda name: [edition] if name == LAW else [])
        drf.article(mst, ART, row["본문"])
        return ("lawService.do", f"target=eflaw&MST={mst}&efYd={effective}&JO=001000")

    def compare(base, ruling, lang="ko"):
        record(base)
        dated_calls = []

        def fetch(fn, items):
            items = list(items)
            if items == [registered]:
                request = record(ruling)
                start = len(drf.calls)
                results = batch(fn, items)
                dated_calls.extend(call for call in drf.calls[start:] if call == request)
                return results
            return batch(fn, items)

        with monkeypatch.context() as patch:
            patch.setattr(timeline.ntis, "search", lambda *args: [{"일자": registered}])
            patch.setattr(net, "batch", fetch)
            result = server.research_issue(LAW, ART, period="20260630", lang=lang)
        assert len(dated_calls) == 1
        return result

    return compare


def _call(lang="ko"):
    return server.research_issue(LAW, ART, period="2025", lang=lang)


def test_both_dates_missing_with_different_text_is_not_same_version(compare_snapshots):
    rows = _row(OLD, None), _row(NEW, None)
    ruling = compare_snapshots(*rows)["해석·판례"][0]
    assert ruling["기준일 조문과"] == "확인 불가"
    assert "모두 적용 시행일 없음" in ruling["기준일 조문과 상세"]
    assert "본문이 달라" in ruling["기준일 조문과 상세"]

    en = compare_snapshots(*rows, lang="en")["rulings_and_decisions"][0]
    assert en["vs_base_date_text"] == "cannot check"


def test_both_dates_missing_with_same_text_only_reports_text(compare_snapshots):
    row = _row(OLD, None)
    ruling = compare_snapshots(row, row)["해석·판례"][0]
    assert ruling["기준일 조문과"] == "확인 불가"
    assert "본문은 동일하나 같은 시행본인지 확인하지 못함" in ruling["기준일 조문과 상세"]


@pytest.mark.parametrize("base_ef, ruling_ef, missing", [
    (None, "20260101", "기준일 조문"),
    ("20250101", None, "등록일 조문"),
])
def test_one_date_missing_is_not_same_version(compare_snapshots, base_ef, ruling_ef, missing):
    ruling = compare_snapshots(_row(OLD, base_ef), _row(OLD, ruling_ef))["해석·판례"][0]
    assert ruling["기준일 조문과"] == "확인 불가"
    assert ruling["기준일 조문과 상세"].startswith(missing + " 적용 시행일 없음")


@pytest.mark.parametrize("base_ef, ruling_ef, side", [
    ("20260230", "20260230", "기준일 조문·등록일 조문 모두"),
    ("2025-02-29", "20240229", "기준일 조문"),
    ("20240229", "2026.04.31", "등록일 조문"),
])
@pytest.mark.parametrize("ruling_body, text_detail", [
    pytest.param(OLD, "본문은 동일", id="same-text"),
    pytest.param(NEW, "본문이 달라", id="different-text"),
])
def test_impossible_edition_date_reports_only_text_comparison(compare_snapshots, base_ef, ruling_ef, side,
                                                            ruling_body, text_detail):
    rows = _row(OLD, base_ef), _row(ruling_body, ruling_ef)
    ruling = compare_snapshots(*rows)["해석·판례"][0]
    assert ruling["기준일 조문과"] == "확인 불가"
    assert ruling["기준일 조문과 상세"].startswith(side + " 적용 시행일이 유효하지 않음")
    assert text_detail in ruling["기준일 조문과 상세"]
    assert compare_snapshots(*rows, lang="en")["rulings_and_decisions"][0]["vs_base_date_text"] == "cannot check"


@pytest.mark.parametrize("ruling_ef", ["20240229", "2024-02-29", "2024.02.29", 20240229])
def test_same_leap_day_is_same_version_across_date_formats(compare_snapshots, ruling_ef):
    rows = _row(OLD, "20240229"), _row(OLD, ruling_ef)
    # 이전에 보관한 행에는 정수 시행일도 있다. DRF 문자열 변환 전의 값도 검사한다.
    assert timeline._vs_base(rows[0], OLD, rows[1]) == ("같은 시행본", None)
    ruling = compare_snapshots(*rows)["해석·판례"][0]
    assert ruling["기준일 조문과"] == "같은 시행본"
    assert "기준일 조문과 상세" not in ruling
    assert compare_snapshots(*rows, lang="en")["rulings_and_decisions"][0]["vs_base_date_text"] == "same version"


def test_same_identifier_is_same_version_in_both_languages(setup):
    where = "https://www.law.go.kr/lsInfoP.do?efYd=20250101&lsiSeq=1"
    base = _row(OLD, "20250101", where)
    setup(base, base, {"20260301": base})
    result = _call()
    assert result["해석·판례"][0]["기준일 조문과"] == "같은 시행본"
    assert "기준일 조문과 상세" not in result["해석·판례"][0]
    assert result["현행과 비교"]["조문 변경"].startswith("없음")

    en = _call("en")
    assert en["rulings_and_decisions"][0]["vs_base_date_text"] == "same version"
    # 양쪽 조문을 모두 확보하면 기존 응답 모양 그대로(확인 칸 없음).
    assert "evidence" not in en["vs_current"]
    assert "확인" not in result["현행과 비교"]


def test_same_date_but_different_source_location_is_different_version(compare_snapshots):
    base = _row(OLD, "20250101", "https://www.law.go.kr/lsInfoP.do?efYd=20250101&lsiSeq=1")
    other = _row(OLD, "20250101", "https://www.law.go.kr/lsInfoP.do?efYd=20250101&lsiSeq=2")
    assert compare_snapshots(base, other)["해석·판례"][0]["기준일 조문과"] == "다른 시행본(20250101)이나 이 조 본문 동일"


def test_same_identifier_with_different_text_is_held(compare_snapshots):
    ruling = compare_snapshots(_row(OLD, "20250101"), _row(NEW, "20250101"))["해석·판례"][0]
    assert ruling["기준일 조문과"] == "확인 불가"
    assert "판단 보류" in ruling["기준일 조문과 상세"]


def test_different_version_with_same_text(setup):
    setup(_row(OLD, "20250101"), _row(OLD, "20260101"), {"20260301": _row(OLD, "20260101")})
    assert _call()["해석·판례"][0]["기준일 조문과"] == "다른 시행본(20260101)이나 이 조 본문 동일"
    en = _call("en")["rulings_and_decisions"][0]
    assert en["vs_base_date_text"] == "different version (20260101), same article text"


def test_table_borders_in_current_and_ruling_comparisons(setup):
    base = _row("┌───┐\n│공제액 = 10│\n└───┘", "20250101")
    later = _row("공제액=10", "20260101")
    setup(base, later, {"20260301": later})
    result = _call()
    assert result["현행과 비교"]["조문 변경"] == "없음(요청 조문 본문 동일)"
    assert result["해석·판례"][0]["기준일 조문과"] == "다른 시행본(20260101)이나 이 조 본문 동일"


def test_changed_number_inside_same_table_borders(setup):
    table = "┌───┐\n│공제액 = {}│\n└───┘"
    base = _row(table.format(10), "20250101")
    later = _row(table.format(11), "20260101")
    setup(base, later, {"20260301": later})
    result = _call()
    assert result["현행과 비교"]["조문 변경"] == "있음 — 현행 조문을 그대로 적용하면 안 됨"
    assert result["해석·판례"][0]["기준일 조문과"] == "조문 개정 후(20260101) — 인용 전 차이 확인"


def test_amended_text_and_partial_ruling_failure(setup, drf):
    setup(_row(OLD, "20250101"), _row(NEW, "20260501"),
          {"20260301": _row(NEW, "20260101"), "20260401": _fail()},
          dates=("20260301", "20260401", "", "20260401"))
    result = _call()
    first, failed, undated, repeated = result["해석·판례"]
    request = ("lawService.do", "target=eflaw&MST=20260401&efYd=20260401&JO=001000")
    assert drf.calls.count(request) == 1
    assert repeated["기준일 조문과"] == failed["기준일 조문과"]
    assert first["기준일 조문과"] == "조문 개정 후(20260101) — 인용 전 차이 확인"
    assert failed["기준일 조문과"] == "확인 불가"
    assert undated["기준일 조문과"] == "등록일 미상"
    assert "20260401 등록일 조문" in result["부분 결과"]
    assert result["현행과 비교"]["조문 변경"] == "있음 — 현행 조문을 그대로 적용하면 안 됨"

    en = _call("en")
    assert en["rulings_and_decisions"][0]["vs_base_date_text"] == \
        "issued after amendment (20260101) — check differences before citing"
    assert en["vs_current"]["article_changed"] == "changed — do not apply the current text"


def test_current_lookup_failure_keeps_base_date_article(setup):
    setup(_row(OLD, "20250101"), _fail(), {"20260301": _row(OLD, "20250101")})
    result = _call()
    vs = result["현행과 비교"]
    assert vs["기준일 시행본"] == "20250101" and vs["현행 시행본"] is None
    assert vs["조문 변경"] == "확인 불가"
    assert vs["확인"] == {"기준일 시행본": "확인", "현행 시행본": "조회 실패"}
    assert "현행과 비교" in result["부분 결과"]
    # 현행 조회가 실패해도 기준일 조문끼리의 비교는 그대로 한다.
    assert result["해석·판례"][0]["기준일 조문과"] == "같은 시행본"

    en = _call("en")["vs_current"]
    assert en["version_at_base_date"] == "20250101"
    assert en["evidence"] == {"version_at_base_date": "verified", "current_version": "lookup failed"}


def test_base_date_lookup_failure_keeps_current_article(setup, drf):
    error = URLError("기준일 조회 실패")
    setup(error, _row(OLD, "20260101"), {"20250301": _row(NEW, "20250201")}, dates=("20250301",))
    result = _call()
    assert ("lawService.do", "target=eflaw&MST=20251231&efYd=20251231&JO=001000") in drf.calls
    assert ("lawService.do", "target=eflaw&MST=20250201&efYd=20250201&JO=001000") not in drf.calls
    assert result["그 해 조문(3단)"] == {"error": str(error)}
    assert result["부분 결과"] == {"그 해 조문(3단)": str(error)}
    assert result["현행과 비교"] == {"기준일 시행본": None, "현행 시행본": "20260101", "조문 변경": "확인 불가",
                                "확인": {"기준일 시행본": "조회 실패", "현행 시행본": "확인"}}
    assert "기준일 조문과" not in result["해석·판례"][0]


def test_error_row_placeholder_is_not_compared_as_text(setup, drf):
    row = _row(NEW, "20260101")
    setup(_row(OLD, "20250101"), row, {"20260301": row})
    key = drf.key("lawService.do", "target=eflaw&MST=20260101&efYd=20260101&JO=001000")
    drf.responses[key] = {"error": "조문 조회 오류"}
    result = _call()
    assert result["현행과 비교"]["조문 변경"] == "확인 불가"
    assert result["현행과 비교"]["확인"]["현행 시행본"] == "조문 없음"
    assert result["해석·판례"][0]["기준일 조문과"] == "확인 불가"


def test_legacy_rows_and_positional_call_keep_contract(setup, compare_snapshots):
    """원문 위치가 없는 이전 형태의 조문 행과 위치 인자 호출도 기존 키를 그대로 돌려준다."""
    setup(_row(OLD, "20250101"), _row(OLD, "20250101"), {"20260301": _row(OLD, "20250101")})
    result = timeline.research(LAW, ART, "2025", None, 8, None, None)
    assert result["해석·판례"][0]["기준일 조문과"] == "같은 시행본"
    # 한쪽에만 원문 위치가 있어도 시행일이 같으면 같은 시행본이다.
    result = compare_snapshots(
        _row(OLD, "20250101", "https://www.law.go.kr/lsInfoP.do?efYd=20250101&lsiSeq=1"),
        _row(OLD, "20250101"),
    )
    for key in ("기준일", "기준일 근거", "법령", "조", "그 해 조문(3단)", "현행과 비교",
                "기본통칙", "집행기준", "해석·판례", "주의"):
        assert key in result
    assert {"기준일 시행본", "현행 시행본", "조문 변경"} <= set(result["현행과 비교"])
    assert result["해석·판례"][0]["기준일 조문과"] == "같은 시행본"
