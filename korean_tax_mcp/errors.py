"""도구가 오류를 돌려주는 틀."""
from . import _mask_oc, net


def err(e):
    # 연결 실패·시간 예산 초과는 무엇이 안 됐고 다음에 무엇을 할지 적은 안내문 그대로(원시 URLError 대신)
    if isinstance(e, (net.Unreachable, net.BudgetExceeded)): return {"error": _mask_oc(str(e))}
    return {"error": f"{type(e).__name__}: {_mask_oc(str(e))}"}
