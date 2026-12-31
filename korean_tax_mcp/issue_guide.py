"""이 도구가 지원하지 않는 답에 이슈 쓰는 곳을 알리는 고정 안내. 사용자가 넣은 값이나 오류 내용은 섞지 않는다."""
from typing import Any

GUIDES = {
    "ko": ("알릴 곳", "이 도구가 지원하지 않는 경우입니다. 필요한 기능이면 여기에 알려 주세요: "
                   "https://github.com/UpstageAI/korean-tax-mcp/issues/new/choose (개인정보·API 키는 넣지 마세요)"),
    "en": ("report_to", "Not supported by this tool. If you need it, tell us here: "
                        "https://github.com/UpstageAI/korean-tax-mcp/issues/new/choose (do not include personal data or API keys)"),
}

# ntis._citation_collection은 조회 상한에도 '범위 밖'을 쓴다. 지원하지 않는 경우가 아니므로 글로 가려낸다.
# 오류 글에는 사용자가 넣은 법령명도 들어가므로 전체가 같을 때만 가린다. errors.err는 앞에 예외 이름을 붙인다.
_SEARCH_LIMIT = {"검색 결과가 조회 상한을 넘음", "ValueError: 검색 결과가 조회 상한을 넘음"}
# 고시본·발간본 자체가 없으면 두 도구가 '기준'에 '없음'을 적는다. 검색어를 바꿔도 결과가 없다.
_EDITION_TOOLS = {"basic_rules", "execution_standards"}


def with_guide(result: dict[str, Any], lang: str) -> dict[str, Any]:
    key, text = GUIDES["en" if lang == "en" else "ko"]
    return {**result, key: text}


def guide_unsupported(name: str, result: Any) -> Any:
    """맨 바깥 답이 '범위 밖'이거나 자료의 판이 없을 때만 안내를 더한 사본을, 아니면 받은 값을 그대로 돌려준다."""
    if not isinstance(result, dict):
        return result
    for lang, kind_key, edition_key in (("ko", "오류 종류", "기준"), ("en", "error_kind", "edition")):
        if "error" in result:
            unsupported = result.get(kind_key) == "범위 밖" and str(result["error"]) not in _SEARCH_LIMIT
        else:
            unsupported = name in _EDITION_TOOLS and result.get(edition_key) == "없음"
        if unsupported:
            return with_guide(result, lang)
    return result
