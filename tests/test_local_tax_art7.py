import json
from pathlib import Path
from urllib.parse import parse_qs

import pytest

from korean_tax_mcp import law, server


@pytest.fixture
def drf_articles(drf):
    source = Path(__file__).parent / "fixtures" / "local_tax_art7_law_articles.json"
    local = json.loads(source.read_text(encoding="utf-8"))
    national = "① 사업자에 대한 부가가치세의 과세기간은 다음 각 호와 같다."
    old = {"법령일련번호": "1", "시행일자": "20251001", "법령명한글": "지방세법"}
    new = {"법령일련번호": "2", "시행일자": "20260101", "법령명한글": "지방세법"}
    vat = {"법령일련번호": "3", "시행일자": "20260101", "법령명한글": "부가가치세법"}
    drf.history(lambda name: [old, new] if name == "지방세법" else [vat])

    def fetch_article(mst, ef, jo):
        if (mst, ef, jo) == ("3", "20260101", "000500"):
            title = "제5조(과세기간)"
            paragraphs = [{"항번호": "①", "항내용": national}]
        else:
            assert (mst, ef, jo) in {("1", "20251001", "000700"), ("2", "20260101", "000700")}
            title = "제7조(납세의무자 등)"
            # Keep the response just over the default limit using synthetic
            # filler in the paragraphs whose text is outside this regression.
            filler = "시험용 문장 " * 28
            paragraphs = []
            for i in range(1, 17):
                marker = chr(0x245F + i)
                selected = "11_before" if i == 11 and mst == "1" else str(i)
                paragraphs.append(local.get(selected, {
                    "항번호": marker,
                    "항내용": f"{marker} {filler.strip()} <개정 2023.3.14, 2025.12.31>",
                }))
        return {"법령": {"조문": {"조문단위": {"항": paragraphs, "조문내용": title}}}}

    drf.article_response = fetch_article
    return local, national


def test_local_tax_art7_whole_and_scoped_paragraphs(drf_articles):
    local, _ = drf_articles
    day = "20261203"
    whole = server.law_article("지방세법", "제7조", day)
    assert whole["반환 범위"] == "전체"
    assert len(whole["본문"]) > 4000
    assert [label for label, _ in law._split_paragraphs(whole["본문"])[1]] == [
        f"제{i}항" for i in range(1, 17)
    ]
    for i in (8, 15, 16):
        expected = local[str(i)]["항내용"]
        if i == 16:
            expected = "⑯" + expected.removeprefix("<16>")
        assert expected in whole["본문"].splitlines()
        scoped = server.law_article("지방세법", "제7조", day, paragraph=f"제{i}항")
        assert scoped["본문"] == expected
        assert scoped["반환 범위"] == f"제{i}항"


def test_local_tax_art7_related_party_transfer_before_and_after(drf_articles):
    local, _ = drf_articles
    for day, effective, key in (
        ("20251231", "20251001", "11_before"),
        ("20260101", "20260101", "11"),
    ):
        actual = server.law_article("지방세법", "제7조", day, paragraph="제11항 제4호")
        paragraph = local[key]
        head = paragraph["항내용"].split(" <신설")[0]
        item = paragraph["호"][0]
        expected = "\n".join([head, item["호내용"], *(m["목내용"] for m in item["목"])])
        assert actual["적용 시행일"] == effective
        assert actual["본문"] == expected
        assert actual["반환 범위"] == "제11항 제4호"


def test_vat_art5_paragraph_text_unchanged(drf_articles):
    _, national = drf_articles
    whole = server.law_article("부가가치세법", "제5조", "20261203")
    scoped = server.law_article("부가가치세법", "제5조", "20261203", paragraph="제1항")
    assert whole["본문"] == "제5조(과세기간)\n" + national
    assert scoped["본문"] == national


@pytest.fixture
def drf_addenda(drf, drf_articles):
    fixtures = Path(__file__).parent / "fixtures"
    editions = {}
    for date in ("20240101", "20251231", "20260101"):
        saved = json.loads((fixtures / f"local_tax_art7_{date}_law_articles.json").read_text(encoding="utf-8"))
        row = {**saved["연혁"], "법령명한글": "지방세법"}
        editions[row["법령일련번호"]] = row, saved["부칙"]

    fetch_article = drf.article_response
    drf.history(lambda _: [row for row, _ in editions.values()])
    drf.article_response = lambda mst, ef, jo: fetch_article(
        "2" if ef == "20260101" else "1", "20260101" if ef == "20260101" else "20251001", jo
    )
    calls = []

    def fetch(path, query):
        assert path == "lawService.do"
        params = parse_qs(query)
        mst, = params["MST"]
        row, addenda = editions[mst]
        assert params == {"target": ["eflaw"], "MST": [mst], "efYd": [row["시행일자"]]}
        calls.append(mst)
        return {"법령": {"부칙": addenda}}

    law._eflaw.clear()
    drf.fallback = fetch
    yield editions, calls
    law._eflaw.clear()


def test_local_article_returns_general_addenda_without_article_mention(drf_addenda):
    editions, calls = drf_addenda
    row, raw = editions["257489"]
    lines = raw["부칙단위"][0]["부칙내용"][0]
    result = server.law_article("지방세법", "제7조", "20240101", with_addenda=True)
    addenda = result["부칙 적용례"]
    general = next(line for line in lines if "(일반적 적용례)" in line)
    assert "제7조" not in general
    assert addenda["일반 적용례"] == [general]
    assert addenda["조문별 적용례"] == []
    assert addenda["전문"] == "\n".join(lines)
    assert addenda["개정 식별 정보"] == {"공포일": row["공포일자"], "공포번호": row["공포번호"]}
    assert addenda["원문 위치"].endswith(row["법령일련번호"])
    assert addenda["확인 상태"] == "원문 확인"
    assert calls == [row["법령일련번호"]]


def test_local_article_preserves_body_when_addenda_unavailable(drf, drf_addenda):
    from urllib.error import URLError

    def unavailable(*args):
        raise URLError("offline")

    drf.fallback = unavailable
    args = ("지방세법", "제7조", "20260101")
    baseline = server.law_article(*args)
    result = server.law_article(*args, with_addenda=True)
    addenda = result.pop("부칙 적용례")
    assert result == baseline
    assert addenda["확인 상태"] == "원문 확인 필요"
    assert "전문" not in addenda


def test_local_article_addenda_matches_indented_heading_reference(drf_addenda):
    editions, _ = drf_addenda
    _, raw = editions["282559"]
    matching = "  제2조(제7조의 개정규정에 관한 적용례) 이 법 시행 이후 취득하는 분부터 적용한다."
    unrelated = "  제7조(기타 적용례) 이 법 시행 이후 신고하는 분부터 적용한다."
    lines = [matching, unrelated]
    raw["부칙단위"][0]["부칙내용"] = [lines]
    result = server.law_article("지방세법", "제7조", "20260101", with_addenda=True)
    addenda = result["부칙 적용례"]
    assert addenda["전문"] == "\n".join(lines)
    assert addenda["조문별 적용례"] == [matching]


def test_local_article_default_response_bytes_unchanged(drf, drf_articles):
    from hashlib import sha256

    # 목차와 부칙은 같은 전문을 사용한다. 기본 호출이 전문을 다시 받는지도 확인한다.
    drf.document("2")
    args = ("지방세법", "제7조", "20260101")
    default = server.law_article(*args, paragraph="제11항 제4호")
    assert _full_law_requests(drf) == [("2", "20260101")]
    disabled = server.law_article(*args, paragraph="제11항 제4호", with_addenda=False, event_date="20251231")
    encode = lambda result: json.dumps(result, ensure_ascii=False).encode("utf-8")
    assert _full_law_requests(drf) == [("2", "20260101")]
    assert encode(disabled) == encode(default)
    assert sha256(encode(default)).hexdigest() == "d3f82ca0cb3408f27462f65a49dbf606997649318c8473ea5636fdcb217ce7c4"


def test_local_article_addenda_event_date_boundary(drf_addenda):
    editions, calls = drf_addenda
    old, new = "276349", "282559"
    # A different promulgation from the same date must never be selected.
    raw = editions[new][1]["부칙단위"]
    unrelated = {**editions[old][1]["부칙단위"][0], "부칙공포일자": editions[new][0]["공포일자"]}
    raw.insert(0, unrelated)
    args = ("지방세법", "제7조")
    before = server.law_article(*args, with_addenda=True, event_date="2025-12-31")
    on = server.law_article(*args, with_addenda=True, event_date=20260101)
    fixed = server.law_article(*args, "20260101", with_addenda=True, event_date="20251231")
    before_addenda = before["부칙 적용례"]
    on_addenda = on["부칙 적용례"]
    for result, mst in ((before, old), (on, new)):
        row, _ = editions[mst]
        assert result["적용 시행일"] == result["부칙 적용례"]["시행일"] == row["시행일자"]
        assert result["부칙 적용례"]["개정 식별 정보"]["공포번호"] == row["공포번호"]
    assert before_addenda["확인 상태"] == "원문 확인 필요"  # 공식 응답에 생략 표시가 있음
    assert before_addenda["전문"]
    assert on_addenda["시행일과 비교"] == "시행일 당일"
    lines = raw[1]["부칙내용"][0]
    assert on_addenda["전문"] == "\n".join(lines)
    assert on_addenda["조문별 적용례"] == [next(line for line in lines if "제7조제11항" in line)]
    assert fixed["본문"] == on["본문"]
    assert fixed["부칙 적용례"]["시행일과 비교"] == "시행일 전"
    assert calls == [old, new]


@pytest.fixture
def isolated_addenda_cache():
    law._fetch_law_articles_with_addenda.clear()
    yield
    law._fetch_law_articles_with_addenda.clear()


@pytest.fixture
def vat_revision(drf, law_today, drf_articles, isolated_addenda_cache):
    # 모의 개정. 같은 날 공포된 두 개정과 가지조문을 구분하는지 확인한다.
    row = {**law._versions("부가가치세법")[0], "공포일자": "20251201", "공포번호": "42"}
    drf.history(lambda name: [row] if name == "부가가치세법" else [])
    lines = ["부칙 <제42호>", "제1조(적용례) 제5조의 개정규정을 적용한다.",
             "제2조(적용례) 제5조의2의 개정규정을 적용한다."]
    unit = {"부칙공포일자": "20251201", "부칙공포번호": "00042", "부칙내용": lines}
    drf.article("3", "제5조", "제5조(과세기간)", title="과세기간")
    drf.document("3", [drf.articles["3", "제5조"]], 부칙={"부칙단위": [
        {**unit, "부칙공포번호": "41", "부칙내용": ["부칙 <제41호>"]}, unit,
    ]})
    document = drf.documents["3"]
    # 단독 조회는 오늘 시행본에서 공포일에 해당하는 부칙들을 찾는다.
    law_today("20260102")
    return document, lines


def _full_law_requests(drf):
    requests = []
    for path, query in drf.calls:
        params = parse_qs(query)
        if path == "lawService.do" and params.get("target") == ["eflaw"] and "JO" not in params:
            requests.append((params["MST"][0], params["efYd"][0]))
    return requests


def test_vat_article_links_only_its_revision_and_article(drf, vat_revision):
    _, lines = vat_revision
    args = ("부가가치세법", "제5조")
    outline = {"전체": "제5조 과세기간"}
    assert law.toc(*args, "20260101") == outline
    assert _full_law_requests(drf) == [("3", "20260101")]
    default = server.law_article(*args, "20260101")
    assert default["목차"] == outline
    assert _full_law_requests(drf) == [("3", "20260101")]
    assert server.law_article(*args, "20260101", with_addenda=False, event_date="20251231") == default
    assert _full_law_requests(drf) == [("3", "20260101")]  # 목차에 필요한 전문
    separate = server.article_addenda(*args, promulgated="20251201")
    assert _full_law_requests(drf) == [("3", "20260101")]
    assert [entry["전문"] for entry in separate["부칙"]] == [["부칙 <제41호>"], lines]
    together = server.law_article(*args, with_addenda=True, event_date="2026-01-01")
    assert together["본문"] == default["본문"]
    attached = together["부칙 적용례"]
    assert attached["전문"].splitlines() == separate["부칙"][1]["전문"]
    assert attached["조문별 적용례"] == [lines[1]]
    assert attached["시행일과 비교"] == "시행일 당일"
    assert attached["확인 상태"] == "원문 확인"
    assert _full_law_requests(drf) == [("3", "20260101")]  # 부칙도 같은 시행본 전문을 재사용


@pytest.mark.parametrize("case, reason", [
    ("empty", "부칙 없음"), ("other_revision", "공포"), ("fetch_error", "조회 실패"),
    ("wrong_edition", "시행본"), ("missing_number", "공포"), ("error_payload", "조회 실패"),
])
def test_vat_unverified_addenda_preserves_body_and_gives_followup(drf, vat_revision, case, reason):
    document, _ = vat_revision
    if case == "empty":
        document["부칙"]["부칙단위"] = []
    elif case == "other_revision":
        document["부칙"]["부칙단위"].pop()
    elif case == "fetch_error":
        def unavailable(*args):
            raise OSError("offline")
        drf.full_response = unavailable
    elif case == "wrong_edition":
        document["기본정보"] = {"법령일련번호": "4"}
    elif case == "missing_number":
        law._versions("부가가치세법")[0].pop("공포번호")
    else:
        document.clear()
        document["error"] = "service error"
    args = ("부가가치세법", "제5조", "20260101")
    baseline = server.law_article(*args)
    result = server.law_article(*args, with_addenda=True)
    attached = result.pop("부칙 적용례")
    assert result == baseline
    assert "전문" not in attached
    assert attached["확인 상태"] == "원문 확인 필요"
    assert reason in attached["안내"]
    assert "article_addenda" in attached["대체 조회"]
    assert attached["원문 위치"].endswith("lsiSeq=3")


def test_admin_rule_uses_its_own_dated_addenda(drf, drf_articles, monkeypatch):
    drf.history(lambda name: [])
    monkeypatch.setattr(server.admrul, "article", lambda name, article, as_of: {
        "법령": name, "조": article, "기준일": as_of, "본문": "제5조(내용)",
        "적용 시행일": "20260101", "부칙": "이 고시는 발령한 날부터 시행한다.",
    })
    result = server.law_article("예시 고시", "제5조", "20260101", with_addenda=True)
    assert result["부칙"]
    attached = result["부칙 적용례"]
    assert attached["확인 상태"] == "미지원"
    assert "행정규칙" in attached["안내"]
    assert "부칙" in attached["대체 조회"]


def test_local_article_agrees_with_separate_promulgation_lookup(law_today, drf_addenda, isolated_addenda_cache):
    law_today("20260101")
    args = ("지방세법", "제7조")
    attached = server.law_article(*args, "20260101", with_addenda=True)["부칙 적용례"]
    separate = server.article_addenda(*args, promulgated=attached["개정 식별 정보"]["공포일"])
    assert attached["전문"].splitlines() == separate["부칙"][0]["전문"]


def test_decree_delegation_uses_requested_tier(drf, vat_revision):
    document, lines = vat_revision
    name = "부가가치세법 시행령"
    row = {**law._versions("부가가치세법")[0], "법령명한글": name}
    drf.history(lambda law_name: [row] if law_name == name else [])
    document["기본정보"] = {"법령명_한글": name}
    result = server.law_article(name, "제5조", "20260101", with_delegation=True, with_addenda=True)
    assert result["위임체계"][0]["단계"] == "시행령"
    assert result["부칙 적용례"]["조문별 적용례"] == [lines[1]]


def test_missing_article_does_not_receive_verified_addenda(drf, vat_revision):
    drf.article_response = lambda *args: {"법령": {"조문": {"조문단위": []}}}
    args = ("부가가치세법", "제5조", "20260101")
    result = server.law_article(*args, with_addenda=True)
    assert result["목차"] == {"전체": "제5조 과세기간"}
    assert _full_law_requests(drf) == [("3", "20260101")]
    attached = result.pop("부칙 적용례")
    assert result == server.law_article(*args)
    assert attached["확인 상태"] == "원문 확인 필요"
    assert "국가법령정보센터" in attached["대체 조회"]
    assert _full_law_requests(drf) == [("3", "20260101")]  # 목차 요청 한 번


def test_appendix_explains_how_to_find_revision_addenda(vat_revision):
    args = ("부가가치세법", "별표", "20260101")
    base = server.law_article(*args)
    result = server.law_article(*args, with_addenda=True)
    attached = result.pop("부칙 적용례")
    assert base == result
    assert attached["확인 상태"] == "미지원"
    assert "promulgated" in attached["대체 조회"]
