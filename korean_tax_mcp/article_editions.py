"""보관한 조문과 법령별 시행일로 기준일의 원문 근거를 고른다."""
from bisect import bisect_right

MATCH_METHOD = "이분 탐색: 앞뒤 받은 판의 문언이 같아 사이 판도 같다고 봄"


def edition_source(archive, article, location, day, direct_method):
    data = archive["조문"][article]
    editions = archive["법령별 시행일"][article.rsplit(" ", 1)[0]]
    effective = editions[bisect_right(editions, day) - 1]
    records = data["시행본"]
    index = bisect_right(records, day, key=lambda r: r["시행일"])
    previous = records[index - 1] if index else None
    following = records[index] if index < len(records) else None
    ref = previous or following
    wording = ref["문언"]
    row = {"근거": article + (location if wording else ""), "기준 날짜": day, "적용 시행본": None,
           "원문 위치": ref["원문 위치"], "원문 발췌": list(data["문언"][wording]) if wording else []}
    direct = ref["시행일"] == effective
    if direct or (previous and following and previous["다음 판과 같은 문언"]):
        row.update({"적용 시행본": effective, "같은 문언 판": ref["시행일"],
                    "확인 방법": direct_method if direct else MATCH_METHOD})
        if wording is None:
            row["조문 상태"] = "조문 없음"
        return row
    bounds = []
    for label, record in (("앞 원문", previous), ("뒤 원문", following)):
        bounds.append(f"{label}(시행일 {record['시행일']}, 조회 기준일 {record['확인일']})" if record else f"{label} 없음")
    note = f"{day} 시행본 미확인. " + ", ".join(bounds) + "."
    row.update({"대조 시행본": ref["시행일"], "대조 범위": note})
    return row
