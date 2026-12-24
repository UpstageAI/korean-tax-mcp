"""확인 기준일 뒤의 기준일을 법령 연혁으로 다시 확인한다.

내장 절차 규칙은 손으로 원문을 대조한 날(확인 기준일)까지만 답한다. 그 뒤 기준일은
법제처 연혁에 새 시행본이 없을 때에만 같은 규칙을 그대로 적용한다.
"""

import re
from datetime import date, datetime

from . import law

_DAY = re.compile(r"[0-9]{8}")
# 확인 기준일 뒤에 공포됐지만 부칙 시행일을 원문으로 대조한 개정 — {법령: {공포번호: 가장 이른 시행일}}.
# 가장 이른 시행일 전의 기준일에는 시행 중인 조문이 바뀌지 않으므로 막지 않는다.
# 국세기본법 법률 제22143호(2026-12-22 공포) 부칙 제1조: "이 법은 2027년 1월 1일부터 시행한다."(단서의 개정규정은 그 뒤 시행)
REVIEWED_SCHEDULED = {"국세기본법": {"22143": "20270101"}}


def recheck(laws: tuple[str, ...], verified: date, as_of: date) -> dict | None:
    """확인 기준일 뒤 as_of까지 laws에 새로 시행되거나 공포된 시행본이 없으면 재확인 기록을, 아니면 None을 돌려준다.

    앞날은 아직 공포되지 않은 개정을 알 수 없어 오늘(한국 날짜)까지만 넓힌다.
    키가 없거나 조회에 실패하면 넓히지 않는다.
    """
    today = datetime.strptime(law.today(), "%Y%m%d").date()
    if not verified < as_of <= today:
        return None
    lower, upper = verified.strftime("%Y%m%d"), as_of.strftime("%Y%m%d")
    editions, scheduled = [], []
    try:
        for name in laws:
            reviewed = REVIEWED_SCHEDULED.get(name, {})
            rows = law._versions(name)
            if not rows:
                return None
            for row in rows:
                effective = str(row.get("시행일자") or "")
                promulgated = str(row.get("공포일자") or "")
                if not (_DAY.fullmatch(effective) and _DAY.fullmatch(promulgated)):
                    return None
                first_effective = reviewed.get(str(row.get("공포번호") or "").lstrip("0"))
                if first_effective and first_effective <= effective and upper < first_effective:
                    note = {"법령": name, "공포번호": str(row["공포번호"]).lstrip("0"), "공포일": _iso(promulgated),
                            "시행일": _iso(first_effective)}
                    if note not in scheduled:
                        scheduled.append(note)
                    continue
                # 확인 기준일 뒤에 공포된 개정은 시행 전이어도 부칙·경과조치를 대조하지 않았으므로 넓히지 않는다.
                if promulgated > lower or lower < effective <= upper:
                    return None
            current = law.version_row(name, upper)
            if not current:
                return None
            editions.append({"법령": name, "시행일": _iso(str(current["시행일자"]))})
    except Exception:
        return None
    record = {
        "확인 시작일": verified.isoformat(), "확인 끝일": as_of.isoformat(),
        "확인한 날": today.isoformat(),
        "내용": f"{verified.isoformat()} 뒤 {as_of.isoformat()}까지 새로 시행된 시행본이 없음을 법제처 연혁으로 확인",
        "기준일 시행본": editions,
    }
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
