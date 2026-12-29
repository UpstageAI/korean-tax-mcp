"""한 호출에서 받은 전문·제명 검색 결과를 실제 단건·별도 검색과 대조한다."""
from urllib.parse import parse_qs

import pytest

from drf_fake import article_unit, fixture
from korean_tax_mcp.lawcore import edition, law_article, links, memo, source, text

DAY = "20250101"
MST = "267821"
PATH = "lawService.do"
# 순서를 맞추는 Event 대기의 상한. 정상 경로에서는 바로 풀리고, 멈춘 경우에만 이 시간 뒤 실패한다.
# 시간 예산이 걸린 시험은 budget_clock(0초에서 멈춘 시계)을 써서 남은 시간이 벽시계에 따라 달라지지 않게 한다.
GUARD = 30


def title_pages(pages, totals=None):
    def fetch(path, query):
        page = int(parse_qs(query)["page"][0])
        rows = [{"법령명한글": name, "법령ID": "1"} for name in pages[page - 1]]
        total = totals[page - 1] if totals else sum(map(len, pages))
        return {"LawSearch": {"totalCnt": total, "law": rows}}

    return source.RecordedSource(handler=fetch)


def requested(reader):
    return sorted(int(parse_qs(q)["page"][0]) for _, q in reader.calls)


def eight_pages(head, filler):
    """701행 8쪽. 첫 쪽 뒤 묶음은 [2, 3], [4..8]이다."""
    pages = [list(head)] + [[filler] * 100 for _ in range(6)] + [[filler]]
    pages[0] += [filler] * (100 - len(head))
    return pages


@pytest.mark.parametrize("boundary", [2, 3, 4])
def test_hangul_name_search_continues_at_equal_key_and_stops_per_batch(boundary):
    law = "가나법 시행령"
    variants = ["가나법\u3000시행령", "가나법\t시행령", "가나법시행령", "가 나법 시행령"]
    assert {edition._search_order_key(name) for name in variants} == {"가나법시행령"}
    later = "가나법시행령 특례"
    pages = [[law] * 100] + [variants * 25 for _ in range(6)] + [[later]]
    pages[boundary - 1] = pages[boundary - 1][:10] + [later] * 90
    for page in range(boundary, 7):
        pages[page] = [later] * 100
    reader = title_pages(pages)
    with source.use(source=reader):
        rows = edition.versions(law)
    # 같은 키는 계속 받는다. 경계를 지난 묶음에서 멈추고, 4쪽에서 지나면 마지막 묶음까지 받는다.
    assert requested(reader) == ([1, 2, 3] if boundary <= 3 else list(range(1, 9)))
    assert len(rows) == 100 + 100 * (boundary - 2) + 10


@pytest.mark.parametrize("dot", ["ㆍ", "·", "・"])
def test_dot_name_reads_past_server_order_that_ignores_dots(dot):
    # 검토 재현: 서버가 가운뎃점을 무시하면 점 없는 '가나법' 100건 뒤에 '가ㆍ나법' 5건이 온다.
    law = f"가{dot}나법"
    reader = title_pages([["가나법"] * 100, [law] * 5])
    with source.use(source=reader):
        rows = edition.versions(law)
    assert [row["법령명한글"] for row in rows] == [law] * 5
    assert requested(reader) == [1, 2]


def _filler(key):
    """찾는 키보다 크고, 처음 갈리는 자리가 한글 음절끼리인 이름."""
    last = max(i for i, char in enumerate(key) if edition._syllable(char))
    return key[:last] + "힣"


@pytest.mark.parametrize(("law", "stops"), [
    ("가나법", True), ("가ㆍ나법", False), ("가·나법", False), ("가나법 2", False),
    ("가나법A", False), ("가나법(가)", False), ("「가나법」", False),
])
def test_only_hangul_syllable_names_stop_early(law, stops):
    filler = _filler(edition._search_order_key(law))
    assert edition._past(filler, edition._search_order_key(law))
    pages = eight_pages([law], filler)
    pages[-1] = [law]  # 서버 정렬이 다르면 뒤쪽에 같은 이름이 올 수 있다.
    reader = title_pages(pages)
    with source.use(source=reader):
        rows = edition.versions(law)
    assert requested(reader) == ([1] if stops else list(range(1, 9)))
    assert len(rows) == (1 if stops else 2)


@pytest.mark.parametrize("matched", [True, False])
def test_name_search_does_not_stop_before_a_matching_row(matched):
    pages = eight_pages(["나법"] if matched else [], "다법")
    pages[-1] = ["나법"]
    reader = title_pages(pages)
    with source.use(source=reader):
        rows = edition.versions("나법")
    assert requested(reader) == ([1] if matched else list(range(1, 9)))
    assert len(rows) == 1  # 일치 행이 없으면 끝까지 받아 마지막 쪽의 판을 찾는다.


@pytest.mark.parametrize("changed", [False, True])
def test_changed_total_count_reads_to_the_end(changed):
    pages = [["가나법"] * 100, ["가나법"] * 100, ["다법"] * 100, *([["다법"] * 100] * 4), ["가나법"]]
    totals = [701] * 8
    if changed:
        totals[1] = 702
    reader = title_pages(pages, totals)
    with source.use(source=reader):
        rows = edition.versions("가나법")
    assert requested(reader) == (list(range(1, 9)) if changed else [1, 2, 3])
    assert len(rows) == (201 if changed else 200)


@pytest.mark.parametrize("inversion", ["first", "later", "boundary"])
def test_seen_inversion_disables_early_stop_for_rest_of_search(inversion):
    pages = eight_pages(["나법"] * 100, "하법")
    pages[1] = ["나법"] * 100
    pages[-1] = ["나법"]
    if inversion == "first":
        pages[0][0] = "다법"
    elif inversion == "later":
        pages[1][1] = "다법"
    else:
        pages[1][0] = "가"
    reader = title_pages(pages)
    with source.use(source=reader):
        rows = edition.versions("나법")
    assert requested(reader) == list(range(1, 9))
    assert rows[-1]["법령명한글"] == "나법"


def _round_trips(monkeypatch, pages, law):
    from dataclasses import replace

    sizes = []
    active = edition.runtime

    def batch(fn, items):
        sizes.append(len(items))
        return active.batch(fn, items)

    monkeypatch.setattr(edition, "runtime", replace(active, batch=batch, max_concurrent=6))
    reader = title_pages(pages)
    with source.use(source=reader):
        edition.versions(law)
    return sizes, requested(reader)


@pytest.mark.parametrize("count", range(1, 21))
@pytest.mark.parametrize("law", ["가나법", "가ㆍ나법"])
def test_unstopped_search_needs_no_more_round_trips_than_full_batches(monkeypatch, count, law):
    # 멈추지 않는 검색: 같은 이름만 계속 나오거나(멈출 수 있는 이름), 가운뎃점이 든 이름.
    pages = [[law] * 100 for _ in range(count)]
    sizes, pages_read = _round_trips(monkeypatch, pages, law)
    assert pages_read == list(range(1, count + 1))
    assert sum(sizes) == count - 1 and max(sizes, default=1) <= 6
    assert len(sizes) == -(-(count - 1) // 6)  # 기존: 2쪽부터 동시 6칸씩
    if law == "가나법":  # 남는 칸을 앞 묶음에서 줄여 일찍 판정한다(최소 2쪽).
        assert sizes == sorted(sizes)
        assert sizes[:1] == {8: [2], 10: [3], 20: [2]}.get(count, sizes[:1])
        assert count != 20 or sizes == [2, 5, 6, 6]
    else:
        assert all(size == 6 for size in sizes[:-1])


@pytest.mark.parametrize("by_id", [False, True])
def test_identity_search_keeps_candidates_beyond_name_boundary(by_id):
    law = "가·나법 시행령"
    later = "가ㆍ나법시행령 특례"
    variants = ["가・나법 시행령", "가ㆍ나법시행령", "가·나법시행령"]
    reader = title_pages([[later] * 100, variants])
    with source.use(source=reader):
        rows = edition.versions(law, law_id="1") if by_id else edition.versions(law, by_identity=True)
    assert [row["법령명한글"] for row in rows] == ([later] * 100 if by_id else []) + variants
    assert [parse_qs(q)["page"][0] for _, q in reader.calls] == ["1", "2"]


def test_name_search_keeps_twenty_page_limit():
    def fetch(path, query):
        page = int(parse_qs(query)["page"][0])
        return {"LawSearch": {"totalCnt": 2100, "law": [{"법령명한글": "예시법", "쪽": page}] * 100}}

    reader = source.RecordedSource(handler=fetch)
    with source.use(source=reader):
        rows = edition.versions("예시법")
    assert [row["쪽"] for row in rows] == [page for page in range(1, 21) for _ in range(100)]
    assert sorted(int(parse_qs(q)["page"][0]) for _, q in reader.calls) == list(range(1, 21))


def test_full_document_matches_recorded_single_article_readers():
    # 같은 판의 전문과 각 JO에서 독립적으로 발췌한 장·절, 조, 첫 항·호, 삭제 조문.
    responses = fixture("decree_article_readings.json")
    name = "소득세법 시행령"
    row = {"법령명한글": name, "시행일자": DAY, "법령일련번호": MST, "법령ID": "003956"}
    articles = ["제8조의2", "제9조", "제17조의2"]

    def fetch(path, query):
        if path == "lawSearch.do":
            return {"LawSearch": {"law": row}}
        return responses[parse_qs(query).get("JO", ["full"])[0]]

    with source.use(source=source.RecordedSource(handler=fetch)):
        direct = [text.article(name, article, DAY) for article in articles]
    recorded = source.RecordedSource(handler=fetch)
    with source.use(source=recorded), memo.request_scope():
        text._eflaw(MST, DAY)
        assert [text.article(name, article, DAY) for article in articles] == direct
        for article in articles:
            jo = edition.jo6(article)
            inferred = text._article_for_reading(MST, DAY, jo)["법령"]
            single = responses[jo]["법령"]
            assert inferred["법령키"] == single["법령키"]
            assert inferred["조문"] == single["조문"]
            assert inferred["기본정보"] == {k: v for k, v in single["기본정보"].items() if k != "별표편집여부"}
            assert list(law_article.texts(inferred)) == list(law_article.texts(single))
            inferred["조문"].clear()
        assert [q for path, q in recorded.calls if path == PATH] == [f"target=eflaw&MST={MST}&efYd={DAY}"]
        # 기본정보 전체를 읽는 호출자는 JO에서만 오는 칸까지 원래대로 받는다.
        assert text._jo(MST, DAY, "000802") == responses["000802"]


@pytest.mark.parametrize("mst,day,jo", [(MST, "20250102", "000802"), ("267822", DAY, "000802"),
                                        (MST, DAY, "000800"), (MST, DAY, "001705")])
def test_unconfirmed_edition_or_branch_uses_direct_request(mst, day, jo):
    full = fixture("decree_article_readings.json")["full"]
    direct = {"법령": {"기본정보": {}}}
    reader = source.RecordedSource(handler=lambda path, q: direct if "&JO=" in q else full)
    with source.use(source=reader), memo.request_scope():
        text._eflaw(MST, DAY)
        assert text._article_for_reading(mst, day, jo) == direct
        assert reader.calls[-1] == (PATH, f"target=eflaw&MST={mst}&efYd={day}&JO={jo}")


PARENT = "예시법"
CHILD = "예시법 시행령"


def search_source(*, issue="", ordered=False):
    # 제명이 더 긴 관련법과 옛 띄어쓰기도 검색 순위에 포함된다.
    names = [CHILD + " 임시조치령", *([CHILD] * 99), "예시법시행령"]
    if ordered:
        names = [CHILD] * 100 + ["예시법시행령", CHILD + " 임시조치령"]
    direct = [{"법령명한글": name, "id": str(i), "법령일련번호": str(i), "시행일자": DAY, "법령ID": "1"}
              for i, name in enumerate(names, 1)]
    other = {"법령명한글": PARENT, "법령일련번호": "200", "시행일자": DAY}
    parent = [{**row, "id": str(i)} for i, row in enumerate([other, *direct], 1)]
    if issue == "first_page":
        parent[1]["공포번호"] = "9"
    if issue == "duplicate":
        parent[-1]["법령일련번호"] = parent[-2]["법령일련번호"]

    def fetch(path, query):
        q = parse_qs(query)
        page = int(q["page"][0])
        name = q.get("query", [""])[0]
        rows = parent if name == PARENT else direct
        total = len(rows)
        part = rows[(page - 1) * 100:page * 100]
        if issue == "short_parent" and name == PARENT and page == 2:
            part = part[:-1]
        if issue == "over_cap" and name == PARENT:
            total = 2001
        if issue == "child_count" and name == CHILD:
            total += 1
        return {"LawSearch": {"키워드": name, "section": "lawNm", "page": str(page),
                              "totalCnt": str(total), "law": part}}

    return source.RecordedSource(handler=fetch)


def test_partial_parent_search_fetches_child_tail_independently():
    with source.use(source=search_source(ordered=True)):
        expected = edition.versions(CHILD, by_identity=True)
    reader = search_source(ordered=True)
    with source.use(source=reader), memo.request_scope():
        assert [row["법령명한글"] for row in edition.versions(PARENT)] == [PARENT]
        assert edition.versions(CHILD) == expected
    queries = [parse_qs(query) for _, query in reader.calls]
    assert [(q["query"][0], q["page"][0]) for q in queries] == [(PARENT, "1"), (CHILD, "1"), (CHILD, "2")]


@pytest.mark.parametrize("by_identity", [False, True])
@pytest.mark.parametrize("issue", ["", "short_parent", "over_cap", "first_page", "duplicate"])
def test_subordinate_rows_match_independent_search(by_identity, issue):
    with source.use(source=search_source(issue=issue)):
        direct = edition.versions(CHILD, by_identity=by_identity)
    reader = search_source(issue=issue)
    with source.use(source=reader), memo.request_scope():
        edition.versions(PARENT)
        assert edition.versions(CHILD, by_identity=by_identity) == direct
        child_pages = [q["page"][0] for _, query in reader.calls
                       if (q := parse_qs(query))["query"] == [CHILD]]
        assert child_pages == (["1", "2"] if issue else ["1"])


@pytest.mark.parametrize("parent_finished", [False, True])
def test_parallel_search_uses_parent_pages_finished_at_dispatch(parent_finished):
    reader = search_source()
    with source.use(source=reader), memo.request_scope():
        if parent_finished:
            edition.versions(PARENT)
        with edition.concurrent_version_searches(PARENT):
            edition.versions(PARENT)
            with edition.concurrent_version_searches(CHILD):
                edition.versions(CHILD)
        child_pages = [q["page"][0] for _, query in reader.calls
                       if (q := parse_qs(query))["query"] == [CHILD]]
        assert child_pages == (["1"] if parent_finished else ["1", "2"])


def test_child_count_mismatch_keeps_complete_search_error():
    with source.use(source=search_source(issue="child_count")), memo.request_scope():
        edition.versions(PARENT)
        with pytest.raises(ValueError, match="페이지가 완전하지"):
            edition.versions(CHILD, by_identity=True)


@pytest.mark.parametrize("size", [2, 12, 13])
@pytest.mark.parametrize("links_fail", [False, True])
def test_delegation_reads_planned_document_once_and_keeps_link_errors(drf, links_fail, size):
    from korean_tax_mcp import server

    recorded = fixture("decree_article_readings.json")
    drf.statute("소득세법", "제12조", "제12조(비과세)", effective=DAY)
    drf.edition("소득세법 시행령", MST, DAY)
    drf.delegations["1"] = [
        {"조번호": "0012", "시행령조문": {"조번호": "0008", "조가지번호": "02"}},
        {"조번호": "0012", "시행령조문": {"조번호": "0009"}},
    ]
    full = recorded["full"]["법령"]
    extra = []
    for num in range(30, 30 + size - 2):
        label = f"제{num}조"
        extra.append(label)
        unit = article_unit(label, label + "(범위)")
        full["조문"]["조문단위"].append(unit)
        recorded[f"{num:04d}00"] = {"법령": {"조문": {"조문단위": unit}}}
        drf.delegations["1"].append({"조번호": "0012", "시행령조문": {"조번호": f"{num:04d}"}})
    drf.delegations["1"] += drf.delegations["1"][:1]
    drf.documents[MST] = OSError("연결 조회 실패") if links_fail else full
    drf.article_response = lambda mst, ef, jo: (recorded[jo] if mst == MST else {"법령": drf.documents[mst]})

    with memo.request_scope():
        result = server.law_article("소득세법", "제12조", as_of=DAY, with_delegation=True)
    assert [row["조"] for row in result["위임체계"]] == ["제12조", "제8조의2", "제9조", *extra]
    assert all(row["본문"].startswith(row["조"]) for row in result["위임체계"])
    requests = [parse_qs(q) for path, q in drf.calls if path == PATH and parse_qs(q).get("MST") == [MST]]
    if size >= 13 and links_fail:
        # 실패는 메모에 남기지 않는다. 본문 폴백 뒤 선택 항목인 연결은 독립적으로 재시도한다.
        assert sum("JO" not in q for q in requests) == 2
    else:
        assert sum("JO" not in q for q in requests) == 1
    if links_fail:
        assert result["연결"]["error"] == "연결 조회 실패"
    else:
        assert "하위" in result["연결"]
    if size < 13 or links_fail:
        assert {q["JO"][0] for q in requests if "JO" in q} == {"000802", "000900", *(edition.jo6(n) for n in extra)}
    else:
        # 8조의2는 같은 번호의 장·절 머리가 있어 JO를 확인하고, 나머지는 전문만 쓴다.
        assert [q["JO"][0] for q in requests if "JO" in q] == ["000802"]
        assert all("JO" not in q for q in requests if q.get("JO") != ["000802"])


@pytest.mark.parametrize("size", [12, 13])
def test_each_subordinate_edition_has_its_own_threshold_and_request(drf, budget_clock, size):
    from threading import Event
    from korean_tax_mcp import net

    drf.statute(PARENT, "제1조", "제1조(범위)", effective=DAY)
    drf.delegations["1"] = [
        {"조번호": "0001", "시행령조문": {"조번호": f"{n:04d}"}, "시행규칙조문": {"조번호": f"{n:04d}"}}
        for n in range(1, size + 1)
    ]
    ready = {"2": Event(), "3": Event()}
    for mst, name, day in (("2", CHILD, DAY), ("3", PARENT + " 시행규칙", "20241201")):
        drf.edition(name, mst, day)
        units = [article_unit(f"제{n}조", f"제{n}조({name})") for n in range(1, size + 1)]
        drf.document(mst, units, 법령키=mst, 기본정보={"시행일자": day, "법령명_한글": name})

    def full(mst, day):
        ready[mst].set()
        assert ready["3" if mst == "2" else "2"].wait(GUARD)
        return drf.documents[mst]

    drf.full_response = full
    with memo.request_scope(), net.budget(45):
        rows = links.tiers(PARENT, "제1조", DAY)
    for mst, name, day in (("2", CHILD, DAY), ("3", PARENT + " 시행규칙", "20241201")):
        assert [r["본문"] for r in rows if r["법령"] == name] == [f"제{n}조({name})" for n in range(1, size + 1)]
        queries = [q for _, q in drf.calls if f"MST={mst}&" in q]
        assert all(f"efYd={day}" in q for q in queries)
        assert sum("JO=" not in q for q in queries) == int(size >= 13)
        assert sum("JO=" in q for q in queries) == (size if size < 13 else 0)


@pytest.mark.parametrize(("metadata", "single_count"), [
    ({"시행일자": DAY}, 0),
    ({"시행일자": "20240101"}, 3),
    ({"시행일자": DAY, "법령ID": "999"}, 3),
], ids=["cached", "wrong-effective-date", "wrong-law-id"])
def test_delegation_reuses_only_the_cached_edition(drf, budget_clock, metadata, single_count):
    from korean_tax_mcp import law, net

    drf.statute(PARENT, "제1조", "제1조(범위)", effective=DAY)
    drf.edition(CHILD, MST, DAY, 법령ID="123")
    units = [article_unit(f"제{n}조", f"제{n}조(대상)") for n in range(1, 4)]
    drf.delegations["1"] = [{"조번호": "0001", "시행령조문": {"조번호": f"{n:04d}"}} for n in range(1, 4)]
    drf.document(MST, units, 법령키=MST, 기본정보={"법령ID": "123", **metadata})

    def single(mst, day, jo):
        if mst != MST:
            return {"법령": drf.documents[mst]}
        return {"법령": {"법령키": mst, "기본정보": {"시행일자": day, "법령ID": "123"},
                       "조문": {"조문단위": units[int(jo[:4]) - 1]}}}

    drf.article_response = single
    query = f"target=eflaw&MST={MST}&efYd={DAY}"

    def read(expected_singles):
        with memo.request_scope(), net.budget(2):
            rows = links.tiers(PARENT, "제1조", DAY)
        queries = sorted(q for _, q in drf.calls if q.startswith(query))
        assert queries == [f"{query}&JO={n:04d}00" for n in range(1, expected_singles + 1)]
        return rows

    direct = read(3)
    assert [r["본문"] for r in direct if r["법령"] == CHILD] == [u["조문내용"] for u in units]
    law.clear_caches()
    drf.calls.clear()
    with memo.request_scope():
        text._eflaw(MST, DAY)
    assert drf.calls == [(PATH, query)]
    drf.calls.clear()
    assert read(single_count) == direct


@pytest.mark.parametrize("failure", ["상한", "시간 초과", "비성공", "짧은 예산", "조문 누락", "시행일 불일치"])
def test_planned_document_falls_back_with_budget_for_the_rows(drf, budget_clock, monkeypatch, failure):
    from dataclasses import replace
    from threading import Event

    from korean_tax_mcp import law, net
    from korean_tax_mcp.lawcore import calls

    size = 13
    drf.statute(PARENT, "제1조", "제1조(범위)", effective=DAY)
    drf.edition(CHILD, "2", DAY)
    units = [article_unit(f"제{n}조", f"제{n}조(대상)") for n in range(1, size + 1)]
    drf.document("2", units[:-1], 법령키="2", 기본정보={"시행일자": DAY})
    drf.delegations["1"] = [{"조번호": "0001", "시행령조문": {"조번호": f"{n:04d}"}} for n in range(1, size + 1)]
    # 같은 조가 여러 행에 있어도 한 번만 센다.
    drf.delegations["1"] += drf.delegations["1"][:1]
    started, fallback = Event(), Event()

    def full(mst, day):
        started.set()
        if failure == "상한":
            raise calls.CallBudgetExceeded(1, 1)
        if failure == "시간 초과":
            assert fallback.wait(GUARD), "전문 전송이 끝나지 않아도 JO를 시작해야 한다"
        if failure == "비성공":
            return {**drf.documents[mst], "error": "실패"}
        if failure == "시행일 불일치":
            return {**drf.documents[mst], "기본정보": {"시행일자": "20240101"}}
        return drf.documents[mst]

    def single(mst, day, jo):
        if mst == "1":
            if failure != "짧은 예산":
                assert started.wait(GUARD)
            return {"법령": drf.documents[mst]}
        fallback.set()
        return {"법령": {"법령키": mst, "기본정보": {"시행일자": day},
                       "조문": {"조문단위": units[int(jo[:4]) - 1]}}}

    if failure == "시간 초과":
        timed = links.runtime.start_timed_job

        def expire_after_start(seconds, job):
            receive = timed(seconds, job)

            def expired():
                # 실제로 기다리지 않고, 전문 전송이 시작된 뒤 전문 몫의 시간이 다 지난 상태에서 결과를 받는다.
                assert started.wait(GUARD)
                budget_clock.sleep(seconds)
                return receive()

            return expired

        monkeypatch.setattr(links, "runtime", replace(links.runtime, start_timed_job=expire_after_start))
    drf.full_response, drf.article_response = full, single
    with memo.request_scope(), net.budget(2 if failure == "짧은 예산" else 45):
        result = links.tiers(PARENT, "제1조", DAY)
    assert started.is_set() == (failure != "짧은 예산")
    assert [r["본문"] for r in result] == ["제1조(범위)", *(u["조문내용"] for u in units)]
    requests = [q for _, q in drf.calls if "MST=2&" in q]
    assert sum("&JO=" not in q for q in requests) == int(failure != "짧은 예산")
    assert sum("&JO=" in q for q in requests) == (1 if failure == "조문 누락" else size)

    # 같은 입력을 단건만으로 다시 읽어 본문 외의 칸과 조문 순서도 비교한다.
    law.clear_caches()
    drf.calls.clear()
    with memo.request_scope(), net.budget(2):
        direct = links.tiers(PARENT, "제1조", DAY)
    assert sum("MST=2&" in q and "&JO=" in q for _, q in drf.calls) == size
    assert result == direct


@pytest.mark.parametrize("case", fixture("statute_article_readings.json"), ids=lambda case: case["mst"] + "-" + case["day"])
def test_other_recorded_editions_match_jo_and_metadata_readers(case):
    from korean_tax_mcp import practice_law

    full, single = case["full"], case["single"]
    info = full["법령"]["기본정보"]
    mst, day, jo = case["mst"], case["day"], case["jo"]
    name = info["법령명_한글"]
    label = f"제{int(jo[:4])}조"
    row = {"법령명한글": name, "시행일자": day, "법령일련번호": mst}

    def fetch(path, query):
        if path == "lawSearch.do":
            return {"LawSearch": {"law": [row]}}
        return single if "JO=" in query else full

    with source.use(source=source.RecordedSource(handler=fetch)):
        direct = text.article(name, label, day)
    reader = source.RecordedSource(handler=fetch)
    with source.use(source=reader), memo.request_scope():
        text._eflaw(mst, day)
        inferred = text._article_for_reading(mst, day, jo)["법령"]
        assert inferred["조문"] == single["법령"]["조문"]
        assert "별표편집여부" not in inferred["기본정보"]
        assert text.article(name, label, day) == direct
        assert not any("JO=" in query for _, query in reader.calls)
        assert practice_law.edition_metadata(row, label)["별표편집여부"] == single["법령"]["기본정보"]["별표편집여부"]
        assert reader.calls[-1] == (PATH, f"target=eflaw&MST={mst}&efYd={day}&JO={jo}")


@pytest.mark.parametrize("heading_in_full", [True, False])
def test_history_uses_jo_when_only_one_source_contains_heading(heading_in_full):
    from korean_tax_mcp.lawcore import addenda

    # 한쪽에만 머리가 있는 쌍은 녹화에 없어 같은 번호의 절 머리를 합성한다.
    body = {"조문번호": "3", "조문가지번호": "02", "조문여부": "조문", "조문내용": "제3조의2 삭제"}
    heading = {**body, "조문내용": "제1절 범위", "조문여부": "전문"}
    rows = [{"법령명한글": PARENT, "시행일자": day, "법령일련번호": str(i)}
            for i, day in enumerate(("20240101", DAY), 1)]

    def fetch(path, query):
        if path == "lawSearch.do":
            return {"LawSearch": {"law": rows}}
        q = parse_qs(query)
        include = heading_in_full if "JO" not in q else q["MST"] == ["1"]
        return {"법령": {"법령키": "123", "기본정보": {"시행일자": q["efYd"][0]},
                       "조문": {"조문단위": [heading, body] if include else body}}}

    reader = source.RecordedSource(handler=fetch)
    with source.use(source=reader, clock=source.FixedClock(DAY)), memo.request_scope():
        for row in rows:
            text._eflaw(row["법령일련번호"], row["시행일자"])
        history = addenda.history(PARENT, "제3조의2")
        assert [r["이 조 변경"] for r in history["연혁"]] == ["기준", "바뀜"]
        assert sorted(q for _, q in reader.calls if "JO=" in q) == sorted(
            f"target=eflaw&MST={r['법령일련번호']}&efYd={r['시행일자']}&JO=000302" for r in rows)



def test_recorded_search_pages_keep_every_child_in_order():
    import hashlib
    import json
    from urllib.parse import quote

    def search_row(fields, rank):
        name, mst, day = fields
        return {"법령명한글": name, "법령일련번호": mst, "시행일자": day, "id": str(rank)}

    for parent, data in fixture("subordinate_search_order.json").items():
        parent_rows = [search_row((data["titles"][title], mst, day), i)
                       for i, (title, mst, day) in enumerate(data["parent"], 1)]

        def fetch(path, query):
            q = parse_qs(query)
            name, page = q["query"][0], int(q["page"][0])
            if name == parent:
                rows, total = parent_rows[(page - 1) * 100:page * 100], len(parent_rows)
            else:
                assert page == 1, "검증한 상위 검색이 있으면 하위 뒷쪽을 전송할 필요가 없다"
                child = data["children"][name]
                rows = [search_row(r, i) for i, r in enumerate(child["first"], 1)]
                total = child["total"]
            return {"LawSearch": {"section": "lawNm", "키워드": name, "page": str(page),
                                  "totalCnt": str(total), "law": rows}}

        with source.use(source=source.RecordedSource(handler=fetch)), memo.request_scope():
            edition.versions(parent, by_identity=True)  # 상위 검색 전체를 받은 경우의 재사용을 확인한다.
            for name, child in data["children"].items():
                pages = list(edition._version_pages("query=" + quote(name), require_complete=True, law=name))
                assert [r["id"] for page in pages for r in page] == [str(i + 1) for i in range(child["total"])]
                digests = []
                for page in pages:
                    identity = [[r["법령명한글"], r["법령일련번호"], r["시행일자"]] for r in page]
                    encoded = json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode()
                    digests.append(hashlib.sha256(encoded).hexdigest())
                assert digests == child["pages"]  # 별도 검색의 각 쪽에서 독립적으로 계산한 순서


def test_tiers_fetches_child_tail_while_parent_page_is_blocked():
    from threading import Event
    from korean_tax_mcp.lawcore import links

    child_tail, parent_timed_out = Event(), Event()
    base = search_source()

    def fetch(path, query):
        if path != "lawSearch.do":
            return {}
        q = parse_qs(query)
        if q["query"] == [PARENT] and q["page"] == ["2"]:
            if not child_tail.wait(GUARD):
                parent_timed_out.set()
        if q["query"] == [CHILD] and q["page"] == ["2"]:
            child_tail.set()
        return base.get(path, query)

    with source.use(source=source.RecordedSource(handler=fetch)), memo.request_scope():
        links.tiers(PARENT, "제1조", DAY)
        assert child_tail.is_set()
        assert not parent_timed_out.is_set()


@pytest.mark.parametrize("seconds", [1.5, 45])
def test_slow_optional_document_preserves_delegation_rows(drf, budget_clock, seconds):
    from threading import Event
    from korean_tax_mcp import law, net, server

    for name, mst in ((PARENT, "1"), (CHILD, "2")):
        drf.statute(name, "제1조", "제1조(범위)", mst=mst, effective=DAY)
    drf.article("2", "제2조", "제2조(대상)")
    drf.delegations["1"] = [
        {"조번호": "0001", "시행령조문": {"조번호": num}} for num in ("0001", "0002")
    ]
    expected = server.law_article(PARENT, "제1조", as_of=DAY, with_delegation=True)["위임체계"]
    law.clear_caches()
    articles_done = Event()
    direct = set()

    def single(mst, day, jo):
        if mst == "2":
            direct.add(jo)
            if direct == {"000100", "000200"}:
                articles_done.set()
        return {"법령": {"조문": {"조문단위": [drf.articles[mst, f"제{int(jo[:4])}조"]]}}}

    def full(mst, day):
        if mst == "2":
            if seconds < net.TIMEOUT:
                assert articles_done.is_set()
            assert articles_done.wait(GUARD)
            raise net.BudgetExceeded(seconds)
        return drf.documents[mst]

    drf.article_response, drf.full_response = single, full
    with net.budget(seconds), memo.request_scope():
        result = server.law_article(PARENT, "제1조", as_of=DAY, with_delegation=True)
    assert result["위임체계"] == expected
    assert "시간 예산" in result["연결"]["error"]
    assert "연결" in result["부분 결과"]


@pytest.mark.parametrize("event", ["20241231", "20250112", "20250201"])
@pytest.mark.parametrize("bodies", [
    list("abcdefghijklmnopqrstuvwx"),               # 양쪽 세 변경이 가까운 판에 있다.
    list("aaaabbbbccccdddddeeeeeef"),               # 변경이 드물어 비교 범위를 넓힌다.
    [None, ""] * 9 + ["앞", None, None, None, "뒤", None],  # 빈 본문과 읽지 못한 판을 구분한다.
])
def test_event_changes_match_full_history(drf, event, bodies):
    from korean_tax_mcp.lawcore import addenda

    editions = []
    for index, body in enumerate(bodies, 1):
        day = f"202501{index:02}"
        # 늦게 시행된 두 판은 사건 전 공포다. 첫 세 변경 밖에서도 판별해야 한다.
        published = "20241201" if index in (21, 23) else day
        editions.append({"법령일련번호": str(index), "시행일자": day, "공포일자": published})

    def single(mst, day, jo):
        body = bodies[int(mst) - 1]
        if body is None:
            raise KeyError("조문을 읽을 수 없음")
        return {"법령": {"조문내용": body}}

    def reported(changes):
        return ([v for v in changes if v["시행일자"] <= event][-3:],
                [v for v in changes if v["시행일자"] > event][:3],
                [v for v in changes if v["공포일자"] <= event < v["시행일자"]])

    drf.article_response = single
    expected = [v for v, state in zip(editions, addenda.body_changes(bodies)) if state == "바뀜"]
    assert reported(addenda._event_changes(editions, "000100", event)) == reported(expected)
    if event == "20250112" and len(set(bodies)) == len(bodies):
        assert len(drf.calls) < len(editions)


@pytest.mark.parametrize("metadata", [{"시행일자": DAY}, {"시행일자": "20240101"}, "잘못된 기본정보"])
def test_primary_uses_matching_document_for_body_and_addenda(drf, metadata):
    from korean_tax_mcp import server

    name, label = PARENT, "제1조"
    drf.statute(name, label, label + "(직접 조회)", effective=DAY)
    unit = article_unit(label, label + "(직접 조회)")
    heading = {**unit, "조문여부": "전문", "조문내용": "제1장 총칙"}
    drf.document("1", [heading, unit], 법령키="1", 기본정보=metadata)
    drf.article_response = lambda mst, day, jo: {"법령": {"조문": {"조문단위": unit}}}
    with memo.request_scope():
        result = server.law_article(name, label, as_of=DAY, with_addenda=True, with_delegation=True)
    assert result["위임체계"][0]["본문"] == unit["조문내용"]
    direct = [query for path, query in drf.calls if path == PATH and "&JO=" in query]
    assert bool(direct) == (metadata != {"시행일자": DAY})


def test_primary_document_timeout_reuses_received_response(budget_clock, monkeypatch):
    from korean_tax_mcp import net
    from korean_tax_mcp.lawcore import links

    name, label = "소득세법 시행령", "제8조의2"
    row = {"법령명한글": name, "법령일련번호": MST, "시행일자": DAY}
    responses = fixture("decree_article_readings.json")
    def fetch(path, query):
        if path == "lawSearch.do":
            return {"LawSearch": {"law": row}}
        return responses[parse_qs(query).get("JO", ["full"])[0]]

    with source.use(source=source.RecordedSource(handler=fetch)):
        expected = text.article(name, label, DAY, edition=row)
    assert expected["확인 범위"] == f"{label} 본문"

    def timed_out(mst, day):
        raise TimeoutError("전문 대기 시간 초과")

    reader = source.RecordedSource(handler=fetch)
    with source.use(source=reader), memo.request_scope(), net.budget(45):
        text._eflaw(MST, DAY)  # 같은 호출의 다른 작업에서 이미 전문을 받았다.
        monkeypatch.setattr(links, "_eflaw", timed_out)
        assert links._primary_from_document(name, label, DAY, row) == expected
    assert [query for path, query in reader.calls if path == PATH] == [f"target=eflaw&MST={MST}&efYd={DAY}"]
