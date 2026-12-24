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


def recheck(laws: tuple[str, ...], verified: date, as_of: date, scope: str | None = None) -> dict | None:
    """확인 기준일 뒤 as_of까지 laws에 새로 시행되거나 공포된 시행본이 없으면 재확인 기록을, 아니면 None을 돌려준다.

    앞날은 아직 공포되지 않은 개정을 알 수 없어 오늘(한국 날짜)까지만 넓힌다.
    키가 없거나 조회에 실패하면 넓히지 않는다.
    scope: 부르는 도구("불복"·"세무조사"). 원문 대조를 마친 개정이 시행된 뒤에는 그 도구에 영향 없음이 적힌 경우에만 넓힌다.
    """
    today = datetime.strptime(law.today(), "%Y%m%d").date()
    if not verified < as_of <= today:
        return None
    lower, upper = verified.strftime("%Y%m%d"), as_of.strftime("%Y%m%d")
    editions, scheduled, applied = [], [], []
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
                    if not part or scope not in part["영향 없음"]:
                        return None
                    applied.append({
                        "법령": name, "공포번호": number, "공포일": _iso(promulgated), "시행일": _iso(effective),
                        "개정 조문": part["개정 조문"], "판단": "이 도구가 쓰는 조문은 개정되지 않았습니다.",
                        "원문 대조일": record["원문 대조일"],
                    })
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
