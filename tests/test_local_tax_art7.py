import json
from pathlib import Path

import pytest

from korean_tax_mcp import law, server


@pytest.fixture
def drf_articles(monkeypatch):
    source = Path(__file__).parent / "fixtures" / "local_tax_art7_law_articles.json"
    local = json.loads(source.read_text(encoding="utf-8"))
    national = "① 사업자에 대한 부가가치세의 과세기간은 다음 각 호와 같다."
    old = {"법령일련번호": "1", "시행일자": "20251001", "법령명한글": "지방세법"}
    new = {"법령일련번호": "2", "시행일자": "20260101", "법령명한글": "지방세법"}
    vat = {"법령일련번호": "3", "시행일자": "20260101", "법령명한글": "부가가치세법"}
    monkeypatch.setattr(law, "_versions", lambda name: [old, new] if name == "지방세법" else [vat])
    monkeypatch.setattr(law, "toc", lambda *args: {})
    monkeypatch.setattr(law, "links", lambda *args: {})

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

    monkeypatch.setattr(law, "_jo", fetch_article)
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
def drf_addenda(drf_articles, monkeypatch):
    from urllib.parse import parse_qs

    fixtures = Path(__file__).parent / "fixtures"
    editions = {}
    for date in ("20240101", "20251231", "20260101"):
        saved = json.loads((fixtures / f"local_tax_art7_{date}_law_articles.json").read_text(encoding="utf-8"))
        row = {**saved["연혁"], "법령명한글": "지방세법"}
        editions[row["법령일련번호"]] = row, saved["부칙"]

    fetch_article = law._jo
    monkeypatch.setattr(law, "_versions", lambda _: [row for row, _ in editions.values()])
    monkeypatch.setattr(law, "_jo", lambda mst, ef, jo: fetch_article(
        "2" if ef == "20260101" else "1", "20260101" if ef == "20260101" else "20251001", jo
    ))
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
    monkeypatch.setattr(law, "_get", fetch)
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


def test_local_article_preserves_body_when_addenda_unavailable(drf_addenda, monkeypatch):
    from urllib.error import URLError

    def unavailable(*args):
        raise URLError("offline")

    monkeypatch.setattr(law, "_get", unavailable)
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


def test_local_article_default_response_bytes_unchanged(drf_articles, monkeypatch):
    from hashlib import sha256

    def unexpected(*args):
        pytest.fail("부칙 포함을 켜지 않았는데 전문을 요청함")

    monkeypatch.setattr(law, "_eflaw", unexpected)
    args = ("지방세법", "제7조", "20260101")
    default = server.law_article(*args, paragraph="제11항 제4호")
    disabled = server.law_article(*args, paragraph="제11항 제4호", with_addenda=False, event_date="20251231")
    encode = lambda result: json.dumps(result, ensure_ascii=False).encode("utf-8")
    assert encode(disabled) == encode(default)
    assert sha256(encode(default)).hexdigest() == "42248a243abcb5bbcef6ae1ce621737d1a20c5a00029a8c4c64afc1feff2d833"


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
