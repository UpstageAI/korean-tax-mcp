import hashlib
import json
from datetime import date
from importlib.resources import files

from korean_tax_mcp import periods


HOLIDAY_TABLE = files("korean_tax_mcp").joinpath("data").joinpath("kr_holidays.json")
CANON_SHA256 = "72767d3b22f9f6fd0cc5a3f8053984e5b35ada226ec9ced2f187cb5d16137931"


def test_holiday_table_matches_canon_sha256():
    assert hashlib.sha256(HOLIDAY_TABLE.read_bytes()).hexdigest() == CANON_SHA256, (
        "공휴일 표를 변경할 때는 계산 MCP의 같은 파일도 함께 고치고 "
        "두 저장소의 CANON_SHA256을 바꾸세요."
    )


def test_holiday_table_has_required_headers():
    table = json.loads(HOLIDAY_TABLE.read_bytes())
    assert {"설명", "범위", "작성 기준일"} <= table.keys()


def test_periods_uses_holiday_table_dates():
    table = json.loads(HOLIDAY_TABLE.read_bytes())
    dates = {
        date.fromisoformat(holiday["날짜"])
        for year_rows in table["공휴일"].values()
        for holiday in year_rows
    }
    assert set(periods.KR_HOLIDAYS) == dates
