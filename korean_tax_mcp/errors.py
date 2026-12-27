"""도구가 오류를 돌려주는 틀. 오류가 생긴 자리에서 원인을 정한다."""
import os
import sys
from json import JSONDecodeError
from typing import Any, Literal, get_args
from urllib.error import URLError

from . import _mask_oc, net
from .lawcore.runtime import NoKey

ErrorKind = Literal["입력", "조회 실패", "시간 초과", "범위 밖", "조회 상한"]
ERROR_KINDS = frozenset(get_args(ErrorKind))


def strict_error_kinds() -> bool:
    return os.environ.get("KOREAN_TAX_MCP_STRICT_ERROR_KIND") == "1"


def localize_error_kind(result: dict, lang: str) -> dict:
    """기존 응답을 직접 번역하는 도구에서 오류 종류와 안내의 칸 이름을 바꾼다."""
    if lang == "en" and "error" in result and "오류 종류" in result:
        result = result.copy()
        result["error_kind"] = result.pop("오류 종류")
        if "오류 안내" in result:
            result["error_hint"] = result.pop("오류 안내")
    return result


def failure(message: str, kind: ErrorKind, **details: Any) -> dict[str, Any]:
    result = {"error": message, "오류 종류": kind, **details}
    if kind == "조회 상한":
        result["오류 안내"] = "다시 시도해도 같음, 승인된 상한을 올려야 함"
    return result


def input_error(message: str, **details: Any) -> dict[str, Any]:
    return failure(message, "입력", **details)


def out_of_scope(message: str, **details: Any) -> dict[str, Any]:
    return failure(message, "범위 밖", **details)


def lookup_error(message: str, **details: Any) -> dict[str, Any]:
    return failure(message, "조회 실패", **details)


class ClassifiedValueError(ValueError):
    """ValueError의 기존 표시는 유지하면서 발생 지점의 원인을 전달한다."""

    def __init__(self, message: str, kind: ErrorKind):
        super().__init__(message)
        self.kind = kind


def exception_name(e: Exception) -> str:
    return "ValueError" if isinstance(e, ClassifiedValueError) else type(e).__name__


def exception_kind(e: Exception, value_kind: ErrorKind = "조회 실패") -> ErrorKind:
    if isinstance(e, net.CallBudgetExceeded):
        return "조회 상한"
    if isinstance(e, ClassifiedValueError):
        return e.kind
    if isinstance(e, (JSONDecodeError, UnicodeDecodeError)):
        return "조회 실패"
    if isinstance(e, ValueError):
        return value_kind
    if isinstance(e, URLError) and isinstance(e.reason, TimeoutError):
        return "시간 초과"
    if isinstance(e, (net.BudgetExceeded, TimeoutError)):
        return "시간 초과"
    if isinstance(e, net.Unreachable):
        return "시간 초과" if e.kind == "timeout" else "조회 실패"
    if isinstance(e, (OSError, NoKey)):
        return "조회 실패"
    if strict_error_kinds():
        print(f"알 수 없는 예외형 {type(e).__name__}을 조회 실패로 분류했습니다", file=sys.stderr)
    return "조회 실패"


def exception_error(e: Exception, value_kind: ErrorKind = "조회 실패") -> dict[str, Any]:
    return failure(_mask_oc(str(e)), exception_kind(e, value_kind))


def err(e: Exception) -> dict[str, Any]:
    message = _mask_oc(str(e))
    if not isinstance(e, net.INTERRUPTED):
        message = f"{exception_name(e)}: {message}"
    return failure(message, exception_kind(e))
