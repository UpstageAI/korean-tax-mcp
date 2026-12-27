"""불복서의 문서번호·접수처·조문을 저장한 원문 조각과 대조한다."""
import json
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from korean_tax_mcp import law, lawsource, net, ntis, server, tribunal, verified_window


def saved(name):
    return json.loads((Path(__file__).parent / "fixtures" / f"practice_1227_{name}.json").read_text(encoding="utf-8"))


def test_verify_five_rulings_uses_exact_search_and_detail(monkeypatch):
    rows = saved("citations")["질의회신"]
    by_number = {r["문서번호"]: r for r in rows}
    by_id = {r["id"]: r for r in rows}
    looked_up = []

    def detail(doc_id):
        looked_up.append(doc_id)
        return by_id[doc_id]

    monkeypatch.setattr(ntis, "citation_candidates", lambda q, *args: [by_number[q]])
    monkeypatch.setattr(ntis, "document", detail)
    numbers = ["법인세과-476", "법인46012-2035", "부동산거래관리과-0631", "재산세과-646", "서면인터넷방문상담2팀-2239"]
    result = server.verify_citations("근거 예규: " + ", ".join(numbers) + ".", "20241231")
    assert [(x["문서번호"], x["결과"]) for x in result["문서번호"]] == [(n, "확인") for n in numbers]
    assert sorted(looked_up) == sorted(by_id)
    assert "확인 안 된 것 0건" in result["요약"]


def test_verify_number_like_fragments_and_mismatched_detail(monkeypatch):
    numbers = ["서면-2024-법규소득-9999", "사전-2022-법규재산-1126", "기준-2023-법무-1"]
    monkeypatch.setattr(ntis, "citation_candidates", lambda q, *args: [{"문서번호": q, "id": "010000000000000001"}])
    monkeypatch.setattr(ntis, "document", lambda _: {"문서번호": "다른과-99"})
    result = server.verify_citations(", ".join([*numbers, "미분류-49-XX", "법인세과-12-XX"]))
    assert [d["인용"] for d in result["문서번호"]] == numbers
    assert all(d["결과"] == "국세청 DB 미확인" for d in result["문서번호"])
    assert [d["인용"] for d in result["형식 미인식"]] == ["법인세과-12-XX"]
    alone = server.verify_citations("서면-번호누락")
    assert "못 읽음" in alone["형식 미인식"][0]["이유"]
    assert "하나도 찾지 못함" not in alone["요약"]


def test_verify_hyphenated_prose_and_article_ranges(monkeypatch):
    monkeypatch.delenv("LAW_OC", raising=False)
    text = ("코로나(COVID-19)와 ICT-2, 제1기-2024년 자료. "
            "소득세법 제55조-제56조, 소득세법 제4조의2-3, 소득세법 제89조제1항제3호-2.")
    result = server.verify_citations(text, "20241231")
    assert result["문서번호"] == [] and "형식 미인식" not in result
    assert [r["인용"] for r in result["조문"]] == [
        "소득세법 제55조", "소득세법 제56조", "소득세법 제4조의2", "소득세법 제89조 제1항 제3호"]
    assert "확인 안 된 것 4건(미검증 4건" in result["요약"]
    broken = server.verify_citations("법인46012-번호누락")
    assert [r["인용"] for r in broken["형식 미인식"]] == ["법인46012-번호누락"]


def test_verify_department_fragments_need_a_number_or_mask():
    text = "성과-보상 체계와 결과-원인 분석, 기준-금액, 운영팀-업무, 법무담당관-의견"
    result = server.verify_citations(text)
    assert result["문서번호"] == [] and "형식 미인식" not in result
    fragments = ["재산세과-XX", "운영팀-XX", "법무담당관-XX", "기준-XX", "기준-23", "사전-번호누락"]
    result = server.verify_citations(", ".join(fragments))
    assert [r["인용"] for r in result["형식 미인식"]] == fragments


@pytest.mark.parametrize(("cited", "listed", "detail", "expected"), [
    ("법인세과-476", "법인세과-0476", "법인세과-476", "확인"),
    ("법인세과-0476", "법인세과-476", "법인세과-0476", "확인"),
    ("법인46012-2035", "법인46012-02035", "법인46012-02035", "확인"),
    ("법인46012-2035", "법인46012-2035", "법인460120-2035", "국세청 DB 미확인"),
    ("법인세과-476", "법인세과-0476", "법인세과-0477", "국세청 DB 미확인"),
])
def test_verify_department_serial_padding(monkeypatch, cited, listed, detail, expected):
    monkeypatch.setattr(ntis, "citation_candidates", lambda *args: [{"문서번호": listed, "id": "1"}])
    monkeypatch.setattr(ntis, "document", lambda _: {"문서번호": detail})
    row, = server.verify_citations(cited, "20241231")["문서번호"]
    assert row["결과"] == expected


@pytest.mark.parametrize(("title", "claim", "expected"), [
    ("양도소득세부과처분취소", "양도소득세 비과세 요건은", "확인"),
    ("인정이자", "이자를", "확인"),
    ("이자", "인정이자를", "확인"),
    ("거주기간", "거주 기간을", "확인"),
    ("원천징수", "원천 징수", "확인"),
    ("소득금액변동통지", "소득 금액 변동", "확인"),
    ("국외전출세", "국외 전출", "확인"),
    ("증여세", "증여 재산 평가", "확인"),
    ("법인세", "법인 소득", "확인"),
    ("상속세 및 증여세", "상속 재산 평가", "확인"),
    ("부동산임대업 소득", "임대소득 총수입", "확인"),
    ("법인세", "법인 설립", "주제 다름 의심 — 본문 대조 필요"),
    ("법인세", "법인 세무", "주제 다름 의심 — 본문 대조 필요"),
    ("원천징수", "원천 요건 징수", "주제 다름 의심 — 본문 대조 필요"),
    ("원천징수", "원천, 징수", "주제 다름 의심 — 본문 대조 필요"),
    ("소득금액변동통지", "소득 처분 계산", "주제 다름 의심 — 본문 대조 필요"),
    ("종합부동산세부과처분취소", "부동산 양도 계산", "주제 다름 의심 — 본문 대조 필요"),
    ("재산세", "재산 요건 판단", "주제 다름 의심 — 본문 대조 필요"),
    ("재산 요건", "재산 판단", "확인"),
    ("부동산", "부동산 양도 계산", "확인"),
    ("양도소득세부과처분취소", "가지급금 인정이자 부과처분 취소 청구를", "주제 다름 의심 — 본문 대조 필요"),
])
def test_verify_compound_case_title(monkeypatch, title, claim, expected):
    number = "대법원 2019두12345"
    monkeypatch.setattr(ntis, "citation_candidates", lambda *args: [{"문서번호": number, "제목": title}])
    row, = server.verify_citations(f"{claim} {number} 판결에서 다뤘다.", "20241231")["문서번호"]
    assert row["결과"] == expected


@pytest.mark.parametrize(("context", "expected"), [
    ("가지급금 인정이자 부과처분 취소 청구의 근거는 조심 2023서9999.", "주제 다름 의심 — 본문 대조 필요"),
    ("가지급금 인정이자 계산 근거는 조심 2023서9999.", "주제 다름 의심 — 본문 대조 필요"),
    ("제45조의50에 따른 주장(조심 2023서9999).", "주제 다름 의심 — 본문 대조 필요"),
    ("가지급금의 인정이자를 계산한다. 조심 2023서9999.", "주제 다름 의심 — 본문 대조 필요"),
    ("가지급금의 인정이자를 계산한다.\n조심 2023서9999.", "주제 다름 의심 — 본문 대조 필요"),
    ("조심 2023서9999. 주식보유비율을 다툰다.", "확인"),
    ("상증세법 제45조의5에 따른 주장(조심 2023서9999).", "확인"),
    ("예규와 판결 근거: 조심 2023서9999.", "확인"),
    ("조심 2023서9999. 가지급금을 상계한다. 주식보유비율을 다툰다.", "주제 다름 의심 — 본문 대조 필요"),
    ("주식보유비율(조심 2023서9999). 별도 안건. 가지급금 인정이자(조심 2023서9999).", "주제 다름 의심 — 본문 대조 필요"),
])
def test_verify_tribunal_topic_in_neighbouring_sentences(monkeypatch, context, expected):
    row = saved("citations")["심판례"]
    monkeypatch.delenv("LAW_OC", raising=False)
    monkeypatch.setattr(ntis, "citation_candidates", lambda *a: [row])
    result = server.verify_citations(context, "20241231")
    assert result["문서번호"][0]["결과"] == expected


def test_verify_topic_in_gist(monkeypatch):
    monkeypatch.setattr(ntis, "citation_candidates", lambda *args: [])
    monkeypatch.setattr(tribunal, "search", lambda *args, **kw: {"목록 완전": True, "결과": [
        {"문서번호": "조심 2000서0001", "제목": "경정고지", "id": "tt:123"}]})
    monkeypatch.setattr(tribunal, "detail", lambda doc_id: {"id": doc_id, "요지": "가지급금의 상계"})
    row, = server.verify_citations("가지급금을 다툰다(조심 2000서0001).")["문서번호"]
    assert row["결과"] == "확인"


@pytest.mark.parametrize("change", ["source", "clock"])
def test_tribunal_forgets_case_number_on_change(drf, tmp_path, monkeypatch, change):
    monkeypatch.setattr(ntis, "CACHE", tmp_path)
    seq = "123"
    bill = "조심 2023서1234"
    cached = tmp_path / "tribunal-bill" / seq
    cached.parent.mkdir()
    cached.write_text("조심 2020서5678", encoding="utf-8")
    detail = {"SpecialDeccService": {"특별행정심판재결례일련번호": seq}}
    drf.recorded_target("ttSpecialDecc", {"Decc": {"decc": {
        "특별행정심판재결례일련번호": seq, "청구번호": bill}}}, detail)
    row, = tribunal.search(bill)["결과"]
    assert tribunal.detail(row["id"])["문서번호"] == bill
    if change == "source":
        replacement = lawsource.RecordedSource({"lawService.do?ID=123&target=ttSpecialDecc": detail})
    else:
        replacement = lawsource.FixedClock("20241231")
    with lawsource.use(**{change: replacement}):
        assert tribunal.detail(row["id"])["문서번호"] == ""
    assert cached.read_text(encoding="utf-8") == "조심 2020서5678"


def test_tribunal_discards_number_if_source_changes_during_cache_check(tmp_path, monkeypatch):
    monkeypatch.setattr(ntis, "CACHE", tmp_path)
    seq = "234"
    bill = "조심 2023서1234"
    cache_path = tribunal._bill_cache_path
    with ExitStack() as source_scope:
        source_scope.enter_context(lawsource.use(source=lawsource.RecordedSource()))

        def restore_default_then_check(seq):
            source_scope.close()
            return cache_path(seq)

        monkeypatch.setattr(tribunal, "_bill_cache_path", restore_default_then_check)
        tribunal._remember_bill(seq, bill)
    assert seq not in tribunal._BILL
    assert not (tmp_path / "tribunal-bill" / seq).exists()


@pytest.mark.parametrize(("text", "as_of", "article"), [
    ("조세심판원장에게 제기한다(국세기본법 제68조제1항). 같은 처분에 심사청구와 함께 낼 수 없다.", "20241231", "국세기본법 제68조 제1항"),
    ("조세심판원장에게 심판청구할 수도 있다(지방세기본법 제91조제3항).", "20241115", "지방세기본법 제91조 제3항"),
])
def test_verify_filing_authority_is_not_a_case(monkeypatch, text, as_of, article):
    monkeypatch.delenv("LAW_OC", raising=False)
    result = server.verify_citations(text, as_of)
    assert result["조문"][0]["인용"] == article
    assert result["문서번호"] == [] and "형식 미인식" not in result


@pytest.mark.parametrize("found", [True, False])
def test_tribunal_retries_filtered_empty_search_once(monkeypatch, found):
    query = "대도시 법인 설립 5년 이내 부동산 취득 중과 제외 업종 직접 사용"
    hits = saved("citations")["지방세 재검색 예시"]
    calls = []

    def search(q, n, sort, local_only):
        calls.append((q, n, sort, local_only))
        if found and q == "대도시 중과 제외 업종":
            return {k: v for k, v in hits.items() if k not in ("출처", "주의")}
        return {"결과": [], "전체건수": 2, "원본전체건수": 2, "필터후건수": 0, "검색 방식": "키워드"}

    monkeypatch.setattr(tribunal, "search", search)
    result = server.search_tribunal_decisions(query, 8, local_only=True, sort="최신")
    assert calls == [(query, 8, "최신", True), ("대도시 중과 제외 업종", 8, "최신", True)]
    assert bool(result["결과"]) == found
    assert "다시 찾음: '대도시 중과 제외 업종'" in result["주의"]
    if found:
        assert result["결과"] == hits["결과"]
        assert result["필터후건수"] == hits["필터후건수"]
    else:
        assert "핵심어로 줄여 다시 찾기: '대도시 중과'" in result["주의"]


@pytest.fixture
def appeal_history(monkeypatch):
    record = saved("appeal")
    monkeypatch.setattr(verified_window, "recheck", lambda laws, *a: record["연혁 재확인"][laws[0]])
    return record["국세기본법"]


@pytest.mark.parametrize(("received", "last"), [("2026-11-20", "2027-02-18"), ("2026-12-01", "2027-03-02")])
def test_national_appeal_quotes_and_conditional_objection(appeal_history, received, last):
    args = dict(as_of="2026-12-27", received_on=received, extra_holidays=[])
    result = server.tax_appeal_path("고지", **args)
    routes = {r["경로"]: r for r in result["경로"]}
    for name, no in [("심사청구", "62"), ("심판청구", "69"), ("이의신청", "66")]:
        route = routes[name]
        quote, = [x["원문 발췌"] for x in route["근거"] if x["조문"] == f"국세기본법 제{no}조①"]
        assert quote in appeal_history[no]
        assert (route["상태"], route["마지막 날"]) == ("기한 내", last)
    assert "국세청장이 조사" in str(routes["이의신청"]["필요 사실"])
    exception, = [x for x in routes["이의신청"]["근거"] if x["조문"] == "국세기본법 제55조③ 제외"]
    assert exception["원문 발췌"] in appeal_history["55"]
    assert "세무서장을 거쳐 국세청장" in result["접수처 안내"]["심사청구·심판청구"]
    assert "세무서장 또는 조세심판원장" in result["접수처 안내"]["심사청구·심판청구"]
    assert "소득금액변동통지" in result["받은 날 안내"] and "2002두1878" in result["받은 날 안내"]
    excluded = server.tax_appeal_path("고지", **args, nts_commissioner_case=True)
    assert excluded["경로"][0]["상태"] == "적용 제외"


def test_local_appeal_separates_decision_period(appeal_history):
    result = server.tax_appeal_path("고지", "2026-12-27", received_on="2026-10-15", extra_holidays=[],
                                    tax_system="지방세", local_jurisdiction="서울특별시", local_tax_item="취득세")
    assert (result["접수처"], result["마지막 날"]) == ("서울특별시장", "2027-01-13")
    assert "제96조제1항·제4항" in result["다른 경로"][1]["근거"]


@pytest.fixture
def recorded_law(monkeypatch):
    record = saved("articles")
    rows = record["연혁"].copy()
    full = {"281905": {"조문": {"조문단위": {"조문번호": "136", "조문내용": record["제136조"]}},
                       "부칙": record["부칙"]}}
    for name, image in record["그림 조문"].items():
        serial = parse_qs(urlsplit(image["원문 위치"]).query)["lsiSeq"][0]
        rows.append({"법령명한글": name, "법령일련번호": serial, "시행일자": image["적용 시행일"]})
        url = image["그림"].split(" ", 2)[-1]
        tag = f'<img src="{url}" alt="img123">'
        line = image["그림 줄"].replace("[그림 1]", tag)
        full[serial] = {"기본정보": {"시행일자": image["적용 시행일"]},
                        "조문": {"조문단위": {"조문번호": image["조"][1:-1],
                                           "조문내용": image["제목"], "항": {"항내용": line}}}}

    def request(req, **kwargs):
        params = parse_qs(urlsplit(req.full_url).query)
        if params["target"] != ["eflaw"]:
            payload = {}
        elif "query" in params:
            matches = [r for r in rows if r["법령명한글"] == params["query"][0]]
            payload = {"LawSearch": {"law": matches, "totalCnt": len(matches)}}
        else:
            payload = {"법령": full.get(params["MST"][0], {})}
        return json.dumps(payload, ensure_ascii=False).encode()

    monkeypatch.setenv("LAW_OC", "offline")
    monkeypatch.setattr(net, "request", request)
    law.clear_caches()
    yield full
    law.clear_caches()


def test_article_selects_its_own_amendment(recorded_law):
    out = server.law_article("조세특례제한법", "제136조", "20260331", with_addenda=True)
    revision = out["부칙 적용례"]
    assert revision["개정 식별 정보"] == {"공포일": "20251223", "공포번호": "21223"}
    assert revision["조문별 적용례"][0].startswith("제31조(")
    assert "석탄산업" not in revision["전문"]
    assert revision["시행일"] == out["적용 시행일"] == "20260331"


def test_article_limits_foreign_amendment_to_named_law(recorded_law):
    source = recorded_law["281905"]
    source["조문"]["조문단위"] = {"조문번호": "121", "조문가지번호": "17", "조문내용": "제121조의17(세액감면) 감면한다."}
    result = server.law_article("조세특례제한법", "제121조의17", "20260331", with_addenda=True)["부칙 적용례"]
    assert result["개정 식별 정보"]["공포번호"] == "21254"
    assert "④ 조세특례제한법 일부" in result["전문"] and "제121조의17제1항" in result["전문"]
    assert "제1조(시행일)" not in result["전문"] and "⑤부터" not in result["전문"]


def test_article_does_not_take_an_older_unrelated_revision(recorded_law):
    unit = recorded_law["281905"]["조문"]["조문단위"]
    unit["조문내용"] = ["제136조(특례)", "⑥ 이 법의 적용례를 따른다. <개정 2025.12.24>"]
    result = server.law_article("조세특례제한법", "제136조", "20260331", with_addenda=True)["부칙 적용례"]
    assert result["확인 상태"] == "원문 확인 필요"
    assert "제31조(" not in result.get("전문", "") and result["조문별 적용례"] == []


@pytest.mark.parametrize(("number", "branch", "boundary"), [
    ("136", "2", "③부터 ⑤까지 생략"),
    ("137", "", "「소득세법」 일부를 다음과 같이 개정한다."),
    ("137", "", "③ 이전 규정에 따른다."),
    ("137", "2", "제3조(다른 법률의 개정)"),
])
def test_foreign_amendment_includes_each_amended_article(recorded_law, number, branch, boundary):
    source = recorded_law["281905"]
    norm = f"제{number}조" + (f"의{branch}" if branch else "")
    source["조문"]["조문단위"] = {"조문번호": number, "조문가지번호": branch, "조문내용": f"{norm}(특례) 본문"}
    unit = source["부칙"]["부칙단위"][0]
    lines = unit["부칙내용"][0]
    amendment = [
        "② 조세특례제한법 일부를 다음과 같이 개정한다.",
        "제136조의2를 다음과 같이 신설한다.",
        "제136조의2(특례) ① 특례를 적용한다.",
        "② 적용 기간은 다음과 같다.",
        "제137조(기타) 중 “소득”을 “수입”으로 한다.",
    ]
    lines[1:] = ["제2조(다른 법률의 개정) ① 생략", *amendment, boundary, "제137조의2를 삭제한다."]
    revision = server.law_article("조세특례제한법", norm, "20260331", with_addenda=True)["부칙 적용례"]
    assert revision["전문"].splitlines() == amendment
    assert revision["개정 식별 정보"]["공포번호"] == unit["부칙공포번호"]
    assert ("별도로 확인" in revision["안내"]) == (norm == "제137조의2")


@pytest.mark.parametrize(("following", "included"), [
    ("제3조(법인세법 등의 개정) 제3조 중 “소득”을 “수입”으로 한다.", False),
    ("제3조(조세특례제한법 등의 개정) 제3조 중 “소득”을 “수입”으로 한다.", True),
    ("제3조(대통령령 등의 개정) 제3조 중 “소득”을 “수입”으로 한다.", False),
    ("③ 「법인세법」 제3조 중 “소득”을 “수입”으로 한다.", False),
    ("③ 「법인세법」 일부를 다음과 같이 개정한다.", False),
    ("③ 「법인세법」 제3조의2제1항을 다음과 같이 한다.", False),
    ("③ 「법인세법」 제3조제1항 중 “소득”을 삭제한다.", False),
    ("③ 「법인세법」 제3조에 제2항을 다음과 같이 신설한다.", False),
    ("③ 「조세특례제한법」에 따른다.", True),
    ("③ 이전 규정에 따른다.", True),
])
def test_foreign_amendment_after_inserted_article(recorded_law, following, included):
    source = recorded_law["281905"]
    amendment = [
        "② 조세특례제한법 일부를 다음과 같이 개정한다.",
        "제136조를 다음과 같이 신설한다.",
        "제136조(특례) ① 특례를 적용한다.",
        "② 적용 기간은 다음과 같다.",
    ]
    lines = source["부칙"]["부칙단위"][0]["부칙내용"][0]
    lines[1:] = ["제2조(다른 법률의 개정) ① 생략", *amendment, following]
    result = server.law_article("조세특례제한법", "제136조", "20260331", with_addenda=True)
    expected = [*amendment, following] if included else amendment
    assert result["부칙 적용례"]["전문"].splitlines() == expected


@pytest.mark.parametrize("boundary", [
    "③ 「법인세법」 제3조 및 제5조 중 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조제1항·제2항 중 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조제1항 및 제2항 중 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조부터 제5조까지 중 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조의 제목 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조의 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조에서 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조의2에서 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조를 제4조로 한다.",
    "③ 「법인세법」 제3조제2항 및 제3항을 각각 제3항 및 제4항으로 하고",
    "③ 「법인세법」 제3조(제목)제1항 중 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조제1항 각 호 외의 부분 및 같은 항 제1호 중 “가”를 “나”로 한다.",
    "「법인세법」 제3조에서 “가”를 “나”로 한다.",
    "③ 「법인세법」 제3조의 제목",
    "③ 「법인세법」 제3조 및 제5조 중 “가”를 각각 “나”로 한다.",
    "③ 「법인세법」 제3조제1항제2호를 삭제한다.",
    "③ 「법인세법」 제3조의2를 다음과 같이 신설한다.",
    "③ 「법인세법」 제3조 중 “대상”을 각각 “계산 대상”으로",
    '③ 「법인세법」 제3조 중 "가"를 "나"로',
    "③ 「법인세법」 제3조의2를 제4조의2로",
    "③ 「법인세법」 제3조의 제목 “과세 대상”",
    "③ 「법인세법」 제3조 및 제5조를 다음과 같이 한다.",
    "③ 「법인세법」 제3조의 제목을 “특별 규정”으로 한다.",
    "③ 「법인세법」 제3조 중 “가”를 “나”로 한다",
    "③ 「법인세법」 제3조에서 “가”를 각각 “나”로 하고",
    "③ 「법인세법」 제3조에서 “제5조에 따른 자”를 “거주자”로 하며,",
    "③ 「법인세법」 제3조제1항 중 “가”를 “나”로 하되, 제2항은 그러하지 아니하다.",
    "③ 「법인세법」 제3조제1항 중 가를 나로 하되, 제2항은 그러하지 아니하다.",
    "③ 「법인세법」 제3조를 제4조로 하되, 제2항은 그대로 둔다.",
])
def test_inserted_article_stops_before_other_law(recorded_law, boundary):
    amendment = [
        "② 조세특례제한법 일부를 다음과 같이 개정한다.",
        "제136조를 다음과 같이 신설한다.",
        "제136조(특례) ① 특례를 적용한다.",
        "② 적용 기간은 다음과 같다.",
    ]
    resumed = "⑤ 「조세특례제한법」 제9조 및 제10조 중 “소득”을 “수입”으로 한다."
    lines = recorded_law["281905"]["부칙"]["부칙단위"][0]["부칙내용"][0]
    lines[1:] = ["제2조(다른 법률의 개정) ① 생략", *amendment, boundary,
                 "④ 제6조를 삭제한다.", resumed]
    result = server.law_article("조세특례제한법", "제136조", "20260331", with_addenda=True)
    assert result["부칙 적용례"]["전문"].splitlines() == [*amendment, resumed]


@pytest.mark.parametrize("reference", [
    "② 「소득세법」에 따른 소득은 제외한다.",
    "② 「법인세법」 제3조에 따라 계산한다.",
    "② 「법인세법」 제3조에 따른 금액을 다음과 같이 한다.",
    "② 「조세특례제한법」에 따른 소득은 제외한다.",
    "② 「소득세법」에 따른다.",
    "② 「소득세법」 제3조의2 제1항 제2호에 따른 소득은 제외한다.",
    "② 「법인세법」 제3조를 준용한다.",
    "② 「법인세법」 제3조제1항을 적용한다.",
    "② 「법인세법」 제3조제1항을 적용하지 아니한다.",
    "② 「법인세법」 제3조에 규정된 금액을 공제한다.",
    "② 「법인세법」 제3조에서 정하는 금액을 공제한다.",
    "② 「법인세법」 제3조에 해당하는 경우는 제외한다.",
    "② 「소득세법」 제3조 중 소득은 제외한다.",
    "② 「소득세법」 제3조 및 제5조에 따른 소득은 제외한다.",
    "② 「소득세법」 제3조 또는 제5조에 따른 소득은 제외한다.",
    "② 「소득세법」 제3조·제5조에 따른 소득은 제외한다.",
    "② 「소득세법」 제3조 단서에 따라 계산한다.",
    "② 「소득세법」 제3조에서 규정한 바에 따른다.",
    "② 「소득세법」 제3조를 적용받는 자는 제외한다.",
    "② 「소득세법」 제3조에도 불구하고 특례를 적용한다.",
    "② 「소득세법」 제3조 및 제5조를 준용한다.",
    "② 「소득세법」 제3조 또는 제5조를 적용하지 아니한다.",
    "② 「소득세법」 제3조제1항 중 “가”는 제외한다.",
    "② 「소득세법」 제3조의 제목에 쓰인 용어를 사용한다.",
    "② 「소득세법」 제3조 단서에 따른 금액을 기준으로 한다.",
    "② 「소득세법」 제3조를 적용받는 자는 거주자로 한다.",
    "③ 「법인세법」 제3조에 따라 “가”를 “나”로 보아 제3조를 적용한다.",
    "③ 「법인세법」 제3조제1항에 따른 “가”를 “나”로 본다.",
    "③ 「소득세법」 제3조에 따른 “거주자”를 “납세의무자”로 보아 적용한다.",
    "③ 「법인세법」 제3조제1항에 따라 “가”를 삭제한다.",
    "③ 「법인세법」 제3조제1항 중 “가”를 “나”로 하는 경우에는 제5조를 적용한다.",
    "③ 「법인세법」 제3조제1항 중 “가”를 “나”로 한다는 취지의 조문은 제외한다.",
    "② 「법인세법」 제3조 및 제5조에 따라 “가”를 각각 “나”로 한다.",
    "② 「법인세법」 제3조제1항 및 같은 조 제2항에 따라 “가”를 삭제한다.",
    "② 「법인세법」에 따라 “가”를 삭제한다.",
    "② 「법인세법」 제3조 중 “가”를 “나”로 보아 과세 대상으로 한다.",
    "② 「법인세법」 제3조의 제목 “가”를 “나”로 한다는 취지를 따른다.",
    '② 「소득세법」 제3조에 의하여 "가"를 "나"로 한다.',
    "② 「소득세법」 제3조에 의한 “가”를 “나”로 한다.",
    "② 「소득세법」 제3조에 근거하여 “가”를 “나”로 한다.",
    "② 「소득세법」 제3조를 적용할 때 “가”를 “나”로 한다.",
    "② 「소득세법」 제3조제1항을 적용할 때 “가”를 “나”로 한다.",
    "② 「소득세법」 제3조에 적용할 때 “가”를 “나”로 한다.",
    "② 「소득세법」 제3조의 규정에 따른 “가”를 “나”로 한다.",
    "② 「소득세법」에 의하여 “가”를 “나”로 한다.",
    "② 「소득세법」 제3조를 제4조로 본다.",
])
def test_inserted_article_keeps_reference_and_next_paragraph(recorded_law, reference):
    amendment = [
        "② 조세특례제한법 일부를 다음과 같이 개정한다.",
        "제136조를 다음과 같이 신설한다.",
        "제136조(특례) ① 특례를 적용한다.",
        reference,
        "③ 적용 기간은 다음과 같다.",
    ]
    lines = recorded_law["281905"]["부칙"]["부칙단위"][0]["부칙내용"][0]
    lines[1:] = ["제2조(다른 법률의 개정) ① 생략", *amendment,
                 "④ 「법인세법」 제3조 중 “소득”을 “수입”으로 한다."]
    result = server.law_article("조세특례제한법", "제136조", "20260331", with_addenda=True)
    assert result["부칙 적용례"]["전문"].splitlines() == amendment


@pytest.mark.parametrize("reference", [
    "「소득세법」 제3조에 따른 소득은 제외한다.",
    "「소득세법」 제3조 및 제5조에 따른 소득은 제외한다.",
])
def test_inserted_article_keeps_heading_with_first_reference(recorded_law, reference):
    amendment = [
        "② 조세특례제한법 일부를 다음과 같이 개정한다.",
        "제136조를 다음과 같이 신설한다.",
        f"제136조(특례) ① {reference}",
        "② 적용 기간은 다음과 같다.",
    ]
    lines = recorded_law["281905"]["부칙"]["부칙단위"][0]["부칙내용"][0]
    lines[1:] = [*amendment, "③ 「법인세법」 제5조를 삭제한다."]
    result = server.law_article("조세특례제한법", "제136조", "20260331", with_addenda=True)
    assert result["부칙 적용례"]["전문"].splitlines() == amendment


@pytest.mark.parametrize(("continuation", "keep"), [
    ("“가”를 “나”로 한다.", False),
    ("“가”를 “나”로 본다.", True),
    ("② “가”를 “나”로 한다.", True),
])
def test_inserted_article_with_wrapped_replacement(recorded_law, continuation, keep):
    article = ["② 조세특례제한법 일부를 다음과 같이 개정한다.", "제136조(특례) ① 특례를 적용한다."]
    following = ["③ 「법인세법」 제3조 중", continuation, "④ 적용 기간은 다음과 같다."]
    lines = recorded_law["281905"]["부칙"]["부칙단위"][0]["부칙내용"][0]
    lines[1:] = [*article, *following]
    result = server.law_article("조세특례제한법", "제136조", "20260331", with_addenda=True)
    assert result["부칙 적용례"]["전문"].splitlines() == (article + following if keep else article)


@pytest.mark.parametrize("continuation,keep", [
    (["다음 각 호 외의 부분을 다음과 같이 한다."], False),
    (["", "  ", "다음 각 호 외의 부분을 다음과 같이 한다."], False),
    (["", "“가”를 “나”로 하되, 제2항은 그러하지 아니하다."], False),
    (["", "“가”를 “나”로 본다."], True),
    (["", "④ 다음 각 호 외의 부분을 다음과 같이 한다."], True),
    (["다음 각 호 외의 부분을 다음과 같이 한다는 뜻이다."], True),
])
def test_wrapped_change_reads_only_the_next_nonempty_line(recorded_law, continuation, keep):
    article = ["② 조세특례제한법 일부를 다음과 같이 개정한다.", "제136조(특례) ① 특례를 적용한다."]
    following = ["③ 「법인세법」 제3조제1항 중", *continuation, "⑤ 적용 기간은 다음과 같다."]
    lines = recorded_law["281905"]["부칙"]["부칙단위"][0]["부칙내용"][0]
    lines[1:] = [*article, *following]
    result = server.law_article("조세특례제한법", "제136조", "20260331", with_addenda=True)
    assert result["부칙 적용례"]["전문"].splitlines() == (article + following if keep else article)


@pytest.mark.parametrize(("name", "number", "paragraph", "jo"), [
    ("법인세법 시행령", "제53조", "2", "0053"), ("법인세법 시행규칙", "제44조", "1호", "0044"),
])
def test_formula_links_to_selected_article_or_reads_alt(recorded_law, name, number, paragraph, jo):
    args = (name, number, "20241231")
    result = server.law_article(*args, paragraph=paragraph)
    source = result["본문"].split("[그림 산식 — 원문 확인: ")[1].split("]")[0]
    params = parse_qs(urlsplit(source).query)
    serial = parse_qs(urlsplit(result["원문 위치"]).query)["lsiSeq"][0]
    assert params["lsiSeq"] == [serial] and params["joNo"] == [jo]
    assert params["efYd"] == [result["적용 시행일"]]
    assert result["그림"] and "img123" not in result["본문"]
    unit = recorded_law[serial]["조문"]["조문단위"]["항"]
    unit["항내용"] = unit["항내용"].replace("img123", "금액 = 지급이자 × 비율")
    law.clear_caches()
    alt = server.law_article(*args, paragraph=paragraph)
    assert "금액 = 지급이자 × 비율" in alt["본문"] and "원문 확인:" not in alt["본문"]
    assert "금액 = 지급이자 × 비율" not in law.article(*args)["본문"]
