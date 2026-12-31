"""서버와 오프라인 시험이 읽는 환경변수. 정식 이름이 있으면 빈 값도 우선한다."""
import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Setting:
    aliases: tuple[str, ...]
    default: str
    description: str


SETTINGS = {
    "KOREAN_TAX_MCP_SOLAR_BASE_URL": Setting((), "https://api.upstage.ai/v1", "Solar API 기본 주소"),
    "KOREAN_TAX_MCP_SOLAR_KEY": Setting((), "", "내부 Solar 키. 비워 두면 UPSTAGE_API_KEY 사용"),
    "KOREAN_TAX_MCP_MODEL": Setting((), "solar-pro4", "Solar 모델 이름"),
    "KOREAN_TAX_MCP_SOLAR_VERIFY": Setting((), "1", "Solar TLS 인증서 검증"),
    "KOREAN_TAX_MCP_DOCS": Setting((), "", "검색할 로컬 PDF 폴더"),
    "KOREAN_TAX_MCP_CACHE": Setting((), str(Path.home() / ".cache" / "korean-tax-mcp"), "국세청 응답과 로컬 문서 색인 폴더"),
    "KOREAN_TAX_MCP_CACHE_TTL": Setting(("KTM_CACHE_TTL",), "86400", "캐시 수명(초). 옛 이름은 법령 캐시에만 적용"),
    "KOREAN_TAX_MCP_TODAY": Setting((), "", "오늘 날짜 고정(YYYYMMDD 또는 YYYY-MM-DD). 비워 두면 한국 표준시 오늘"),
    "KOREAN_TAX_MCP_TP_FACTS": Setting((), "1", "이전가격 검토에서 추출한 사실 재사용"),
    "KOREAN_TAX_MCP_HTTP_TOKEN": Setting(("KTM_HTTP_TOKEN",), "", "HTTP 접속 토큰"),
    "KOREAN_TAX_MCP_HTTP_HOSTS": Setting(("KTM_HTTP_HOSTS",), "", "HTTP 접속을 허용할 호스트 목록"),
    "KOREAN_TAX_MCP_HTTP_ORIGINS": Setting(("KTM_HTTP_ORIGINS",), "", "접속을 허용할 브라우저 출처 목록"),
    "KOREAN_TAX_MCP_WORK_DIR": Setting(("KTM_WORK_DIR",), "", "Word 문서 저장 폴더. 비워 두면 ~/korean-tax-mcp 사용"),
    "KOREAN_TAX_MCP_LAW_ARTICLE_BUDGET": Setting(("KTM_LAW_ARTICLE_BUDGET",), "45", "조문 조회의 전체 시간 예산(초)"),
    "KOREAN_TAX_MCP_RESP_MAX_CHARS": Setting(("KTM_RESP_MAX_CHARS",), "20000", "도구 응답의 글자 수 상한"),
    # KTCM_은 계산 서버(korean-tax-calc-mcp)의 약자다. 세법도 처음에는 이 이름을 썼고(#183) 새 이름으로 바꾸면서(#339)
    # 옛 이름으로 남겼다. 계산 서버가 지금도 같은 이름을 읽으므로 get_setting이 stderr에 새 이름을 알린다.
    "KOREAN_TAX_MCP_TOOL_GROUPS": Setting(("KTCM_TOOL_GROUPS",), "", "시작할 때 표시할 도구 묶음"),
    "KOREAN_TAX_MCP_TOOL_PROFILE": Setting(("KTCM_TOOL_PROFILE",), "default", "시작할 때 표시할 도구 목록"),
    "KOREAN_TAX_MCP_BLOCK_NET": Setting(("KTM_BLOCK_NET",), "0", "시험에서 HTTP 연결 차단"),
    "KOREAN_TAX_MCP_LIVE": Setting(("KTM_LIVE",), "0", "위임 연결 시험에서 실조회 허용"),
    "KOREAN_TAX_MCP_LIVE_LAW": Setting(("KTM_LIVE_LAW",), "0", "법령 대조 시험에서 실조회 허용"),
    "KOREAN_TAX_MCP_WRITE_SAMPLE_KEYS": Setting(("KTM_WRITE_SAMPLE_KEYS",), "0", "시험에서 결과 칸 목록 다시 쓰기"),
}


def get_setting(name: str, *, use_aliases: bool = True) -> str:
    setting = SETTINGS[name]
    names = (name, *setting.aliases) if use_aliases else (name,)
    for key in names:
        value = os.environ.get(key)
        if value is not None:
            if key.startswith("KTCM_") and value:
                # 값이 틀리면 바로 뒤에 시작 오류가 나온다. stdout은 stdio 규약이 쓰므로 stderr에만 적는다.
                print(f"korean-tax-mcp: 옛 환경변수 이름 {key}에서 값을 읽었습니다. 세법 서버의 새 이름은 {name}입니다. "
                      f"{key}는 계산 서버(korean-tax-calc-mcp)도 읽고 두 서버가 받는 값이 다르니, 세법 설정은 새 이름으로 따로 적으세요.",
                      file=sys.stderr)
            return value
    return setting.default
