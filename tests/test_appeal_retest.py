"""보관된 검색 목록·상세 문서와 시행본으로 불복서 인용과 안내를 재현한다."""
import asyncio
import json
from pathlib import Path

import pytest

from korean_tax_mcp import ntis, verified_window
from korean_tax_mcp.server import mcp


def fixture(name):
    return json.loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8"))


RECORD = fixture("appeal_retest.json")
ARTICLES = fixture("appeal_retest_law_articles.json")


def call(tool, **kwargs):
    response = asyncio.run(mcp.call_tool(tool, kwargs))
    return json.loads(response.content[0].text)


@pytest.fixture
def nts(monkeypatch):
    # 이 조회원의 모집단은 보관 응답에서 옮긴 문서들이다. 전체건수와 페이지는 이 목록으로 계산한다.
    catalog = {k: list(v) for k, v in RECORD["번호별 문서"].items()}
    by_id = {r["DOC_ID"]: r for rows in catalog.values() for r in rows}

    def action(name, args):
        if name == "ASIQTB002PR01":
            key = args["dcmDVO"]["ntstDcmId"]
            if key == "010000000000001276":
                return RECORD["상세 응답"]
            if key == "000000000000115462":
                return {"dcmDVO": RECORD["소득금액변동통지 판결"]}
            row = by_id[key]
            return {"dcmDVO": {"ntstDcmDscmCntn": row["NTST_DCM_DSCM_CNTN"],
                               "ntstDcmTtl": row["TTL"], "ntstDcmGistCntn": row["GIST_CNTN"],
                               "ntstDcmRgtDt": row["NTST_DCM_RGT_DT"][:8]}}
        assert name == "ASEISA001MR01"
        start = args["startCount"] - 1
        key = args["schVcb"]
        collection = "precedent" if key.startswith(("조심", "심사-", "대법원")) else "question"
        rows = catalog.get(key, []) if args["collection"] == collection else []
        return {"searchResultVO": {"collectionList": [
            {"nameEn": args["collection"], "totalCount": len(rows),
             "resultList": rows[start:start + int(args["viewCount"])]}]}}

    monkeypatch.setattr(ntis, "_act", action)
    return catalog


@pytest.fixture
def statutes(drf):
    editions = set()
    for row in ARTICLES:
        if row["판"] not in editions:
            drf.edition(row["법령"], row["판"], row["시행일"])
            editions.add(row["판"])
        drf.article(row["판"], row["조"], row["조"] + "\n" + row["본문"])
    return drf


@pytest.mark.parametrize(("text", "day", "date", "title"), [
    ("거주기간은 실제 거주기간을 통산한다(재산세과-646, 2009. 2. 24.).", "20250620", "2009.02.24.", "거주기간"),
    ("동일인 가지급금과 가수금은 상계한다(법인46012-2035, 1997. 7. 23.).", "20241231", "1997.07.23.", "가지급금"),
])
def test_exact_number_and_date(nts, text, day, date, title):
    row, = call("verify_citations", text=text, as_of=day)["문서번호"]
    assert (row["결과"], row["일자"], row["인용 날짜"]) == ("확인", date, date)
    assert title in row["제목"] and len(row["후보"]) > 1


def test_distinct_dates_for_same_number_and_undated_candidate_list(nts):
    result = call("verify_citations", text="재산세과-646(2009-02-24), 재산세과-646(2009.11.05), 재산세과-646.")
    first, second, undated = result["문서번호"]
    assert first["일자"] == "2009.02.24." and second["일자"] == "2009.11.05."
    assert all(r["결과"] == "확인" for r in (first, second))
    assert undated["결과"] == "여러 건, 날짜 필요" and "확인 안 된 것 1건" in result["요약"]
    assert {r["일자"] for r in undated["후보"]} == {"2009.11.05.", "2009.02.24.", "2010.08.27."}
    assert all(r["문서번호"] == "재산세과-646" and r["제목"] and r["요지"] for r in undated["후보"])


def test_wrong_date_and_single_document_topic(nts):
    row, = call("verify_citations", text="…상계한다(법인세과-476, 2011. 5. 25.).", as_of="20241231")["문서번호"]
    assert row["결과"] == "날짜 불일치"
    assert "2010.05.25." in [r["일자"] for r in row["후보"]]
    nts["법인세과-476"] = nts["법인세과-476"][:1]
    single, = call("verify_citations", text="법인세과-476")["문서번호"]
    assert single["결과"] == "확인"
    unrelated, = call("verify_citations", text="소프트웨어 개발업(법인세과-476)")["문서번호"]
    assert "주제 다름 의심" in unrelated["결과"]


@pytest.mark.parametrize("failure", ["total", "short", "missing_collection", "second_page", "repeated_page", "unknown_date"])
def test_incomplete_candidate_lookup_never_verifies(monkeypatch, failure):
    row = RECORD["번호별 문서"]["재산세과-646"][1]
    def action(name, args):
        assert name == "ASEISA001MR01"
        if failure == "second_page" and args["startCount"] > 1:
            raise TimeoutError("추가 페이지 시간 초과")
        page = [row]
        count = 1
        if failure in ("second_page", "repeated_page"):
            page = [dict(row, DOC_ID=str(i)) for i in range(30)]
            count = 60
        elif failure == "short":
            count = 10
        elif failure == "unknown_date":
            page = [dict(row, NTST_DCM_RGT_DT="", DOCU_NO_STR1="")]
        data = {"nameEn": "question", "resultList": page}
        if failure != "total":
            data["totalCount"] = count
        return {"searchResultVO": {"collectionList": [] if failure == "missing_collection" else [data]}}

    monkeypatch.setattr(ntis, "_act", action)
    result = call("verify_citations", text="재산세과-646(2009-02-24)")
    assert result["문서번호"][0]["결과"] == "후보 확인 불가" and "확인 안 된 것 1건" in result["요약"]


def test_complete_second_page_contains_the_cited_document(nts):
    rows = nts["재산세과-646"]
    rows[:0] = [dict(rows[0], DOC_ID=str(i), NTST_DCM_DSCM_CNTN=f"재산세과-{i}") for i in range(30)]
    matched, = call("verify_citations", text="재산세과-646(2009-02-24)")["문서번호"]
    assert matched["결과"] == "확인" and matched["일자"] == "2009.02.24."


def test_mixed_draft_uses_the_selected_editions(statutes, nts):
    args = RECORD["절차·실체 혼합 입력"]
    old = call("verify_citations", **args)
    assert "실체·절차 조문이 섞여" in old["주의"]
    assert {r["기준일"] for r in old["조문"]} == {"20261227"}
    split = call("verify_citations", text=args["text"], as_of="20241231", procedure_as_of="20261227")
    assert [r["인용"] for r in split["조문"]] == [r["인용"] for r in old["조문"]]
    assert all(r["결과"] == "확인" for r in old["조문"])
    assert {r["인용"] for r in split["문서번호"]} == set(nts) - {"재산세과-646"}
    assert all(r["결과"] == "확인" for r in split["문서번호"])
    for row in split["조문"]:
        procedural = row["인용"].startswith("국세기본법")
        assert row["결과"] == "확인"
        assert (row["기준일 구분"], row["기준일"]) == (("절차", "20261227") if procedural else ("기본", "20241231"))
        name = row["인용"].split(" 제", 1)[0]
        assert row["적용 시행일"] == ("20261002" if procedural else next(
            s["시행일"] for s in ARTICLES if s["법령"] == name and s["시행일"].startswith("2024")))
    assert "error" in call("verify_citations", text=args["text"], procedure_as_of="20261301")


def test_local_procedure_and_tax_liability_select_dates_within_the_same_act(statutes):
    result = call("verify_citations", text="지방세기본법 제96조 및 제34조, 국세기본법 제12조 및 제21조",
                  as_of="20241231", procedure_as_of="20261227")
    assert [r["기준일"] for r in result["조문"]] == ["20261227", "20241231", "20261227", "20241231"]


def test_quoted_non_tax_act_stays_out_of_scope(statutes):
    args = {"text": "「소프트웨어 진흥법」 제2조제3호 및 제61조, 「지방세기본법」 제96조, 민법 제157조", "as_of": "20261227"}
    out = call("verify_citations", **args)
    assert [r["결과"] for r in out["조문"]] == ["검증 범위 밖 법령", "검증 범위 밖 법령", "확인", "검증 범위 밖 법령"]
    assert out["조문"][0]["인용"] == "소프트웨어 진흥법 제2조 제3호"
    assert "형식 미인식" not in out


def test_recorded_appeals(statutes, monkeypatch):
    history = fixture("practice_1227_appeal.json")["연혁 재확인"]
    monkeypatch.setattr(verified_window, "recheck", lambda laws, *args: history[laws[0]])
    a1, a2, a3 = [call("tax_appeal_path", **args) for args in RECORD["불복 입력"]]
    interest, expense = a1["쟁점별 증빙 목록"]
    assert interest["다툴 사실"] != expense["다툴 사실"]
    assert "소득세 대납액" not in str([interest, expense]) and "업무에 쓰였고" not in str(interest)
    assert "인정이자조정명세서" in str(interest) and "인정이자조정명세서" not in str(expense)
    offset, = [fact for fact in expense["다툴 사실"] if "각각의 약정" in fact["사실"]]
    ref = offset["근거 조문"][-1]
    assert ref["원문 대조"] == "함" and ref["원문 발췌"] in next(s["본문"] for s in ARTICLES if s["판"] == "266387" and s["조"] == "제28조")
    judgment = RECORD["소득금액변동통지 판결"]
    assert "항고소송" in judgment["ntstDcmGistCntn"] and "2002두1878" in a1["받은 날 안내"]
    assert "국세기본법 제55조제1항" in a1["받은 날 안내"]
    assert a2["쟁점별 증빙 목록"][0]["맞춘 표 쟁점"] == "취득세 대도시 중과 제외 업종 직접 사용"
    acquisition, = a2["쟁점별 증빙 목록"]
    assert acquisition["쟁점"] == "대도시 법인 중과"
    registration, = [fact for fact in acquisition["다툴 사실"] if "본점·주사무소" in fact["사실"]]
    article, = registration["근거 조문"]
    assert article["조문"] == "지방세법 제13조제2항제1호" and article["원문 대조"] == "함"
    statute = next(s for s in ARTICLES if s["법령"] == "지방세법" and s["조"] == "제13조" and s["판"] == "257489")
    assert article["원문 발췌"] == next(line for line in statute["본문"].splitlines() if line.startswith("1. "))
    decision, review = a2["다른 경로"][1]["근거 조문"]
    body = next(s["본문"] for s in ARTICLES if s["법령"] == "지방세기본법")
    assert decision["원문 발췌"] in body and "신청을 받은 날부터 90일" in decision["원문 발췌"]
    assert review["원문 발췌"] in body and "재조사 결정일부터 60일" in review["원문 발췌"]
    assert any("재산세과-646(2009. 2. 24.)" in note for note in a3["쟁점별 증빙 목록"][0]["안내"])


@pytest.mark.parametrize("issue", ["대도시 법인 중과", "대도시 중과", "법인 대도시 중과세", "대도시 부동산 취득 중과"])
def test_aliases_require_acquisition_tax(statutes, issue):
    args = RECORD["불복 입력"][1]
    for tax in ("취득세", "등록면허세"):
        out = call("tax_appeal_path", **{**args, "local_tax_item": tax, "issues": [{"issue": issue, "tax": tax}]})
        assert bool(out["쟁점별 증빙 목록"][0]["다툴 사실"]) == (tax == "취득세")


def test_recorded_detail_includes_reply_and_question(nts):
    row = call("get_tax_ruling", id="010000000000001276")
    assert row["문서번호"] == "법인46012-2035" and row["등록일"] == "1997.07.23."
    assert "가지급금의 적수에서 가수금의 적수를 차감하고 계산한다." in row["본문"]
    assert "[ 질 의 ]" in row["본문"] and "잘림" not in row


def test_issued_date_in_document_number_precedes_registration_date(nts):
    row = dict(nts["재산세과-646"][1], NTST_DCM_DSCM_CNTN="재산세과-646(2009. 2. 24.)",
               NTST_DCM_RGT_DT="20091202000000")
    nts["재산세과-646"] = [row]
    result, = call("verify_citations", text="재산세과-646(2009.02.24)")["문서번호"]
    assert result["결과"] == "확인" and result["일자"] == "2009.02.24."


def test_same_number_and_same_date_are_still_ambiguous(nts):
    rows = nts["재산세과-646"]
    rows.append(dict(rows[1], DOC_ID="010000000000000001"))
    result, = call("verify_citations", text="재산세과-646(2009-02-24)")["문서번호"]
    assert result["결과"] == "후보 확인 불가" and len(result["후보"]) == len(rows)


def test_only_registration_date_cannot_decide_a_citation(nts):
    source = RECORD["소득금액변동통지 판결"]
    number = "대법원 2002두1878"
    nts[number] = [{"DOC_ID": "000000000000115462", "NTST_DCM_DSCM_CNTN": source["ntstDcmDscmCntn"],
                    "NTST_DCM_RGT_DT": "20060530", "GIST_CNTN": source["ntstDcmGistCntn"]}]
    row, = call("verify_citations", text="대법원 2006. 4. 20. 선고 2002두1878 전원합의체 판결")["문서번호"]
    assert row["결과"] == "확인" and row["인용 날짜"] == "2006.04.20."
    assert row["날짜 대조"] == "날짜 대조 안 함(등록일만 있음)"
    assert row["후보"][0]["일자 기준"] == row["일자 기준"] == "등록일"

    nts["재산세과-646"] = [dict(item, DOCU_NO_STR1="") for item in nts["재산세과-646"]]
    ambiguous, = call("verify_citations", text="재산세과-646(2009.02.24.)")["문서번호"]
    assert ambiguous["결과"] == "후보 확인 불가"
    nts["재산세과-646"] = nts["재산세과-646"][:1]
    single, = call("verify_citations", text="재산세과-646(2009.02.24.)")["문서번호"]
    assert single["결과"] == "확인" and single["날짜 대조"] == row["날짜 대조"]


@pytest.mark.parametrize("number", ["재산세과-646", "대법원 2002두1878", "조심 2019서3905"])
@pytest.mark.parametrize(("cited", "registered", "status"), [
    ("2009.02.24.", "2009.12.02.", "확인"),
    ("2009.12.02.", "2009.12.02.", "확인"),
    ("2009.12.03.", "2009.12.02.", "날짜 불일치"),
    ("2015.02.24.", "2009.12.02.", "날짜 불일치"),
    ("1990.02.24.", "2009.12.02.", "후보 확인 불가"),
    ("2009.12.31.", "2010.01.01.", "후보 확인 불가"),
    ("2009.12.31.", "2010.02.28.", "후보 확인 불가"),
])
def test_cited_date_against_registration_only(monkeypatch, number, cited, registered, status):
    hit = {"문서번호": number, "일자": registered, "일자 기준": "등록일", "id": "123456789012"}
    monkeypatch.setattr(ntis, "citation_candidates", lambda query: [hit])
    monkeypatch.setattr(ntis, "document", lambda doc_id: {"문서번호": number, "등록일": registered})
    text = (f"대법원 {cited} 선고 2002두1878" if number.startswith("대법원") else f"{number}({cited})")
    out = call("verify_citations", text=text)
    row, = out["문서번호"]
    assert (row["결과"], row["인용 날짜"], row["일자"], row["일자 기준"]) == (status, cited, registered, "등록일")
    assert row["후보"][0]["일자"] == registered
    if status == "날짜 불일치":
        assert row["이유"] == "인용 날짜가 등록일보다 뒤임"
    else:
        assert row["날짜 대조"] == "날짜 대조 안 함(등록일만 있음)"
    assert f"확인 안 된 것 {int(status != '확인')}건" in out["요약"]


def test_citation_reads_its_own_judgment_header(monkeypatch):
    record = RECORD["판결 표제부"]
    monkeypatch.setattr(ntis, "citation_candidates", lambda number: [record["후보"]])
    monkeypatch.setattr(ntis, "document", lambda doc_id: record["상세"])
    right, wrong = call("verify_citations", text=(
        "서울고법 2013. 6. 5. 선고 2012누33128 판결. 서울고법 2012. 10. 10. 선고 2012누33128 판결."
    ))["문서번호"]
    assert right["결과"] == "확인" and right["일자 기준"] == "선고일"
    assert wrong["결과"] == "날짜 불일치" and wrong["일자"] == right["일자"]


def test_filing_date_and_geographic_tax_items(statutes):
    result = call("verify_citations", text="지방세기본법 제8조, 지방세기본법 제50조, 국세기본법 제45조의2",
                  as_of="20241231", procedure_as_of="20261227")
    assert [(r["기준일 구분"], r["기준일"]) for r in result["조문"]] == [
        ("기본", "20241231"), ("절차", "20261227"), ("절차", "20261227")]


def test_english_article_date_type_and_document_date_basis(statutes, nts):
    out = call("verify_citations", text="지방세기본법 제8조 및 제50조. 재산세과-646(2009.02.24.)",
               as_of="20241231", procedure_as_of="20261227", lang="en")
    assert [row["as_of_type"] for row in out["articles"]] == ["default", "procedure"]
    doc, = out["doc_no"]
    assert doc["date_basis"] == "date in ruling number index"


def test_citation_date_requires_a_boundary(nts):
    bare, = call("verify_citations", text="재산세과-646 2009.11.05. 취득 거주기간")["문서번호"]
    assert bare["결과"] == "여러 건, 날짜 필요" and "인용 날짜" not in bare
    for text in ("재산세과-646(2009년 2월 24일)", "2009. 2. 24. 회신한 재산세과-646"):
        matched, = call("verify_citations", text=text)["문서번호"]
        assert matched["결과"] == "확인" and matched["인용 날짜"] == "2009.02.24."


def test_whitespace_in_duplicate_body_fields_does_not_use_the_excerpt_limit(monkeypatch):
    detail = RECORD["상세 응답"]
    question = detail["dcmHwpEditorDVOList"][0]["dcmFleByte"]
    reply = detail["dcmDVO"]["ntstDcmCntn"]
    duplicate = "  ".join(question.split())
    monkeypatch.setattr(ntis, "_act", lambda *args: {
        "dcmDVO": {"ntstDcmCntn": question, "ntstDcmRplyCntn": reply},
        "dcmHwpEditorDVOList": [{"dcmFleByte": duplicate}, {"dcmFleByte": reply.replace(" ", "\n")}],
    })
    expected = ntis._clean(question) + "\n" + reply
    row = call("get_tax_ruling", id="010000000000001276")
    assert ntis.document("010000000000001276", limit=len(expected))["본문"] == expected
    assert row["본문"] == expected and "잘림" not in row


@pytest.mark.parametrize(("question", "reply"), [
    ("과세합니다", "귀 질의의 경우 과세합니다"),
    ("10%와 10 % 중 어떤 표기를 쓰는가", "10 %"),
    ("10%", "10 %"),
])
def test_question_and_reply_remain_separate_when_their_text_overlaps(monkeypatch, question, reply):
    monkeypatch.setattr(ntis, "_act", lambda *args: {
        "dcmDVO": {"ntstDcmCntn": question, "ntstDcmRplyCntn": reply},
        "dcmHwpEditorDVOList": [{"dcmFleByte": reply.replace(" ", "\n")}],
    })
    row = call("get_tax_ruling", id="010000000000001276")
    assert row["본문"] == question + "\n" + reply


def test_tribunal_date_uses_the_source_field(nts, monkeypatch):
    from korean_tax_mcp import tribunal

    row = RECORD["재결례 의결일자"]
    monkeypatch.setattr(tribunal, "search", lambda *a, **kw: {"목록 완전": True, "결과": [row]})
    ministry, = call("verify_citations", text=f"{row['문서번호']}({row['일자']})")["문서번호"]
    assert ministry["결과"] == "확인" and ministry["일자 기준"] == "의결일자"
    ntis_only, = call("verify_citations", text="조심 2019서3905(2020.08.04.)")["문서번호"]
    assert ntis_only["결과"] == "확인" and ntis_only["날짜 대조"] == "날짜 대조 안 함(등록일만 있음)"


def test_ruling_date_from_its_own_header(monkeypatch):
    detail = RECORD["예규 표제부"]
    # 일자 기준이 등록일뿐인 목록이라도 상세의 표제부에 자기 문서 날짜가 있다.
    monkeypatch.setattr(ntis, "citation_candidates", lambda number: [
        {"문서번호": detail["문서번호"], "일자 기준": "등록일", "id": detail["id"]},
    ])
    monkeypatch.setattr(ntis, "document", lambda doc_id: detail)
    result, = call("verify_citations", text=detail["본문"].split("]")[1].strip())["문서번호"]
    assert result["결과"] == "확인" and result["일자 기준"] == "문서번호 표기일"
