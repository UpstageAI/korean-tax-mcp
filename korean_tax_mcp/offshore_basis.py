"""행위일별 대조 조문. 배포본에는 보관 원문에서 필요한 항·호와 부칙만 담는다."""
import json
from copy import deepcopy
from datetime import date
from functools import lru_cache
from pathlib import Path

FIELD = "판정 근거(행위시점)"
NUMBER_NOTE = "적용 시행본은 보관 원문이 기준 날짜를 덮을 때 표시한다. 비어 있으면 발췌한 판은 대조 범위에서 확인한다. 기존 제척기간·가산세 안내의 조문 번호는 현행 기준이다."
INTERNATIONAL = ("거래 당사자 어느 한쪽 또는 양쪽이 비거주자·외국법인(그 국내사업장 제외)인지와 "
                 "자산의 매매·임대차, 용역 제공, 금전 대출·차용 등 거래 내용을 확인")
FOREIGN_ASSETS = "거래 당사자 양쪽이 거주자(내국법인과 외국법인의 국내사업장 포함)인 국외 자산 매매·임대차 또는 국외 제공 용역 관련 거래"
OFFSHORE = "국제거래 또는 거주자 사이의 국외자산·용역 거래인지 확인"
FRAUD = "조세범 처벌법 제3조제6항의 각 호 중 하나와 조세의 부과·징수를 불가능하게 하거나 현저히 곤란하게 하는 적극적 행위인지 함께 확인"
AMOUNT = "신고 대상 계좌의 신고할 금액에서 실제 신고한 금액을 뺀 금액(원). 신고 의무는 매월 말일 중 어느 하루의 계좌 잔액 합계와 기준금액을 비교"


@lru_cache(maxsize=1)
def _sources():
    return json.loads((Path(__file__).with_name("data") / "offshore_basis.json").read_text(encoding="utf-8"))


def _offshore_kind(scope=""):
    return {"값": ["국제거래", "국외자산·용역"],
            "요건": {"국제거래": INTERNATIONAL, "국외자산·용역": FOREIGN_ASSETS + scope}}


def _row(article, day, basis_date, question, inputs, addenda=()):
    sources = _sources()
    editions = sources["조문"][article]
    on = day.isoformat()
    reference = next((start for start, record in editions.items() if start <= on <= record["확인일"]), None)
    edition = reference if "2016-01-01" <= on <= "2027-12-31" else None
    comparison = {}
    if reference is None:
        previous = max((start for start in editions if editions[start]["확인일"] < on),
                       key=lambda start: editions[start]["확인일"], default=None)
        following = min((start for start in editions if start > on), default=None)
        reference = previous or following
        bounds = []
        for label, start in (("앞 원문", previous), ("뒤 원문", following)):
            bounds.append(f"{label}(시행일 {start}, 조회 기준일 {editions[start]['확인일']})" if start else f"{label} 없음")
        origin = "앞 원문" if previous else "뒤 원문"
        comparison["대조 시행본"] = reference
        comparison["대조 범위"] = f"{on} 시행본 미확인. {', '.join(bounds)}. 조문 위치와 발췌는 {origin}에서 가져왔다."
        if on > "2027-12-31":
            comparison["대조 범위"] += " 2027-12-31 뒤 개정은 확인하지 않았다."
    elif edition is None:
        comparison["대조 시행본"] = reference
        comparison["대조 범위"] = (f"{on}은 연도별 대조 범위(2016-01-01~2027-12-31) 밖이다. "
                               f"조문 위치와 발췌는 시행일 {reference}, 조회 기준일 {editions[reference]['확인일']} 원문에서 가져왔다.")
    # 같은 위치와 발췌를 쓰는 판은 최초 인용판을 가리킨다. 적용 기간은 각 판의 기록을 따른다.
    source = editions[editions[reference].get("인용판", reference)]
    return {
        "근거": source["위치"].rsplit(" ", 1)[0],
        "무엇을 가르는가": question,
        "기준 날짜": basis_date,
        "적용 시행본": edition,
        "그 판의 조문 위치": source["위치"],
        "원문 발췌": list(source["발췌"]),
        "적용 부칙": [deepcopy(sources["부칙"][key]) for key in addenda],
        "계산 MCP 입력": inputs,
        **comparison,
    }


def _attach_definition(row, day, basis_date, before, date_input):
    if before:
        row["국제거래 정의"] = _row("제2조", day, basis_date, "거래 당사자와 국제거래의 범위", {
            "offshore_kind": deepcopy(row["계산 MCP 입력"]["offshore_kind"]),
            date_input: row["계산 MCP 입력"][date_input],
        })


def _penalties(day, basis_date):
    before = day < date(2020, 1, 1)
    inputs = {
        "fraud": FRAUD,
        "offshore": OFFSHORE + (". 2020-01-01 전 거래분의 60%는 국제거래에서 발생한 부정행위에 한정" if before else ". 2020-01-01 이후 거래분의 60%는 역외거래에서 발생한 부정행위에 적용"),
        "offshore_kind": _offshore_kind(". 2020-01-01 전 거래분의 60% 문언은 국제거래에 한정" if before else ""),
        "traded_on": "해당 거래를 한 날. 2020-01-01 이후 거래분부터 역외거래 문언 적용",
    }
    adds = ("12848-10", "16841-7") if before else ("16841-7",)
    rows = [_row(article, day, basis_date, question, deepcopy(inputs), adds)
            for article, question in (("제47조의2", "부정 무신고 가산세의 40%·60% 요건"),
                                       ("제47조의3", "부정 과소신고 가산세의 40%·60% 요건과 나머지 과소신고분"))]
    for row in rows:
        _attach_definition(row, day, basis_date, before, "traded_on")
    return rows


def _account_evidence(year_end, has_account):
    year = year_end.year
    old = year <= 2020
    holding = f"보유 연도 {year}년 (연도 말 {year_end})"
    addenda = ()
    if year < 2019:
        addenda = ("17651-26-27",)
    elif year in (2020, 2021):
        addenda = ("17651-2",)
    elif year >= 2022 and has_account:
        addenda = ("17651-15",)
    duty = _row("제34조" if old else "제53조", year_end, holding, "계좌 신고의무자·합산 잔액·신고 기간", {
        "unreported_account_amount": AMOUNT,
        "account_filing_due": "보유 연도 다음 해 6월 30일. 실제 신고기한은 휴일 등 기한 특례 확인",
    }, addenda)
    amount = _row("제49조" if old else "제92조", year_end, holding, "해외금융계좌 신고 기준금액", {
        "unreported_account_amount": AMOUNT,
    }, ("28643-3",) if 2018 <= year <= 2020 else ())
    if year < 2018:
        amount["안내"] = "대조한 원문의 기준금액은 10억원. 2018년 보유분부터 5억원(대통령령 제28643호 부칙 제3조)."
    return [duty, amount]


def evidence(year: int, accrued: date | None, traded: date | None, *, has_account: bool = False) -> list[dict]:
    year_end = date(year, 12, 31)
    day = accrued or year_end
    basis_date = f"성립일 {day}" + ("" if accrued else " (미입력. 역년 과세기간의 끝 날로 가정)")
    before = day < date(2019, 1, 1)
    limits = _row("제26조의2", day, basis_date, "일반·무신고·부정행위의 부과제척기간과 거래 요건", {
        "offshore": OFFSHORE + (". 2019-01-01 전 성립분의 15년은 국제거래에서 발생한 부정행위에 한정" if before else ""),
        "offshore_kind": _offshore_kind(". 2019-01-01 전 성립분의 15년 문언은 국제거래에 한정" if before else ""),
        "accrued_on": "해당 국세의 납세의무가 성립한 날. 2019-01-01 전 성립분은 종전 규정",
    }, ("12848-4", "16097-10") if before else ("16097-10",))
    if limits["적용 시행본"] == "2018-04-01":
        limits["같은 문언 판"] = "2018-01-01"
    limits["안내"] = NUMBER_NOTE
    _attach_definition(limits, day, basis_date, before, "accrued_on")
    rows = [limits,
            _row("제12조의2", day, basis_date, "국세기본법이 위임한 부정행위의 범위", {"fraud": FRAUD}),
            _row("제3조", day, basis_date, "적극적 행위 요건과 일곱 가지 행위 유형", {"fraud": FRAUD})]

    if traded is None and year in (2019, 2020):
        for boundary, period in ((date(2019, 12, 31), "2019-12-31까지"), (date(2020, 1, 1), "2020-01-01부터")):
            rows.extend(_penalties(boundary, f"거래일 미입력. {period} 거래인 경우 (경계일 {boundary} 기준)"))
    else:
        trade_date = f"거래일 {traded}" if traded else f"거래일 미입력. {year}년 거래로 보고 {year_end} 기준"
        rows.extend(_penalties(traded or year_end, trade_date))

    rows.extend(_account_evidence(year_end, has_account))
    return rows
