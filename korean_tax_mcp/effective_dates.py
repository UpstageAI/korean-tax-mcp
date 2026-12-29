"""날짜별 적용값과 근거. 시작일은 포함하고 끝일은 포함하지 않는다."""
from dataclasses import dataclass
from datetime import date
from typing import Generic, Sequence, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class EffectiveRow(Generic[T]):
    start: date
    end: date | None
    value: T
    article: str
    date_basis: str
    addendum: str = ""


def row_on(day: date, table: Sequence[EffectiveRow[T]]) -> EffectiveRow[T]:
    """해당 날짜를 포함하는 행을 돌려준다. 표 범위 밖에는 적용값이 없다."""
    for row in table:
        if row.start <= day and (row.end is None or day < row.end):
            return row
    raise ValueError(f"적용할 행이 없는 날짜: {day}")
