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
