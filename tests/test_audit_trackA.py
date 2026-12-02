"""지시-2026-12-02-086. 개발 2024·2025 문항의 도구 호출을 축소한 오프라인 재현."""
import asyncio
import json
from urllib.parse import parse_qs

import pytest

from korean_tax_mcp import claims, law, net, ntis, server, tribunal

DAY = "20250426"


def test_2024_68_unrelated_antonym_is_not_contradiction():
    units = [("제18조", "", "", "해당 배당금은 익금에 산입한다.")]
    out = claims.compare("업무용 승용차 비용을 손금으로 처리한다.", units)
    assert out["겹침"] < 0.3
    assert out["판정"] == "판단 필요"
    assert out["사유"].startswith("겹침 낮음")
    assert out["다음 단계"]["도구"] == "find_article"


def test_2024_60_embedded_condition_and_unnumbered_paragraph(monkeypatch):
    clause = "식사 기타 음식물을 제공받지 아니하는 근로자가 받는 식사대"
    units = [("제12조", "", "3.", clause)]
    out = claims.compare("식사 기타 음식물을 제공받는 근로자가 받는 식사대", units)
    assert out["판정"] == "모순"
    assert any(d["종류"] == "조건부정" for d in out["대조"])

    body = "제12조(비과세소득)\n1. " + "본문" * 2050 + "\n5. 골동품의 양도로 발생하는 소득"
    monkeypatch.setattr(law, "article", lambda *args: {"본문": body, "조": "제12조"})
    result = law._article_body_with_scope("소득세법", "제12조", None, DAY, "5", "")
    assert result["반환 범위"] == "제5호"
    assert "골동품" in result["본문"]


def test_2025_79_labels_and_noun_phrase_polarity(monkeypatch):
    unit = "국외 과세당국에 신고한 중간모기업에 해당하는 자"
    monkeypatch.setattr(law, "_full_units", lambda *args: [("제22조", "②", "", unit)])
    result = server.judge_options(
        ["ㄱ. 국외 과세당국에 신고한 중간모기업에 해당하지 아니한다.",
         {"id": "custom", "text": "③ 국외 과세당국에 신고한 중간모기업에 해당한다."}],
        "국제조세조정에 관한 법률", ["제22조"], DAY,
    )
    assert [item["id"] for item in result["보기별"]] == ["ㄱ", "custom"]
    assert result["보기별"][0]["판정"] == "모순"
    assert all("ㄱ." not in diff["진술"] for diff in result["보기별"][0]["대조"])
    assert "error" in server.judge_options(["ㄷ"], "국제조세조정에 관한 법률", ["제22조"], DAY)


def test_2025_68_verify_passes_requested_paragraph(monkeypatch):
    text = "휴대용 전화기와 개인용 컴퓨터"
    monkeypatch.setattr(law, "_full_units", lambda *args: [
        ("제31조", "④", "1.", text), ("제31조", "⑥", "4.", text),
    ])
    result = server.verify_statement(text, "법인세법 시행령", "제31조⑥4호", DAY)
    assert result["근거"]["위치"] == "제31조 ⑥ 4호"


def test_2025_77_embedded_scope_and_table_padding(monkeypatch):
    body = "제28조(공급시기)\n① 첫 항\n│위탁" + " " * 4100 + "반출│\n⑥ 위탁판매수출\n1. 첫 호\n2. 둘째 호\n3. 셋째 호\n⑦ 다음 항"
    monkeypatch.setattr(law, "article", lambda *args: {"본문": body, "조": "제28조"})
    whole = law._article_body_with_scope("부가가치세법 시행령", "제28조", None, DAY, "", "")
    assert "⑥ 위탁판매수출" in whole["본문"]
    assert "│위탁 반출│" in whole["본문"]
    scope = law.article_scope("제28조 제6항 제1호~제2호")
    picked = law._article_body_with_scope("부가가치세법 시행령", "제28조", "제6항", DAY, scope, "")
    assert "첫 호" in picked["본문"] and "둘째 호" in picked["본문"]
    assert "셋째 호" not in picked["본문"] and "첫 항" not in picked["본문"]
    scope = law.article_scope("제28조 제6항부터 제7항까지")
    picked = law._article_body_with_scope("부가가치세법 시행령", "제28조", "제6항", DAY, scope, "")
    assert "⑥" in picked["본문"] and "⑦" in picked["본문"] and "①" not in picked["본문"]


@pytest.fixture
def search_corpus(monkeypatch):
    rows = {
        "국세징수법": [
            ("제1조", "목적", "이 법은 체납과 압류 절차에 관한 사항을 정한다."),
            ("제2조", "참가압류", "이미 압류한 재산에 참가압류를 할 수 있다."),
            ("제9조", "납부기한 전 징수", "납부기한 전 징수 사유에 강제집행이 있다."),
        ],
        "소득세법": [("제101조", "양도소득의 부당행위계산", "특수관계인과 거래한 경우")],
        "부가가치세법 시행규칙": [("제52조", "면세하는 용역", "도로 및 관련시설 운영용역")],
        "국제조세조정에 관한 법률 시행령": [("제18조", "국외 지배주주", "국외 지배주주 판단")],
        "지방세법": [("제7조", "취득세 납세의무자", "취득세를 납부하여야 한다")],
    }
    monkeypatch.setattr(law, "version", lambda name, day: ("1", "20250101") if name in rows else (None, None))
    monkeypatch.setattr(law, "_fetch_law_articles", lambda name, day: [
        {"조": jo, "제목": title, "본문": body, "적용 시행일": "20250101"}
        for jo, title, body in rows.get(name, [])
    ])
    monkeypatch.setattr(law, "_fetch_law_articles_with_addenda", lambda *args: ([], []))


def test_development_search_miss_rate_at_five(search_corpus):
    probes = [
        ("2024-48", "압류 참가압류", "국세징수법", ("국세징수법", "제2조")),
        ("2025-47", "세금을 미리 걷는 때", "국세징수법", ("국세징수법", "제9조")),
        ("2025-56", "소득세법 제101조", "소득세법", ("소득세법", "제101조")),
        ("2025-72", "도로 및 관련시설 운영용역", "부가가치세법", ("부가가치세법 시행규칙", "제52조")),
    ]
    misses = {}
    for hybrid in (False, True):
        misses[hybrid] = []
        for probe_id, query, name, expected in probes:
            result = law.find_article(query, name, DAY, 5, include_subordinate=True, hybrid=hybrid)
            hits = {(row["법령"], row["조"]) for row in result.get("결과", [])}
            if expected not in hits:
                misses[hybrid].append(probe_id)
            for row in result.get("결과", []):
                assert all(row[key] in row["검색 문맥"] for key in ("법령", "조", "제목", "적용 시행일"))
    assert misses == {False: ["2025-47"], True: []}
    print(f"조문 못 찾음@5: 단어 {len(misses[False])}/{len(probes)}, 결합 {len(misses[True])}/{len(probes)}")


def test_default_search_includes_relevant_additional_laws(search_corpus):
    for query, name in [("국외 지배주주", "국제조세조정에 관한 법률 시행령"), ("취득세 납세의무자", "지방세법")]:
        assert law.find_article(query, as_of=DAY)["결과"][0]["법령"] == name


def test_late_match_toc_and_addenda():
    assert "참가압류" in law._sentences_with_keywords("본문" * 200 + " 참가압류의 효력", ["참가압류"])[0]
    rows = [{"조문여부": "조문", "조문번호": str(n), "조문가지번호": str(b), "조문제목": "조문 제목"}
            for n, b in [(1, 0), (39, 0), (81, 10), (81, 2)]]
    assert "제39조" in law.toc_outline(rows, "제39조", max_chars=36)["전체"]
    full = law.toc_outline(rows, "제81조의2")["전체"]
    assert full.index("제81조의2") < full.index("제81조의10")
    assert law._article_mentioned("제2조(경과조치) 제15조부터 제20조까지는 종전의 규정에 따른다.", "제17조")
    assert law._article_mentioned("제26조의 개정규정", "제26조")
    assert law._article_mentioned("제26조의2의 개정규정", "제26조의2")
    assert not law._article_mentioned("부칙 제31조(경과조치)", "제31조")
    assert law._APPENDIX_RE.fullmatch("별표 제1호")[1] == "1"


def test_2024_62_and_63_guidance_accepts_decree_and_as_of(monkeypatch):
    rule = {"lawClCd": "5", "ntstTextNm": "67-106…14 대표자 변경", "ntstTextCntn": "재직기간에 따른 안분"}
    monkeypatch.setattr(ntis, "law_id", lambda name: {"법인세법": "1"}.get(name))
    monkeypatch.setattr(ntis, "_rules", lambda lid: (2024, [rule]))
    monkeypatch.setattr(ntis, "_act", lambda *args: {"exeBaseDVOList": [{"ntstNm": "법인세법", "ntstBscId": "1"}]})
    monkeypatch.setattr(ntis, "_standards", lambda lid: (2024, [rule]))
    for tool, field in ((server.basic_rules, "통칙"), (server.execution_standards, "항목")):
        result = tool("법인세법 시행령", "제106조", "대표자 변경", int(DAY))
        assert result["법령"] == "법인세법" and result[field]
        assert "기준일 안내" in result


def test_rulings_shorten_query_and_fall_back_to_drf(monkeypatch):
    query = "관할 세무서장이 체납자의 재산을 압류하는 경우 참가압류의 효력"
    assert "참가압류" in ntis._keywords(query, 4)
    attempted = []

    def fail(q, *args):
        attempted.append(q)
        raise net.Unreachable("ntis", "timeout", 1)

    monkeypatch.setattr(ntis, "_search", fail)

    def drf(path, params):
        target = parse_qs(params)["target"][0]
        if path == "lawService.do":
            return {"result": {"판례내용": "본문", "회답": "회답"}}
        if target == "prec":
            return {"PrecSearch": {"prec": {"판례일련번호": "1", "사건명": "참가압류"}}}
        return {"ExpcSearch": {"expc": {"법령해석례일련번호": "2", "안건명": "참가압류"}}}

    monkeypatch.setattr(law, "_get", drf)
    result = ntis.search(query, n=1)
    assert len(attempted) > 1
    assert {row["id"] for row in result} == {"prec:1", "expc:2"}
    assert ntis.document("prec:1")["본문"] == "본문"
    assert ntis.document("expc:2")["본문"] == "회답"


def test_tribunal_pages_and_exact_number(monkeypatch, tmp_path):
    monkeypatch.setattr(ntis, "CACHE", tmp_path)
    def search(query, n, sort, page=1):
        bill = "조심 2024서1234" if page == 1 else "조심 2024지1234"
        return {"Decc": {"totalCnt": 2, "decc": {
            "청구번호": bill, "특별행정심판재결례일련번호": str(page),
        }}}

    monkeypatch.setattr(tribunal, "_search_raw", search)
    result = tribunal.search("참가압류", n=1, local_only=True)
    assert result["결과"][0]["id"] == "tt:2"
    assert (result["원본전체건수"], result["필터후건수"]) == (2, 1)
    assert tribunal.search("조심 2024서1234호")["정확일치"] is True
    assert tribunal.search("조심 2024서9999")["검색 방식"] == "사건번호(유사 후보)"
    tribunal._BILL.clear()
    assert tribunal._number_for("2", "") == "조심 2024지1234"


def test_2025_41_integer_calendar_and_same_effective_date(monkeypatch):
    assert law.as_of_or_today(20250426) == DAY
    response = asyncio.run(server.mcp.call_tool("law_article", {
        "law_name": "국세기본법", "article": "제81조의13", "as_of": 20250230,
    }))
    assert "유효한 날짜" in json.loads(response.content[0].text)["error"]
    for invalid in (20250230, "2025-04", "202504", "날짜", "2025.04-26"):
        with pytest.raises(ValueError, match="유효한 날짜"):
            law.as_of_or_today(invalid)
    monkeypatch.setattr(law, "_versions", lambda name: [
        {"시행일자": "20250401", "공포일자": "20250302", "법령일련번호": "99"},
        {"시행일자": "20250401", "공포일자": "20250303", "법령일련번호": "9"},
        {"시행일자": "20250401", "공포일자": "20250303", "법령일련번호": "10"},
        {"시행일자": "20250501", "공포일자": "20250304", "법령일련번호": "11"},
    ])
    assert law.version("국세기본법", int(DAY)) == ("10", "20250401")
