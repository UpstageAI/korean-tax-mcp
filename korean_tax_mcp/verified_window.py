"""확인 기준일 뒤의 기준일을 법령 연혁으로 다시 확인한다.

내장 절차 규칙은 손으로 원문을 대조한 날(확인 기준일)까지만 답한다. 그 뒤 기준일은
법제처 연혁에 새 시행본이 없을 때에만 같은 규칙을 그대로 적용한다.
"""

import re
from datetime import date, datetime

from . import law

_DAY = re.compile(r"[0-9]{8}")
# 확인 기준일 뒤에 공포됐지만 개정문·부칙을 원문으로 대조한 개정 — {법령: {공포번호: 대조 기록}}.
# "시행"의 열쇠는 부칙이 정한 시행일이다. 그 시행일의 개정 조문이 어느 도구(scope)의 규칙에도 닿지 않으면
# "영향 없음"에 그 도구를 적는다. 적히지 않은 도구와 적히지 않은 시행일은 지금처럼 막는다.
# 국세기본법 법률 제22143호(2026-12-22 공포) 부칙 제1조: "이 법은 2027년 1월 1일부터 시행한다. 다만, 제11조의 개정규정은
# 2027년 4월 1일부터 시행하고, … 제83조의2의 개정규정은 공포 후 6개월이 경과한 날부터 시행한다."
# 2026-12-24에 2026-10-02 시행본과 2027-01-01 시행본의 조문 전체를 조 단위로 견주어, 달라진 조가 아래 열 개뿐임을 확인했다.
# 불복 경로는 제4조·제5조·제12조·제55조·제56조·제61조·제66조·제68조·제81조의15를, 세무조사 절차는 제11조·제81조의7·
# 제81조의8·제81조의12를 쓴다. 세무조사 절차는 제11조 원문을 근거로 싣기 때문에 제11조가 바뀌는 2027-04-01부터는 넓히지 않는다.
REVIEWED = {"국세기본법": {"22143": {
    "공포일": "20261222", "원문 대조일": "2026-12-24",
    "시행": {
        "20270101": {
            "개정 조문": "제20조의2, 제21조, 제26조의2, 제47조의4, 제47조의5, 제48조, 제81조의18, 제84조, 제84조의2, 제85조의5",
            "영향 없음": ("불복", "세무조사"),
        },
        "20270401": {"개정 조문": "제11조(공시송달의 공고한 날·공고 방법)", "영향 없음": ("불복",)},
        "20270623": {"개정 조문": "제83조의2 신설(세무지원용역 제공 사업자에 대한 행정지도)", "영향 없음": ("불복",)},
    },
}}}


def _same_day(numbers: dict[str, str], day: str, part: dict, checked: str = "2026-12-24") -> dict:
    """한 시행일에 여러 공포번호가 함께 시행될 때 — 그 시행일의 통합 시행본을 통째로 견준 기록을 공포번호마다 건다."""
    return {number: {"공포일": promulgated, "원문 대조일": checked, "시행": {day: part}}
            for number, promulgated in numbers.items()}


# 판정 도구(기타·이자·연금·퇴직·사업소득)의 새해 대비 — 2026-12-24에 법제처 시행본 전문을 받아 조 단위로 견주었다.
# 소득세법: 2026-07-01 시행본과 2027-01-01 시행본. 법률 제22151호(2026-12-22 공포) 부칙 제1조 "이 법은 2027년 1월 1일부터 시행한다.
# 다만, … 제92조제2항제2호, 제95조, 제104조제1항제8호ㆍ제9호 및 제118조의8 단서의 개정규정: 2028년 1월 1일 … 법률 제17757호 …
# 제37조제5항ㆍ제6항, 제46조의3 … 개정규정: 2029년 1월 1일". 2028·2029 시행분은 대조하지 않아 그 시행일부터는 막는다.
# 도구가 쓰는 항·호까지 본 결과:
#  · 이자소득(제12조제1호, 제14조제3항제3호·제6호, 제16조, 제129조제1항제1호·제2항) — 바뀐 곳 없음.
#  · 연금소득(제12조제4호, 제14조제3항제9호, 제20조의3, 제21조제1항제21호, 제129조제1항제5호의2·제5호의3) — 바뀐 곳 없음.
#    제59조의3(연금계좌세액공제) 개정은 이 도구가 다루지 않는 부분이다.
#  · 퇴직소득(제12조제3호 다목·라목·바목·사목, 제14조제6항, 제22조, 제48조, 제55조, 제146조, 제147조) — 바뀐 곳 없음.
#    제12조제3호는 머목·처목(근로소득 출산·보육 급여, 임직원 할인)만 바뀌었다.
#  · 기타소득 — 제21조제1항제22호의3·제12조제5호차목 신설, 제14조제3항제8호가목·제37조제2항제2호 개정, 그리고
#    법률 제17757호 부칙 제1조·제5조 개정(가상자산 과세 2027-01-01 → 2029-01-01 이후 양도·대여분). 도구에 반영했다.
#  · 사업소득 — 제12조제2호나목(1주택 비과세 '거주자', 부칙 제2조제1항), 제25조제1항(소형주택 제외 기한 2029-12-31). 도구에 반영했다.
_INCOME_TAX_2027 = {
    "개정 조문": ("제12조, 제14조, 제17조, 제21조, 제25조, 제33조의2, 제37조, 제45조, 제50조, 제52조, 제57조의2, 제59조의2~제59조의4, 제94조, "
              "제97조의2, 제103조, 제104조, 제118조의9~제118조의18, 제121조, 제129조, 제155조의3, 제156조의9, 제174조의2, 제164조의4(신설), "
              "법률 제17757호 부칙 제1조·제5조·제20조·제22조(가상자산 과세 2029-01-01로 늦춤)"),
    "영향 없음": ("이자소득", "연금소득", "퇴직소득"),
    "반영": {
        "기타소득": ("가상자산소득 과세 시작을 2029-01-01 이후 양도·대여분으로 늦춘 부칙 개정을 반영했습니다. 2027-01-01 신설 제21조제1항제22호의3"
                 "(퇴직한 임원등의 할인 이익)은 금액·기간을 정할 시행령이 공포되지 않아 소득 항목에 넣지 않고 안내만 합니다."),
        "사업소득": ("간주임대료 소형주택 제외 기한 2029-12-31 연장(제25조제1항)과 1주택 주택임대 비과세의 '거주자' 한정"
                 "(제12조제2호나목, 2027-01-01 이후 발생 소득)을 반영했습니다."),
    },
}
# 소득세법 시행령: 2026-10-01 시행본 → 2026-12-03 시행본(대통령령 제36878호, 다른 법률 이름이 바뀐 데 따른 인용 정비) → 2027-01-01 시행본.
# 조문과 별표 11개를 견주었다. 다섯 도구가 쓰는 조(제8조의2·제9조~제9조의5·제18조~제21조·제24조~제26조·제40조~제43조·제45조·제50조·제51조·
# 제53조·제87조·제105조·제122조의2·제132조·제133조·제143조·제187조~제188조·제202조~제203조·제208조)와 별표 1·별표 3의2는 바뀌지 않았다.
# 제88조(가상자산 기타소득금액 계산)는 2027-01-01 시행으로 남아 있으나 법 부칙이 과세를 2029년으로 늦춰 적용할 소득이 없다.
_INCOME_DECREE_1203 = {
    "개정 조문": "제12조, 제155조, 제167조의3(다른 법률 이름 변경에 따른 인용 정비)",
    "영향 없음": ("기타소득", "이자소득", "연금소득", "퇴직소득", "사업소득"),
}
_INCOME_DECREE_2027 = {
    "개정 조문": ("제78조의3, 제88조, 제117조의2, 제167조의3, 제167조의4, 제167조의10, 제167조의11, 제178조의8~제178조의11, 제179조, 제183조, "
              "제189조의2, 제207조, 제216조의2, 제216조의4, 별표 3의3"),
    "영향 없음": ("기타소득", "이자소득", "연금소득", "퇴직소득"),
    "반영": {"사업소득": "별표 3의3 현금영수증 의무발행업종 추가(2027-01-01 이후 공급분, 대통령령 제36129호 부칙 제16조)를 연도표에 반영했습니다."},
}
REVIEWED["소득세법"] = _same_day(
    {"17757": "20201229", "19196": "20221231", "20615": "20241231", "21221": "20251223", "22151": "20261222"},
    "20270101", _INCOME_TAX_2027)
REVIEWED["소득세법 시행령"] = {
    **_same_day({"32516": "20220308", "33207": "20221231", "35121": "20241231", "35349": "20250228", "35947": "20251230",
                 "36129": "20260227"}, "20270101", _INCOME_DECREE_2027),
    **_same_day({"36878": "20261201"}, "20261203", _INCOME_DECREE_1203),
}
# 소득세법 시행규칙: 2027-01-01 시행본 전체는 견주지 않았다. 연금소득 도구가 쓰는 제11조의2(요양 인출 한도)가 2026-07-01 시행본과 같음만 확인했다.
REVIEWED["소득세법 시행규칙"] = _same_day(
    {"907": "20220318", "952": "20221231", "966": "20230320", "1098": "20241231", "22": "20260320"}, "20270101",
    {"개정 조문": "시행본 전체는 견주지 않음 — 제11조의2가 2026-07-01 시행본과 같음을 확인", "영향 없음": ("연금소득",)})




def recheck(laws: tuple[str, ...], verified: date, as_of: date, scope: str | None = None) -> dict | None:
    """확인 기준일 뒤 as_of까지 laws에 새로 시행되거나 공포된 시행본이 없으면 재확인 기록을, 아니면 None을 돌려준다.

    앞날은 아직 공포되지 않은 개정을 알 수 없어 오늘(한국 날짜)까지만 넓힌다.
    키가 없거나 조회에 실패하면 넓히지 않는다.
    scope: 부르는 도구("불복"·"세무조사"·"기타소득" 등). 원문 대조를 마친 개정이 시행된 뒤에는 그 도구에 영향 없음이 적혔거나
    그 개정을 도구 규칙에 반영했다고 적힌 경우에만 넓힌다.
    """
    today = datetime.strptime(law.today(), "%Y%m%d").date()
    if not verified < as_of <= today:
        return None
    lower, upper = verified.strftime("%Y%m%d"), as_of.strftime("%Y%m%d")
    editions, scheduled, applied, grouped = [], [], [], {}
    try:
        for name in laws:
            reviewed = REVIEWED.get(name, {})
            rows = law._versions(name)
            if not rows:
                return None
            upcoming = {}
            for row in rows:
                effective = str(row.get("시행일자") or "")
                promulgated = str(row.get("공포일자") or "")
                if not (_DAY.fullmatch(effective) and _DAY.fullmatch(promulgated)):
                    return None
                # 확인 기준일까지 이미 공포·시행된 시행본은 손으로 대조한 범위 안이다.
                if promulgated <= lower and effective <= lower:
                    continue
                number = str(row.get("공포번호") or "").lstrip("0")
                record = reviewed.get(number)
                if record and record["공포일"] == promulgated and min(record["시행"]) <= effective:
                    if effective > upper:
                        upcoming[number] = min(effective, upcoming.get(number, effective))
                        continue
                    part = record["시행"].get(effective)
                    reflected = (part or {}).get("반영", {})
                    if not part or (scope not in part["영향 없음"] and scope not in reflected):
                        return None
                    merged = grouped.get((name, effective, id(part)))
                    if merged:   # 같은 날 함께 시행된 개정은 통합 시행본 대조 한 건으로 묶는다
                        merged["공포번호"] += f", {number}"
                        merged["공포일"] += f", {_iso(promulgated)}"
                        continue
                    grouped[name, effective, id(part)] = entry = {
                        "법령": name, "공포번호": number, "공포일": _iso(promulgated), "시행일": _iso(effective),
                        "개정 조문": part["개정 조문"],
                        "판단": reflected.get(scope) or "이 도구가 쓰는 조문은 개정되지 않았습니다.",
                        "원문 대조일": record["원문 대조일"],
                    }
                    applied.append(entry)
                    continue
                # 확인 기준일 뒤에 공포된 개정은 시행 전이어도 부칙·경과조치를 대조하지 않았으므로 넓히지 않는다.
                if promulgated > lower or lower < effective <= upper:
                    return None
            for number, effective in sorted(upcoming.items()):
                scheduled.append({"법령": name, "공포번호": number, "공포일": _iso(reviewed[number]["공포일"]),
                                  "시행일": _iso(effective)})
            current = law.version_row(name, upper)
            if not current:
                return None
            editions.append({"법령": name, "시행일": _iso(str(current["시행일자"]))})
    except Exception:
        return None
    content = f"{verified.isoformat()} 뒤 {as_of.isoformat()}까지 새로 시행된 시행본이 없음을 법제처 연혁으로 확인"
    if applied:
        content = (f"{verified.isoformat()} 뒤 {as_of.isoformat()}까지 원문 대조를 마친 개정 말고는 "
                   "새로 시행되거나 공포된 개정이 없음을 법제처 연혁으로 확인")
    record = {
        "확인 시작일": verified.isoformat(), "확인 끝일": as_of.isoformat(),
        "확인한 날": today.isoformat(),
        "내용": content,
        "기준일 시행본": editions,
    }
    if applied:
        record["반영한 개정"] = applied
    if scheduled:
        record["시행 예정 개정"] = scheduled
        record["안내"] = "시행 예정 개정의 시행일부터는 그 시행본과 부칙을 다시 확인하세요."
    return record


def beyond(laws: tuple[str, ...], verified: date, limit: date, day: date, scope: str) -> tuple[dict | None, str | None]:
    """내장 규칙의 범위 끝(limit) 뒤 기준일 — (재확인 기록, 막힌 이유). 범위 안이면 (None, None).

    범위 끝을 날짜 상수로 늘리지 않는다. 그 뒤 기준일은 부를 때마다 연혁을 보고, 원문 대조를 마친 개정 말고 새 개정이 없을 때만 답한다.
    verified는 도구가 법령 전체를 대조한 날이다. 그 뒤 공포·시행된 개정을 대조해도 이 날짜는 옮기지 않고 REVIEWED에 개정별 기록을 넣는다 —
    날짜를 옮기면 그 사이의 다른 개정까지 본 것으로 넘어가기 때문이다.
    """
    if day <= limit:
        return None, None
    record = recheck(laws, verified, day, scope)
    if record:
        return record, None
    return None, (f"{limit.isoformat()} 뒤의 기준일은 오늘(한국 날짜)까지, 그리고 법제처 연혁에 원문 대조를 마친 개정 말고 새로 공포·시행된 개정이 "
                  f"없을 때만 답합니다 — {day.isoformat()}은 확인되지 않았습니다(앞날이거나, 대조하지 않은 개정이 있거나, LAW_OC가 없거나 조회 실패). "
                  "원문은 law_article(as_of=기준일)로 확인하세요.")


def _iso(day: str) -> str:
    return f"{day[:4]}-{day[4:6]}-{day[6:]}"


def span(rechecked: dict | None) -> tuple[date, date] | None:
    """재확인 기록 → (시작일, 끝일). 규칙 모듈은 이 구간이 자기 확인 기준일에서 이어질 때만 넓힌다."""
    if not rechecked:
        return None
    return date.fromisoformat(rechecked["확인 시작일"]), date.fromisoformat(rechecked["확인 끝일"])


def used(result: dict) -> bool:
    """재확인으로 답한 결과인지 — 여전히 막힌 결과에는 재확인 기록을 붙이지 않는다."""
    return result.get("상태") not in ("판단 불가", "미지원 시행본")
