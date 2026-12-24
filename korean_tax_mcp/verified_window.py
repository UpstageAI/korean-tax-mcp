"""확인 기준일 뒤의 기준일을 법령 연혁으로 다시 확인한다.

내장 절차 규칙은 손으로 원문을 대조한 날(확인 기준일)까지만 답한다. 그 뒤 기준일은
법제처 연혁에 새 시행본이 없을 때에만 같은 규칙을 그대로 적용한다.
"""

from datetime import date, datetime

from . import law


def recheck(laws: tuple[str, ...], verified: date, as_of: date) -> dict | None:
    """확인 기준일 뒤 as_of까지 laws에 새 시행본이 없으면 재확인 기록을, 아니면 None을 돌려준다.

    앞날은 아직 공포되지 않은 개정을 알 수 없어 오늘(한국 날짜)까지만 넓힌다.
    키가 없거나 조회에 실패하면 넓히지 않는다.
    """
    today = datetime.strptime(law.today(), "%Y%m%d").date()
    if not verified < as_of <= today:
        return None
    lower, upper = verified.strftime("%Y%m%d"), as_of.strftime("%Y%m%d")
    editions = []
    try:
        for name in laws:
            rows = law._versions(name)
            if not rows:
                return None
            for row in rows:
                effective = str(row.get("시행일자") or "")
                promulgated = str(row.get("공포일자") or "")
                if not effective:
                    return None
                if effective <= upper and (effective > lower or promulgated > lower):
                    return None
            current = law.version_row(name, upper)
            if not current:
                return None
            effective = str(current["시행일자"])
            editions.append({"법령": name, "시행일": f"{effective[:4]}-{effective[4:6]}-{effective[6:]}"})
    except Exception:
        return None
    return {
        "확인한 날": today.isoformat(),
        "내용": f"{verified.isoformat()} 뒤 {as_of.isoformat()}까지 새 시행본이 없음을 법제처 연혁으로 확인",
        "기준일 시행본": editions,
    }
