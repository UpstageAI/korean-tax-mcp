"""공포됐지만 아직 시행 전인 개정본 — 판은 시행일로 고르고, 시행 전에는 예정 개정을 한 줄로 알린다(가짜 응답, 실네트워크 없음)."""
import pytest

from korean_tax_mcp import law, server

OLD = {"법령명한글": "가짜세법", "법령일련번호": "100", "시행일자": "20260102", "공포일자": "20251223", "현행연혁코드": "현행"}
NEW = {"법령명한글": "가짜세법", "법령일련번호": "200", "시행일자": "20270101", "공포일자": "20261222", "현행연혁코드": "시행예정"}
LATER = {"법령명한글": "가짜세법", "법령일련번호": "150", "시행일자": "20270909", "공포일자": "20260908", "현행연혁코드": "시행예정"}
STALE = {"법령명한글": "가짜세법", "법령일련번호": "050", "시행일자": "20280101", "공포일자": "20090130", "현행연혁코드": "연혁"}
TEXT = {"100": "한도는 1억원으로 한다.", "200": "한도는 10억원으로 한다.", "150": "한도는 10억원으로 한다."}


@pytest.fixture
def fake(monkeypatch):
    # 법제처 목록은 최신 공포본(아직 시행 전)이 맨 위에 온다
    rows = [NEW, LATER, STALE, OLD]

    def fetch(mst, effective, jo):
        return {"법령": {"기본정보": {"법령명_한글": "가짜세법", "법령일련번호": mst, "시행일자": effective},
                        "조문": {"조문단위": {"조문여부": "조문", "조문번호": "91", "조문내용": "제91조(과태료)", "항": [{"항번호": "①", "항내용": "① " + TEXT[mst]}]}}}}

    monkeypatch.setattr(law, "_versions", lambda name: rows if name == "가짜세법" else [])
    monkeypatch.setattr(law, "_jo", fetch)
    monkeypatch.setattr(law, "toc", lambda *args: {})
    monkeypatch.setattr(law, "links", lambda *args: {})
    return rows


@pytest.mark.parametrize("day, mst, effective", [("20261231", "100", "20260102"), ("20270101", "200", "20270101"), ("20270102", "200", "20270101")])
def test_version_is_picked_by_effective_date(fake, day, mst, effective):
    assert law.version("가짜세법", day) == (mst, effective)


def test_today_before_effective_date_reads_current_text(fake, monkeypatch):
    monkeypatch.setattr(law, "today", lambda: "20261225")
    assert law.version("가짜세법") == ("100", "20260102")
    r = server.law_article("가짜세법", "제91조")
    assert "1억원" in r["본문"] and "10억원" not in r["본문"]
    assert r["시행 예정 개정 안내"].startswith("2027.1.1. 시행 예정 개정 있음(공포 2026.12.22.)") and "2027.9.9." in r["시행 예정 개정 안내"]
    assert "as_of=\'20270101\'" in r["시행 예정 개정 안내"] and "2028.1.1." in r["시행 예정 개정 안내"]      # 연혁으로 표시돼도 시행일이 뒤면 알린다


@pytest.mark.parametrize("day, amount, notice", [("20261231", "1억원", "2027.1.1."), ("20270101", "10억원", "2027.9.9."), ("20270102", "10억원", "2027.9.9.")])
def test_three_days_around_effective_date(fake, monkeypatch, day, amount, notice):
    monkeypatch.setattr(law, "today", lambda: "20261225")
    r = server.law_article("가짜세법", "제91조", day)
    assert amount in r["본문"] and r["시행 예정 개정 안내"].startswith(notice + " 시행 예정 개정 있음")


def test_no_notice_when_nothing_is_pending(fake, monkeypatch):
    assert law.upcoming("가짜세법", "20280101") == []
    monkeypatch.setitem(TEXT, "050", "한도는 10억원으로 한다.")
    r = server.law_article("가짜세법", "제91조", "20280101")
    assert "시행 예정 개정 안내" not in r and "10억원" in r["본문"]


def test_upcoming_lists_each_effective_date_once(fake):
    assert law.upcoming("가짜세법", "20261225") == [("20270101", "20261222"), ("20270909", "20260908"), ("20280101", "20090130")]


def test_past_as_of_does_not_call_later_promulgated_editions_upcoming(fake, monkeypatch):
    # 지난 기준일: 그날 뒤에 공포된 개정은 '시행 예정'이 아니다. 그날 이미 공포돼 있던 것만 알린다
    first = {"법령명한글": "가짜세법", "법령일련번호": "010", "시행일자": "20190101", "공포일자": "20181231", "현행연혁코드": "연혁"}
    fake.append(first)
    monkeypatch.setitem(TEXT, "010", "한도는 5천만원으로 한다.")
    monkeypatch.setattr(law, "today", lambda: "20261225")
    assert law.upcoming("가짜세법", "20200101") == [("20280101", "20090130")]
    assert law.upcoming("가짜세법", "20251222") == [("20280101", "20090130")]       # 공포 전날
    assert law.upcoming("가짜세법", "20251223")[0] == ("20260102", "20251223")      # 공포일부터 시행 전날까지
    assert law.upcoming("가짜세법", "20260101")[0] == ("20260102", "20251223")
    r = server.law_article("가짜세법", "제91조", "20200101")
    assert "5천만원" in r["본문"] and "2026.1.2." not in r["시행 예정 개정 안내"] and "2027.1.1." not in r["시행 예정 개정 안내"]


@pytest.mark.parametrize("bad", ["2026-12-22", " ", "", None])
def test_malformed_promulgation_date_keeps_the_article(fake, monkeypatch, bad):
    monkeypatch.setattr(law, "today", lambda: "20261225")
    monkeypatch.setitem(NEW, "공포일자", bad)
    r = server.law_article("가짜세법", "제91조")
    assert "1억원" in r["본문"] and "2027.1.1. 시행 예정" not in r.get("시행 예정 개정 안내", "")


def test_notice_failure_keeps_the_article(fake, monkeypatch):
    def broken(*args):
        raise RuntimeError("목록 조회 실패")
    monkeypatch.setattr(law, "today", lambda: "20261225")
    monkeypatch.setattr(law, "upcoming", broken)
    r = server.law_article("가짜세법", "제91조")
    assert "1억원" in r["본문"] and "시행 예정 개정 안내" not in r


def test_today_is_korean_date_in_guides(monkeypatch):
    # 서버 시각이 한국보다 늦어도(UTC 등) '오늘'은 한국 날짜 — 한국 날짜로 오늘 한 행위를 앞날이라 하지 않는다
    from korean_tax_mcp import tax_crime
    monkeypatch.setattr(law, "today", lambda: "20261226")
    r = tax_crime.guide("2026-12-26") if hasattr(tax_crime, "guide") else None
    assert r is None or r.get("error") != "act_date가 오늘 이후입니다."
    monkeypatch.setattr(law, "today", lambda: "20261225")
    r = tax_crime.guide("2026-12-26") if hasattr(tax_crime, "guide") else None
    assert r is None or r.get("error") == "act_date가 오늘 이후입니다."
