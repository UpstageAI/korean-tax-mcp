"""사건일의 부칙 원문과 변경일을 모든 시행본을 읽은 결과와 대조한다."""
from datetime import date, timedelta
import random
from urllib.parse import parse_qs

import pytest

from korean_tax_mcp.lawcore import addenda


def all_changes(editions, bodies):
    return [row for row, change in zip(editions, addenda.body_changes(bodies)) if change == "바뀜"]


def test_table_borders_in_history_and_event_addenda(drf, law_today):
    from korean_tax_mcp import server

    name, article = "가상세법", "제84조의5"
    law_today("20221231")
    plain = "공제액 = 10"
    boxed = "┌──────┐\n│ 공제액 = 10 │\n└──────┘"
    for day, body in [("20200101", boxed), ("20210101", plain), ("20210601", boxed),
                      ("20220101", boxed.replace("10", "11"))]:
        drf.edition(name, day, day, 공포일자="20191201")
        drf.article(day, article, body)
    clause = "제2조(적용례) 제84조의5의 공제액은 │ 11 │로 한다."
    drf.document("20220101", 부칙={"부칙단위": [{"부칙공포일자": "20191201",
                                             "부칙내용": [["부칙 <제1호,2019.12.1>", clause]]}]})

    rows = server.article_history(name, article)["연혁"]
    assert [(row["시행일"], row["이 조 변경"]) for row in rows] == [
        ("20200101", "기준"), ("20210101", "그대로"), ("20210601", "그대로"), ("20220101", "바뀜")]
    event = server.article_addenda(name, article, event_date="20210301")
    assert event["이 조 본문이 바뀐 시행일(최근 시행본 비교)"] == {"사건 전": [], "사건 뒤": ["20220101"]}
    assert event["사건 뒤 시행일·사건 전 공포일(최근 시행본 비교)"] == [{"시행일": "20220101", "공포일": "20191201"}]
    assert event["사건 전 공포 부칙(이 조 언급)"][0]["이 조 관련"] == [clause]
    assert server.law_article(name, article, as_of="20210601")["본문"] == boxed


def test_old_application_in_cumulative_document(drf, law_today, monkeypatch):
    """누적 부칙에서 옛 적용례를 읽고, 옛 판 단건을 생략해도 변경일은 전 판 비교와 같다."""
    from korean_tax_mcp import law, server

    # article_addenda-1 녹화에서 시행일·공포일과 2030년 시행본의 누적 부칙을 발췌했다.
    # 제163조의3 단건은 녹화에 없어 본문 변경만 합성한다. 날짜를 본문으로 써서
    # 사건 양쪽에서 세 변경이 확정되고, 옛 판의 단건을 읽지 않는 경로를 지난다.
    dates = [
        ("20230701", "20221231"), ("20240101", "20231231"), ("20240517", "20230808"),
        ("20240701", "20231231"), ("20250101", "20241231"), ("20250701", "20241231"),
        ("20251001", "20251001"), ("20260101", "20251223"), ("20260102", "20251001"),
        ("20260421", "20260421"), ("20260701", "20251223"), ("20270101", "20261222"),
        ("20270909", "20260908"), ("20280101", "20261222"), ("20290101", "20261222"),
        ("20300101", "20241231"),
    ]
    name, article, event = "소득세법", "제163조의3", "20251115"
    law_today("20261227")
    for effective, published in dates:
        drf.edition(name, effective, effective, 공포일자=published)
        drf.article(effective, article, effective)
    clause = ("제10조(매입자발행계산서 발급에 관한 적용례) 제163조의3의 개정규정은 "
              "2023년 7월 1일 이후 재화 또는 용역을 공급받는 경우부터 적용한다.")
    unit = {"부칙공포일자": "20221231", "부칙공포번호": "19196",
            "부칙내용": [["부칙 <제19196호,2022.12.31>", clause]]}
    drf.document("20300101", 부칙={"부칙단위": [unit]})

    def queried_days():
        return [parse_qs(query)["efYd"][0] for path, query in drf.calls
                if path == "lawService.do" and "JO" in parse_qs(query)]

    actual = server.article_addenda(name, article, event_date=event)
    assert actual["사건 일자 시행본"] == "20251001"
    prior_units = actual["사건 전 공포 부칙(이 조 언급)"]
    assert isinstance(prior_units, list), prior_units
    prior, = prior_units
    assert (prior["공포일"], prior["이 조 관련"]) == ("20221231", [clause])
    assert clause in prior["시행일·일반 적용례"]
    assert "20230701" not in queried_days()

    # 같은 공개 도구에서 조문 비교만 6판 방식(대상 시행본 전부)으로 교체한다.
    def full_history(editions, jo, event):
        return all_changes(editions, addenda._history_bodies(jo, editions))

    law.clear_caches()
    drf.calls.clear()
    monkeypatch.setattr(addenda, "_event_changes", full_history)
    expected = server.article_addenda(name, article, event_date=event)
    assert set(queried_days()) == {effective for effective, _ in dates}
    assert actual == expected


def reported_changes(changes, event):
    before = [row for row in changes if row["시행일자"] <= event][-3:]
    after = [row for row in changes if row["시행일자"] > event][:3]
    delayed = [row for row in changes if row["공포일자"] and row["공포일자"] <= event < row["시행일자"]]
    return before, after, delayed


def compare_window(monkeypatch, editions, bodies, event, case):
    def read(jo, rows):
        return [bodies[int(row["법령일련번호"])] for row in rows]

    with monkeypatch.context() as patch:
        patch.setattr(addenda, "_history_bodies", read)
        actual = reported_changes(addenda._event_changes(editions, "000100", event), event)
    expected = all_changes(editions, read("000100", editions))
    assert actual == reported_changes(expected, event), (case, event)
    return actual


def test_seeded_event_windows(monkeypatch):
    rng = random.Random(20261229)
    origin = date(2015, 1, 1)

    days = [(origin + timedelta(days=offset)).strftime("%Y%m%d") for offset in range(3101)]

    for case in range(500):
        count = rng.choice((5, 12, 20, 25))
        alphabet = rng.choice((2, 3, 8, 30))
        unreadable = rng.choice((0, 0.1, 0.3))
        delayed = rng.choice((0, 0.1, 0.3))
        editions, bodies = [], []
        offsets = sorted(rng.sample(range(3000), count))
        if case % 2 == 0:
            i = rng.randrange(1, count)
            offsets[i] = offsets[i - 1]  # 같은 시행일, 서로 다른 판
        for i, offset in enumerate(offsets):
            lag = rng.randint(100, 1500) if rng.random() < delayed else rng.randint(0, 40)
            editions.append({"법령일련번호": str(i), "시행일자": days[offset],
                             "공포일자": days[max(0, offset - lag)]})
            bodies.append(None if rng.random() < unreadable else str(rng.randrange(alphabet)))
        if case % 3 == 0:
            rng.choice(editions)["공포일자"] = ""
        if case % 5 == 0:
            rng.shuffle(editions)  # 본문은 원래 판 번호로 찾는다.
        event = rng.choice([row["시행일자"] for row in editions]) if case % 2 == 0 else rng.choice(days)
        compare_window(monkeypatch, editions, bodies, event, case)


@pytest.mark.parametrize("has_delayed_edition,limit", [(False, 12), (True, 14)])
def test_event_window_limits_single_article_requests(drf, has_delayed_edition, limit):
    event = "20250115"
    editions, bodies = [], []
    for day in range(1, 31):
        effective = f"202501{day:02}"
        published = event if has_delayed_edition and day == 30 else effective
        editions.append({"법령일련번호": str(day), "시행일자": effective, "공포일자": published})
        drf.article(str(day), "제1조", effective)
        bodies.append(effective)

    changes = addenda._event_changes(editions, "000100", event)
    assert reported_changes(changes, event) == reported_changes(all_changes(editions, bodies), event)
    # 양쪽 여섯 판씩, 멀리 떨어진 지연 시행본이 있으면 그 판과 직전 판까지 읽는다.
    assert len(drf.calls) <= limit


@pytest.mark.parametrize("case", ["reversion", "scheduled", "unreadable", "delayed"])
def test_event_change_boundaries(monkeypatch, case):
    bodies = list("abcdefghijklmnopqrstuvwx")
    event = "20250112"
    editions = [{"법령일련번호": str(i), "시행일자": f"202501{i + 1:02}", "공포일자": f"202501{i + 1:02}"}
                for i in range(len(bodies))]
    if case == "reversion":
        bodies[9:12] = ["a", "b", "a"]
    elif case == "scheduled":
        editions[-1].update(공포일자=event, 시행일자="20500101")
    elif case == "unreadable":
        # 창 밖 지연 시행본의 직전 판을 못 읽어도 그 앞의 본문과 비교한다.
        editions[-1]["공포일자"] = event
        bodies[-2] = None
    else:
        # 사건 뒤 첫 세 변경보다 늦게 시행되지만 사건 전에 공포한 판.
        editions[16]["공포일자"] = "20241220"

    before, after, delayed = compare_window(monkeypatch, editions, bodies, event, case)
    if case == "reversion":
        assert before == editions[9:12]
    else:
        expected = editions[16] if case == "delayed" else editions[-1]
        assert delayed == [expected]
        assert expected not in after
