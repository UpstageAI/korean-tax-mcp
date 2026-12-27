"""녹화 승인 전에 정상 경로의 최소 요청 횟수를 재는 작은 DRF·국세청 응답."""
import json
from urllib.parse import parse_qs, urlsplit

from drf_fake import FakeDrf, fixture

LAWS = ("소득세법", "법인세법", "법인세법 시행령", "조세특례제한법", "국세징수법")


def estimate_response():
    drf = FakeDrf(strict=False)
    # 연혁 페이지 한 장, 법령마다 시행본 하나. 전문·조·부칙을 모두 읽을 수 있게 한다.
    for index, name in enumerate(dict.fromkeys(
        law + suffix for law in LAWS for suffix in ("", " 시행령", " 시행규칙")
        if suffix == "" or not law.endswith("시행령")
    ), 1):
        mst = str(index)
        drf.edition(name, mst, "20200101", 공포번호="1", 공포일자="20191231")
        for number, title in (("제12조", "비과세소득"), ("제52조", "부당행위계산"),
                              ("제53조", "지급이자"), ("제136조", "기업업무추진비"), ("제41조", "체납")):
            drf.article(mst, number, f"{number}({title}) ① {title}의 범위는 대통령령으로 정한다.", title)
        drf.document(mst, [unit for (seq, _), unit in drf.articles.items() if seq == mst],
                     부칙={"부칙단위": [{"부칙공포번호": "1", "부칙공포일자": "20191231",
                                    "부칙내용": ["제1조(시행일) 제12조와 제136조는 공포한 날부터 시행한다."]}]})
    drf.tribunal()
    decision = fixture("tribunal_1116.json")
    title = decision["상세"]["SpecialDeccService"]["사건명"]
    for path, query, data in (
        ("lawService.do", "target=ttSpecialDecc&ID=2058951", decision["상세"]),
        ("lawSearch.do", "target=ttSpecialDecc&page=1&display=10&query=2023서9158", decision["검색_1건"]),
        ("lawSearch.do", f"target=ttSpecialDecc&page=1&display=30&query={title[:40]}", decision["검색_1건"]),
    ):
        drf.responses[drf.key(path, query)] = data
    treaties = fixture("royalty_treaties.json")
    statutes = [dict(ntstNm=name, ntstBscId=str(i)) for i, name in enumerate(LAWS, 1)]
    actions = {
        "ASISTZ001MR01": statutes,
        "ASISTD001MR03": {"bscExrDVOList": [{"rgtYr": "2025"}]},
        "ASISTD001MR02": {"bscExrDVOList": [{"lawClCd": "5"}]},
        "ASISTE001MR01": {"exeBaseDVOList": statutes},
        "ASISTE001MR02": {"exeBaseDVOList": [{"lawClCd": "5"}]},
        "ASISTC001MR01": {"txaTraDVOList": treaties["목록"]},
        "ASIQTB002PR01": {"dcmDVO": {"ntstDcmTtl": "지급이자", "ntstDcmCntn": "청구를 기각한다."}},
    }
    treaty_rows = {row["txaAgrmBscId"]: treaties["조문"][row["txaAgrmNtnNm"]] for row in treaties["목록"]}

    def respond(req, *, site, **options):
        if site == "law":
            url = urlsplit(req.full_url)
            data = drf.get(url.path.rsplit("/", 1)[-1], url.query)
        else:
            form = parse_qs(req.data.decode())
            action = form["actionId"][0]
            params = json.loads(form["paramData"][0])
            if action == "ASEISA001MR01":
                row = {"DOC_ID": "000000000000016897", "NTST_DCM_RGT_DT": "20240101",
                       "NTST_DCM_DSCM_CNTN": "대법원-2001-두-489", "TTL": "대손금", "FRML_NM": params["schVcb"]}
                result = {"searchResultVO": {"collectionList": [
                    {"collectionName": kind, "totalCount": 1, "resultList": [row]}
                    for kind in params["collection"].split(",")]}}
            elif action == "ASISTC002MR01":
                result = {"txaTraDVOList": treaty_rows[params["txaAgrmBscId"]]}
            else:
                result = actions[action]
            data = {"status": "SUCCESS", "data": {action: result}}
        return json.dumps(data, ensure_ascii=False).encode()

    return respond
