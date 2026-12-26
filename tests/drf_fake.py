"""오프라인 시험용 DRF 응답. 검색, 조 하나, 전문은 실제 요청과 같은 경로로 구별한다."""
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl

from korean_tax_mcp.lawsource import RecordedSource


def fixture(name):
    return json.loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8"))


def article_unit(article, body, title=""):
    number, branch = re.fullmatch(r"제(\d+)조(?:의(\d+))?", article).groups()
    return {"조문여부": "조문", "조문번호": number, "조문가지번호": branch or "00",
            "조문제목": title, "조문내용": body}


class FakeDrf(RecordedSource):
    def __init__(self, responses=None, *, handler=None, strict=True):
        super().__init__(responses, handler=self._dispatch, strict=strict)
        self.fallback = handler
        self.editions = {}
        self.documents = {}
        self.articles = {}
        self.delegations = {}
        self.english_editions = {}
        self.english_articles = {}
        self.targets = {}
        self.search_rows = None
        self.article_response = None
        self.full_response = None

    def history(self, rows):
        from korean_tax_mcp import law

        self.search_rows = rows
        law.clear_caches()

    def edition(self, name, mst="1", effective="20200101", **metadata):
        self.editions.setdefault(name, []).append({
            "법령명한글": name, "법령일련번호": str(mst), "시행일자": effective, **metadata})

    def document(self, mst, units=(), **sections):
        self.documents[str(mst)] = {"조문": {"조문단위": list(units)}, **sections}

    def article(self, mst, number, body, title=""):
        self.articles[str(mst), number] = article_unit(number, body, title)

    def statute(self, name, number, body, *, mst="1", effective="20200101"):
        self.edition(name, mst, effective)
        self.article(mst, number, body)
        self.document(mst, [self.articles[str(mst), number]])

    def structured(self, name, passages, *, mst="1", effective="20200101"):
        """(조, 항, 호, 본문)으로 받은 줄을 DRF의 항·호 순서로 담는다."""
        self.edition(name, mst, effective)
        units = []
        for number, paragraph, item, text in passages:
            unit = article_unit(number, "")
            if item:
                unit["항"] = [{"항번호": paragraph, "호": [{"호번호": item, "호내용": text}]}]
            elif paragraph:
                unit["항"] = [{"항번호": paragraph, "항내용": text}]
            else:
                unit["조문내용"] = text
            units.append(unit)
        self.document(mst, units)

    def load_articles(self, records, effective=None):
        """조문 녹화 파일의 법령·날짜별로 연혁 행과 전문을 만든다."""
        editions = {}
        for key, row in records.items():
            name, number, day = key.split("|")
            day = effective or row.get("적용 시행일") or day
            if (name, day) not in editions:
                mst = str(len(editions) + 1)
                editions[name, day] = mst
                self.edition(name, mst, day, 현행연혁코드="현행")
                self.document(mst)
            mst = editions[name, day]
            # 제목과 항은 별도 내용 칸이다. 개정 표시 제거는 조 제목에만 적용된다.
            head, *lines = row["본문"].split("\n")
            unit = article_unit(number, head)
            unit["항"] = [{"항내용": line} for line in lines]
            self.documents[mst]["조문"]["조문단위"].append(unit)

    def recorded_target(self, target, search, service):
        self.targets["lawSearch.do", target] = search
        self.targets["lawService.do", target] = service

    def admrul(self):
        data = fixture("admrul_1110.json")
        self.recorded_target("admrul", data["search"], data["service"])

    def tribunal(self):
        data = fixture("tribunal_1110.json")
        self.recorded_target("ttSpecialDecc", data["검색"], data["상세"])

    def _dispatch(self, path, query):
        q = dict(parse_qsl(query, keep_blank_values=True))
        target = q.get("target")
        if (path, target) in self.targets:
            return self.targets[path, target]
        if path == "lawSearch.do" and target in ("eflaw", "elaw"):
            name = q.get("query", "")
            if target == "eflaw" and self.search_rows is not None:
                rows = [{"법령명한글": name, **row} for row in self.search_rows(name)]
            elif target == "eflaw" and name in self.editions:
                rows = self.editions[name]
            elif target == "elaw" and name in self.english_editions:
                rows = self.english_editions[name]
            elif self.fallback is not None:
                return self.fallback(path, query)
            else:
                rows = []
            start = (int(q.get("page", 1)) - 1) * int(q.get("display", 100))
            return {"LawSearch": {"law": rows[start:start + int(q.get("display", 100))],
                                  "totalCnt": str(len(rows))}}
        mst, jo = q.get("MST"), q.get("JO")
        if path == "lawService.do" and target == "thdCmp" and (mst in self.delegations or self.fallback is None):
            return {"LspttnThdCmpLawXService": {"위임조문삼단비교": {"법률조문": self.delegations.get(mst, [])}}}
        if path == "lawService.do" and target == "eflaw":
            if jo and self.article_response is not None:
                return self.article_response(mst, q["efYd"], jo)
            if not jo and self.full_response is not None:
                return {"법령": self.full_response(mst, q["efYd"])}
            if jo:
                number = f"제{int(jo[:4])}조" + (f"의{int(jo[4:])}" if int(jo[4:]) else "")
                if (mst, number) in self.articles:
                    return {"법령": {"조문": {"조문단위": [self.articles[mst, number]]}}}
            if mst in self.documents:
                doc = self.documents[mst]
                if isinstance(doc, Exception):
                    raise doc
                if jo:
                    units = [u for u in doc.get("조문", {}).get("조문단위", [])
                             if u.get("조문여부") == "조문" and
                             (str(u["조문번호"]).zfill(4) + str(u.get("조문가지번호") or 0).zfill(2)) == jo]
                    return {"법령": {"조문": {"조문단위": units}}}
                return {"법령": doc}
        if path == "lawService.do" and target == "elaw" and (mst, jo) in self.english_articles:
            return {"Law": {"JoSection": {"Jo": [{"joNo": jo[:4], "joBrNo": jo[4:],
                                                  "joYn": "Y", "joCts": self.english_articles[mst, jo]}]}}}
        if self.fallback is not None:
            return self.fallback(path, query)
        if self.strict:
            raise LookupError(f"기록 응답 없음: {self.key(path, query)}")
        return {}
