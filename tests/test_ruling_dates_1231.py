"""해석·판례 찾기가 등록일 시작·끝을 지키는지 — 망 없이 ntis._act를 바꿔 끼운다.

가짜 국세청은 날짜 조건을 무시하고 늘 모든 문서를 준다(실제로 겪은 결함). 그래도 범위 밖이 0건이어야 한다.
"""
import pytest

from korean_tax_mcp import ntis, server, tribunal

SHORT = "가지급금"
LONG = "특수관계법인 업무무관 가지급금 인정이자 익금산입 대상인지 여부"
DAYS = ("20221231", "20230101", "20230615", "20231231", "20240101", "20250728", "")
BASE_PARAM = {
    "schVcb": SHORT, "startCount": 1, "collection": "question,precedent", "sortField": "SCORE/DESC", "searchType": "",
    "viewCount": "10", "useSynonymYn": "Y", "mainIdCtl": [], "icldVcbCtl": [], "exclVcbCtl": [], "rltnStttCtl": [],
    "ntstTlawClCdList": [],
}


def doc(day, tax="법인"):
    return {"NTST_DCM_DSCM_CNTN": f"서면-{day or '빈날짜'}", "TTL": "가지급금 인정이자", "GIST_CNTN": "업무무관 가지급금",
            "NTST_TLAW_CL_NM": tax, "NTST_DCM_RGT_DT": day, "DOC_ID": f"id{day}"}


@pytest.fixture
def nts(monkeypatch):
    """보낸 인자를 모으고, days에 적힌 등록일의 문서를 조건과 상관없이 모두 준다."""
    class Fake:
        days = DAYS
        sent: list = []

        def act(self, action, param):
            assert action == "ASEISA001MR01"
            self.sent.append(param)
            return {"searchResultVO": {"collectionList": [
                {"collectionName": "question", "nameKr": "질의회신", "totalCount": len(self.days),
                 "resultList": [doc(day) for day in self.days]}]}}

    fake = Fake()
    fake.sent = []
    monkeypatch.setattr(ntis, "_act", fake.act)
    return fake


def days_of(result):
    return sorted(r["일자"] for r in result["결과"])


@pytest.mark.parametrize("query,sort", [(SHORT, "정확도"), (SHORT, "최신"), (LONG, "정확도"), (LONG, "최신")])
@pytest.mark.parametrize("since,until,expected", [
    ("", "20231231", ["2022.12.31.", "2023.01.01.", "2023.06.15.", "2023.12.31."]),   # 끝일 당일은 들어가고 다음 날은 빠짐
    ("20230101", "", ["2023.01.01.", "2023.06.15.", "2023.12.31.", "2024.01.01.", "2025.07.28."]),   # 시작일 당일과 전날
    ("20230101", "20231231", ["2023.01.01.", "2023.06.15.", "2023.12.31."]),
    ("20231231", "20231231", ["2023.12.31."]),   # 하루만
])
def test_only_documents_in_period(nts, query, sort, since, until, expected):
    r = server.search_tax_rulings(query, sort=sort, since=since, until=until)
    assert days_of(r) == expected   # 등록일이 빈 줄도 빠진다
    assert r["부분 결과"] == [ntis.DROPPED_NOTE]   # 여러 검색어로 모아도 한 번만 적는다


def test_long_query_is_pooled(nts):
    server.search_tax_rulings(LONG, until="20231231")
    assert len(nts.sent) > 1
    assert all(p["schDtBase"] == "DCM_RGT_DTM" and p["bltnEndDtm"] == "20231231235959" for p in nts.sent)


def test_nothing_dropped_means_no_partial_note(nts):
    nts.days = ("20230101", "20231231")
    r = server.search_tax_rulings(SHORT, since="20230101", until="20231231")
    assert len(r["결과"]) == 2 and "부분 결과" not in r


def test_all_dropped_is_noted(nts):
    nts.days = ("20250728",)
    r = server.search_tax_rulings(SHORT, until="20231231")
    assert r["결과"] == [] and r["부분 결과"] == [ntis.DROPPED_NOTE]


@pytest.mark.parametrize("since,until,extra", [
    ("20230101", "20231231", {"bltnStrtDtm": "20230101000000", "bltnEndDtm": "20231231235959"}),
    ("", "20231231", {"bltnEndDtm": "20231231235959"}),
    ("20230101", "", {"bltnStrtDtm": "20230101000000"}),
])
def test_sent_params_with_dates(nts, since, until, extra):
    server.search_tax_rulings(SHORT, since=since, until=until)
    assert nts.sent == [{**BASE_PARAM, **extra, "schDtBase": "DCM_RGT_DTM"}]


@pytest.mark.parametrize("since,until", [("2023-01-01", "2023-12-31"), ("2023.01.01.", "2023.12.31.")])
def test_date_notations_still_accepted(nts, since, until):
    r = server.search_tax_rulings(SHORT, since=since, until=until)
    assert days_of(r) == ["2023.01.01.", "2023.06.15.", "2023.12.31."]


# ── 날짜를 넣지 않은 검색: 보낸 인자 전체와 순서 있는 결과 행 전체를 손으로 적은 기대값과 대조한다 ──
CAUTION = "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조"
LINK = "https://taxlaw.nts.go.kr/qt/USEQTA002P.do?ntstDcmId="
RAW = {   # 국세청이 준 순서. 정확도 순위와 겹침 순위가 다르게, 등록일이 빈 줄도 넣었다
    "question": [("서면-1", "사택 제공", "부당행위 여부", "법인", "20250728", "101"),
                 ("서면-2", "업무무관 가지급금 인정이자 익금산입", "특수관계법인 대상인지", "법인", "", "102"),
                 ("서면-3", "가지급금 인정이자", "이자율 적용", "소득", "20201105", "103")],
    "precedent": [("대법원-4", "가지급금 인정이자 익금산입", "업무무관 여부", "법인", "20240101", "201"),
                  ("심사-5", "접대비 한도", "한도 계산", "부가", "20231231", "202")],
}


def row(kind, label, number, title, gist, tax, day, did, total):
    return {"검색 종류": kind, "일자 기준": "등록일", "구분": label, "문서번호": number, "제목": title, "요지": gist, "세목": tax,
            "일자": day, "id": did, "링크": LINK + did, "전체건수": total}


Q1 = row("해석", "질의회신", "서면-1", "사택 제공", "부당행위 여부", "법인", "2025.07.28.", "101", 31)
Q2 = row("해석", "질의회신", "서면-2", "업무무관 가지급금 인정이자 익금산입", "특수관계법인 대상인지", "법인", "", "102", 31)
Q3 = row("해석", "질의회신", "서면-3", "가지급금 인정이자", "이자율 적용", "소득", "2020.11.05.", "103", 31)
P4 = row("판례", "판례", "대법원-4", "가지급금 인정이자 익금산입", "업무무관 여부", "법인", "2024.01.01.", "201", 12)
P5 = row("판례", "판례", "심사-5", "접대비 한도", "한도 계산", "부가", "2023.12.31.", "202", 12)


@pytest.fixture
def varied(monkeypatch):
    """제목·요지·등록일이 서로 다른 문서를 두 종류로 준다. empty_for에 든 검색어에는 0건."""
    class Fake:
        empty_for: tuple = ()

        def __init__(self): self.sent = []

        def act(self, action, param):
            assert action == "ASEISA001MR01"
            self.sent.append(param)
            keys = ("NTST_DCM_DSCM_CNTN", "TTL", "GIST_CNTN", "NTST_TLAW_CL_NM", "NTST_DCM_RGT_DT", "DOC_ID")
            return {"searchResultVO": {"collectionList": [
                {"collectionName": name, "nameKr": label, "totalCount": total,
                 "resultList": [] if param["schVcb"] in self.empty_for else [dict(zip(keys, r)) for r in RAW[name]]}
                for name, label, total in (("question", "질의회신", 31), ("precedent", "판례", 12))]}}

    fake = Fake()
    monkeypatch.setattr(ntis, "_act", fake.act)
    return fake


@pytest.mark.parametrize("sort,field,expected", [
    ("정확도", "SCORE/DESC", [Q1, Q2, Q3, P4, P5]),   # 국세청이 준 순서 그대로
    ("최신", "DATE/DESC", [Q1, P4, P5, Q3, Q2]),   # 등록일 내림차순, 빈 등록일은 맨 뒤
])
def test_without_dates_single_search_unchanged(varied, sort, field, expected):
    r = server.search_tax_rulings(SHORT, sort=sort)
    assert varied.sent == [{**BASE_PARAM, "sortField": field}]
    assert r == {"결과": expected, "주의": CAUTION}


def test_without_dates_pooled_search_unchanged(varied):
    r = server.search_tax_rulings(LONG)
    # 핵심어 조회는 함께 나가므로 순서는 보지 않고, 검색어 다섯과 나머지 인자 전체를 본다
    words = (LONG, "업무무관 가지급금 인정이자 익금산입 대상인지", "가지급금 인정이자 익금산입 대상인지", "인정이자 익금산입 대상인지",
             "익금산입 대상인지")
    assert varied.sent[0]["schVcb"] == LONG
    assert sorted(varied.sent, key=lambda p: p["schVcb"]) == [{**BASE_PARAM, "schVcb": w, "viewCount": "30"} for w in sorted(words)]
    how = {"검색 방식": "원문·핵심어 검색 후보를 질문과의 겹침으로 재정렬"}
    assert r == {"결과": [{**x, **how} for x in (Q2, P4, Q3, Q1, P5)], "주의": CAUTION}


def test_without_dates_shortened_retry_unchanged(varied):
    varied.empty_for = (LONG,)
    r = server.search_tax_rulings(LONG, sort="최신")
    short = "업무무관 가지급금 인정이자 익금산입 대상인지"
    assert varied.sent == [{**BASE_PARAM, "schVcb": w, "sortField": "DATE/DESC"} for w in (LONG, short)]
    assert r == {"결과": [{**x, "검색어(축약)": short} for x in (Q1, P4, P5, Q3, Q2)], "주의": CAUTION}


@pytest.mark.parametrize("since,until,name", [
    ("", "2023", "until"), ("202301", "", "since"), ("", "20230230", "until"), ("20231301", "", "since"),
    ("", "2023-12-311", "until"), ("작년", "", "since"), ("20240101", "20231231", "since"),
    # 기호를 지우면 여덟 자리가 되지만 연·월·일 경계가 맞지 않는 글
    ("", "2023-1-231", "until"), ("", "2023-1-2 10시", "until"), ("2023-1-231", "", "since"), ("", "2023-123-1", "until"),
    ("", "202-31-231", "until"),
])
def test_bad_dates_are_input_errors(nts, since, until, name):
    r = server.search_tax_rulings(SHORT, since=since, until=until)
    assert r["오류 종류"] == "입력" and r["error"].startswith(name)
    assert nts.sent == []


def recent_days(result):
    return [x["일자"] for x in result["쟁점별"][0]["결과"] if x["선정"] == "최근"]


def fake_recent(monkeypatch, days, accurate=()):
    """정확도 검색은 accurate(기본 0건), 최신 검색은 days의 문서를 준다."""
    sent = []

    def act(action, param):
        latest = param["sortField"] == "DATE/DESC"
        if latest: sent.append(param)
        return {"searchResultVO": {"collectionList": [
            {"collectionName": "question", "nameKr": "질의회신", "totalCount": 9,
             "resultList": [doc(day) for day in (days if latest else accurate)]}]}}

    monkeypatch.setattr(ntis, "_act", act)
    return sent


def test_recent_excludes_older_documents(monkeypatch, law_today):
    import datetime
    law_today(datetime.date(2026, 12, 31))   # 3년(365일×3) 전은 2024.01.01.
    sent = fake_recent(monkeypatch, ("20240101", "20231231"))
    r = server.search_rulings_by_issue([SHORT], recent_years=3)
    assert recent_days(r) == ["2024.01.01."]
    assert r["부분 결과"] == [f"쟁점 1 최근 검색: {ntis.DROPPED_NOTE}"]
    # 보내는 인자는 고치기 전과 같다(schDtBase 없음)
    assert sent == [{**BASE_PARAM, "sortField": "DATE/DESC", "viewCount": "2", "bltnStrtDtm": "20240101000000"}]


@pytest.mark.parametrize("days,accurate", [
    (("20200101", "20190101"), ()),   # 받은 문서가 모두 기간 밖
    (("20250728", "20200101"), ("20250728",)),   # 기간 안에 남은 문서가 정확도 결과와 겹침
])
def test_recent_dropped_is_noted_even_without_recent_rows(monkeypatch, law_today, days, accurate):
    import datetime
    law_today(datetime.date(2026, 12, 31))
    fake_recent(monkeypatch, days, accurate)
    r = server.search_rulings_by_issue([SHORT], recent_years=3)
    assert recent_days(r) == []
    assert r["부분 결과"] == [f"쟁점 1 최근 검색: {ntis.DROPPED_NOTE}"]


def test_recent_nothing_dropped_has_no_note(monkeypatch, law_today):
    import datetime
    law_today(datetime.date(2026, 12, 31))
    fake_recent(monkeypatch, ("20250728", "20240101"))
    r = server.search_rulings_by_issue([SHORT], recent_years=3)
    assert recent_days(r) == ["2025.07.28.", "2024.01.01."] and "부분 결과" not in r


# ── 조세심판원 결정례: 가짜 법제처 응답이 실제 tribunal.search를 거치게 하고, 일곱 칸 행 전체를 대조한다 ──
def decision(number, title, day, seq):
    return {"구분": "조세심판", "문서번호": number, "제목": title, "일자": day, "id": f"tt:{seq}",
            "링크": f"https://www.law.go.kr/LSW/specialDeccInfoP.do?spDeccSeq={seq}", "지방세": True}


D1 = decision("조심2022지0001", "취득세 중과세율 적용 여부", "2022.12.31.", "9001")
D2 = decision("조심2022지0002", "법인의 주택 취득", "2023.01.01.", "9002")
D3 = decision("조심2023지0003", "대도시 내 본점 설치", "2023.12.31.", "9003")
D4 = decision("조심2023지0004", "고급주택 해당 여부", "2024.01.01.", "9004")
D5 = decision("조심2023지0005", "의결일이 빈 결정", ".", "9005")
LOCAL_NOTE = ("지방세(취득세·재산세 등) 해석·심판례는 국세법령정보시스템에 거의 없음(옛 등록세·감사원 심사 일부) — "
              "지방세 불복은 행정심판법 적용 배제(지방세기본법 제98조제1항)·심판청구 필요적 전치(제3항)이므로 "
              "'조세심판원 결정례' 항목(법제처 특별행정심판재결례)을 먼저 보고, 행정안전부 유권해석은 지방세법령정보시스템에서 확인")


@pytest.fixture
def decisions(monkeypatch):
    """법제처 검색 응답을 준다. 셋째 줄은 국세 사건이라 날짜와 상관없이 빠진다(local_only)."""
    calls = []
    keys = ("청구번호", "사건명", "의결일자", "특별행정심판재결례일련번호")
    raw = [("조심2022지0001", "취득세 중과세율 적용 여부", "2022.12.31", "9001"),
           ("조심2022지0002", "법인의 주택 취득", "2023.01.01", "9002"),
           ("조심2023서0009", "법인세 사건", "2023.06.15", "9009"),
           ("조심2023지0003", "대도시 내 본점 설치", "2023.12.31", "9003"),
           ("조심2023지0004", "고급주택 해당 여부", "2024.01.01", "9004"),
           ("조심2023지0005", "의결일이 빈 결정", "", "9005")]

    def search_raw(query, n, sort, page=1):
        calls.append((query, n, sort, page))
        return {"Decc": {"totalCnt": str(len(raw)), "decc": [dict(zip(keys, r)) for r in raw]}}

    monkeypatch.setattr(tribunal, "_BILL", {})
    monkeypatch.setattr(tribunal, "_search_raw", search_raw)
    return calls


def test_tribunal_decisions_filtered_by_decision_day(nts, decisions):
    r = server.search_tax_rulings("취득세 중과", since="20230101", until="20231231")
    assert r["조세심판원 결정례"] == [D2, D3]
    assert "의결일" in r["주의"] and "등록일이 아니라" in r["주의"]


def test_tribunal_period_keeps_requested_count(nts, decisions):
    r = server.search_tax_rulings("취득세 중과", since="20230101", n=1)
    assert r["조세심판원 결정례"] == [D2]


def test_tribunal_decisions_without_dates_unchanged(varied, decisions):
    r = server.search_tax_rulings("취득세 중과")
    assert varied.sent == [{**BASE_PARAM, "schVcb": "취득세 중과"}]
    assert decisions == [("취득세 중과", 10, "정확도", 1)]
    # 의결일이 빈 줄도 순서도 그대로
    assert r == {"결과": [Q1, Q2, Q3, P4, P5], "조세심판원 결정례": [D1, D2, D3, D4, D5], "지방세 안내": LOCAL_NOTE, "주의": CAUTION}
