"""판별 연혁과 고정 시계로 각 등록 도구를 호출한다.

동률 날짜에는 목록 순서를 보존한 모든 행을 둔다. 직전·직후 시행일에는
양쪽에 같은 한 판을 두어 인접 날짜의 동률이 비교 결과에 섞이지 않게 한다.
edition_ties.json의 '바뀐 칸'은 양 끝 날짜에서 2판과 3판 응답을 대조한 경로다.
"""
import asyncio
import json
from datetime import date, timedelta

import pytest

from drf_fake import FakeDrf, article_unit, fixture
from korean_tax_mcp import law, lawsource, server
from korean_tax_mcp.lawcore import edition

CASES = fixture("edition_ties.json")
DOCUMENTS = fixture("edition_ties_law_articles.json")


def archive_for(case, documents):
    source = FakeDrf()
    name, article = case["법령"], case["조"]
    jo = law.jo6(article)
    for day, rows in case["연혁"].items():
        for serial, (issued, number, change) in rows.items():
            doc = documents.get(serial, {})
            if doc.get("기본정보", {}).get("시행일자") != day:
                # 원문이 없는 판은 본문·제목·부칙에서 읽은 판을 알아볼 수 있게 표시한다.
                title = f"표본 {serial}"
                unit = article_unit(article, f"{article}({title}) {serial}의 본문이다.", title)
                supplement = {"부칙공포일자": issued, "부칙공포번호": number,
                              "부칙내용": [f"부칙 <제{number}호>", f"제2조(적용례) {article}는 시행일부터 적용한다."]}
                doc = {"조문": {"조문단위": [unit]}, "부칙": {"부칙단위": supplement}}
            meta = doc.get("기본정보", {})
            kind = meta.get("법종구분", {}).get("content") or (
                "대통령령" if name.endswith("시행령") else "부령" if name.endswith("시행규칙") else "법률")
            source.edition(name, serial, day, 공포일자=issued, 공포번호=number, 제개정구분명=change,
                           법령구분명=kind)
            # 한 MST가 여러 날 시행될 수 있어 전문과 조 단건 모두 시행일을 구분한다.
            query = f"target=eflaw&MST={serial}&efYd={day}"
            source.responses[source.key("lawService.do", query)] = {"법령": doc}
            units = [u for u in doc["조문"]["조문단위"] if u.get("조문여부") == "조문" and
                     f"{int(u['조문번호']):04d}{int(u.get('조문가지번호') or 0):02d}" == jo]
            source.responses[source.key("lawService.do", query + "&JO=" + jo)] = {
                "법령": {"기본정보": meta, "조문": {"조문단위": units}}}
    return source


def comparison_days(case):
    yield case["시행일"]
    if following := case["다음 시행일"]:
        day = date(int(following[:4]), int(following[4:6]), int(following[6:]))
        last = (day - timedelta(days=1)).strftime("%Y%m%d")
        if last != case["시행일"]:
            yield last


def responses(case, day):
    name, article = case["법령"], case["조"]
    args = {"law_name": name, "article": article}
    when = {"when": {"date": day}}
    calls = (
        ("law_article", "law_article", {"as_of": day}),
        ("law_article(when)", "law_article", when),
        ("article_history", "article_history", {}),
        ("article_addenda", "article_addenda", {}),
        ("article_addenda(event_date)", "article_addenda", {"event_date": day}),
        ("article_addenda(when)", "article_addenda", when),
    )

    async def call_tools():
        results = {}
        for label, tool, options in calls:
            result = await server.mcp.call_tool(tool, {**args, **options})
            assert not result.is_error, (name, day, label)
            results[label] = json.loads(result.content[0].text)
        return results

    results = asyncio.run(call_tools())
    # 세법 서버는 이 결과를 law_article의 '목차' 칸에 싣는다.
    results["law_toc"] = law.toc(name, article, day)
    return results


@pytest.mark.parametrize("case", CASES, ids=[c["법령"] + "-" + c["시행일"] for c in CASES])
def test_tools_read_same_effective_edition(case):
    source = archive_for(case, DOCUMENTS)
    name, selected = case["법령"], case["3판"]
    row = case["연혁"][case["시행일"]][selected]
    for day in comparison_days(case):
        with lawsource.use(source=source, clock=lawsource.FixedClock(day)):
            assert law.version(name, day) == (selected, case["시행일"])
            identified = law.version_row(name, day, by_identity=True)
            if row[2] == "폐지":
                assert identified is None
            else:
                assert identified["법령일련번호"] == selected
            result = responses(case, day)
            for tool, output in result.items():
                assert "error" not in output, (tool, output)
            ordinary, dated = result["law_article"], result["law_article(when)"]
            assert ordinary["본문"] == dated["본문"]
            assert ordinary["원문 위치"] == dated["원문 위치"]
            assert ordinary["원문 위치"].endswith("lsiSeq=" + selected)
            assert ordinary["목차"] == dated["목차"]
            assert result["article_addenda(when)"]["선택 판 부칙"]["공포번호"] == row[1]
            current, = [r for r in result["article_history"]["연혁"] if r["상태"] == "현행"]
            assert (current["시행일"], current["공포일"], current["제개정"]) == (case["시행일"], row[0], row[2])
            if selected not in DOCUMENTS:
                assert selected in ordinary["본문"]
                assert selected in json.dumps(result["law_toc"], ensure_ascii=False)
                assert result["article_addenda"]["부칙"][0]["부칙"] == f"부칙 <제{row[1]}호>"


def test_later_documents_include_the_earlier_amendments():
    pairs = [
        ("224001", "223717", "제65조", "「지능정보화 기본법」에 따른 초연결지능정보통신기반구축사업",
         "제63조", "「소프트웨어 진흥법」"),
        ("185857", "185929", "제50조", "「부동산 가격공시에 관한 법률」 제3조제7항",
         "제20조의3", "「감정평가 및 감정평가사에 관한 법률」 제2조제4호"),
        ("267943", "284987", "제13조", "좌당 또는 주당 배당소득금액",
         "제14조의3", "종합투자계좌로부터의 이익"),
    ]
    for first, later, article, inherited, changed_article, amendment in pairs:
        source = FakeDrf()
        for serial, phrase in ((later, amendment), (first, inherited)):
            document = DOCUMENTS[serial]
            meta = document["기본정보"]
            name, day = meta["법령명_한글"], meta["시행일자"]
            source.edition(name, serial, day, 공포일자=meta["공포일자"], 공포번호=meta["공포번호"])
            source.documents[serial] = document
            assert phrase in "\n".join(document["개정문 발췌"])
        with lawsource.use(source=source):
            earlier = next(r for r in edition.versions(name) if r["법령일련번호"] == first)
            assert inherited in law.article(name, article, day, edition=earlier)["본문"]
            assert law.version(name, day) == (later, day)
            assert inherited in law.article(name, article, day)["본문"]
            assert amendment in law.article(name, changed_article, day)["본문"]
