"""세법 조회에 사용할 전송·캐시·실행기와 세법 고유 안내."""
import os
import ssl
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial

from .errors import ErrorKind, exception_error, failure
from . import _mask_oc, net, scrub_oc
from .lawcore import calls, source
from .lawcore.runtime import NoKey, Profile, Runtime, configure
from .settings import get_setting

YEAR_ONLY_NOTES = {
    "부가가치세": "1기(1.1~6.30)는 date에 6월 30일 또는 사건일을 넣으세요. 간이과세자의 과세기간은 1년입니다.",
}

_DEFAULT_LAWS = (
    "국세기본법", "국세징수법", "소득세법", "법인세법", "부가가치세법",
    "상속세 및 증여세법", "조세특례제한법", "국제조세조정에 관한 법률",
    "국세기본법 시행령", "국세징수법 시행령", "소득세법 시행령", "법인세법 시행령",
    "부가가치세법 시행령", "상속세 및 증여세법 시행령", "조세특례제한법 시행령",
    "국제조세조정에 관한 법률 시행령",
)
_FIND_EXTRA_LAWS = {
    "시행규칙": ("소득세법 시행규칙", "법인세법 시행규칙", "부가가치세법 시행규칙"),
    "조세범|포탈|통고처분": ("조세범 처벌법", "조세범 처벌절차법"),
    "지방세|취득세|등록면허세|재산세": ("지방세법", "지방세기본법", "지방세특례제한법", "지방세징수법"),
    "종합부동산세|종부세": ("종합부동산세법", "종합부동산세법 시행령"),
    "개별소비세|개소세": ("개별소비세법", "개별소비세법 시행령"),
}
_FIND_CONCEPTS = {
    "세금을 미리 걷": "납부기한 전 징수",
    "세금을 돌려받": "국세환급금",
    "가족에게 싸게": "부당행위계산",
    "재산을 묶": "압류",
    "압류에 끼": "참가압류",
    "밀린 세금": "체납",
}


DRF = "https://www.law.go.kr/DRF"
CTX = ssl.create_default_context()
CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT


def law_result(result: dict, kind: ErrorKind) -> dict:
    """정본이 오류 사전만 돌려주는 호출에서, 그 호출의 실패 원인을 붙인다."""
    if "error" in result:
        return {**result, **failure(result["error"], kind)}
    return result


# 정본 4판은 조문·날짜 입력과 불완전한 시행본에 같은 ValueError를 쓴다.
_EDITION_RESPONSE_ERRORS = {
    "법령 연혁의 전체 범위를 확인할 수 없습니다",
    "법령 연혁 페이지가 완전하지 않습니다",
    "시행본 날짜 형식이 올바르지 않습니다",
    "부칙 원문과 선택한 시행본의 정보가 다릅니다.",
    "선택 판 부칙의 날짜 또는 번호를 확인할 수 없습니다.",
    "선택 판의 공포일 또는 개정 연혁을 확인할 수 없습니다.",
    "선택 판을 개정 연혁에서 확인할 수 없습니다.",
}


def law_value_error(error: ValueError) -> dict:
    kind: ErrorKind = "조회 실패" if str(error) in _EDITION_RESPONSE_ERRORS else "입력"
    return exception_error(error, kind)


def tier_error_kind(row: dict, partial: list[str]) -> ErrorKind:
    # 정본 4판은 위임 조회에서 예외를 문자열로 바꾼다. 중단된 단계만 이 호환 처리에 들어온다.
    stage = f"위임체계: {row['법령']} {row['조']}"
    message = row["error"]
    if f"{stage} ({message})" in partial and message.startswith("조회 상한 도달 ("):
        return "조회 상한"
    if stage in partial:
        if message.startswith("시간 예산(") or "제한 시간 안에 응답하지 않았습니다(" in message:
            return "시간 초과"
        return "조회 실패"
    return "조회 실패" if "적용 시행일" in row else "입력"


def _oc():
    oc = os.environ.get("LAW_OC", "").strip()
    if not oc:
        raise NoKey("법제처 OC 키가 없습니다 — https://open.law.go.kr 에서 무료 신청 후 환경변수 LAW_OC로 설정")
    return oc


_CACHE_TTL = int(get_setting("KOREAN_TAX_MCP_CACHE_TTL"))
_ttl_cache = partial(net.ttl_cache, ttl=_CACHE_TTL)
_pool: ContextVar[ThreadPoolExecutor] = ContextVar("law_job_pool")


@contextmanager
def _job_scope(workers):
    with ThreadPoolExecutor(workers) as pool:
        token = _pool.set(pool)
        try:
            yield
        finally:
            _pool.reset(token)


def _start_job(job):
    future = net.submit(_pool.get(), job)

    def wait():
        try:
            return future.result(), None
        except Exception as error:
            return None, error

    return wait


@calls.counts_own_attempts
def _open_request(req, **options):
    return net.request(req, **options)


_runtime = Runtime(
    open_request=_open_request,
    monotonic=lambda: net.time.monotonic(),
    sleep=lambda seconds: net.time.sleep(seconds),
    start_job=_start_job,
    job_scope=_job_scope,
    batch=lambda fn, items: net.batch(fn, items),
    max_concurrent=net.MAX_CONCURRENT,
    remaining=net.remaining,
    start_timed_job=net.start_timed_job,
    ttl_cache=_ttl_cache,
    interrupted=net.INTERRUPTED,
    request_errors=net.REQUEST_ERRORS,
    mask=_mask_oc,
    profile=Profile(
        default_laws=_DEFAULT_LAWS,
        date_rules={
            "양도소득세": ("사건일", "양도일"), "증여세": ("사건일", "증여일"),
            "상속세": ("사건일", "상속개시일"), "취득세": ("사건일", "취득일"),
            "원천징수": ("사건일", "지급일"), "소득세": ("과세기간 종료일", "과세기간 종료일"),
            "법인세": ("과세기간 종료일", "사업연도 종료일"),
            "부가가치세": ("과세기간 종료일", "과세기간 종료일"),
        },
        extra_laws=_FIND_EXTRA_LAWS,
        concepts=_FIND_CONCEPTS,
        application_pattern=r"(?:세법을\s*적용한다|실질\s*내용에\s*따라\s*적용한다|부터\s*적용한다|종전의\s*규정에\s*따른다)",
        addenda_guide=("개정 조문이 언제부터 적용되는지는 ① 이 조를 직접 언급한 적용례·경과조치 ② 없으면 일반 적용례(예: '시행일이 속하는 과세기간에 "
                       "발생하는 소득분부터') 순으로 본다. 소득세 납세의무는 과세기간이 끝나는 때 성립(국세기본법 제21조)하므로, 연중 개정이라도 일반 "
                       "적용례가 '과세기간' 기준이면 그해 전체에 적용된다."),
        event_guide=("① 사건 전 공포 부칙의 적용례가 사건을 덮는지(예: '…이후 취득한 분부터 적용') → ② 이 조를 언급한 적용례가 없으면 그 개정의 "
                     "일반 적용례(시행일이 속하는 과세기간 등) → ③ 사건 뒤 공포 부칙에 소급·특례 적용례나 '종전의 규정에 따른다'는 경과조치가 있는지. "
                     "소득세·법인세는 납세의무 성립(과세기간 종료, 국세기본법 제21조)이 기준인 경우가 많아 거래일과 과세기간 종료일이 다르면 둘 다 넣어 "
                     "본다."),
        history_hint="더 이전은 law_article(as_of)로, 바뀐 개정이 언제부터 적용되는지는 article_addenda(공포일)로 확인",
        addenda_lookup=("원문 위치에서 해당 시행본의 부칙을 확인하세요. article_addenda에 같은 법령명과 "
                        "공포일(promulgated)을 넣으면 그날의 부칙을, 조 번호(article)를 넣으면 관련 부칙을 볼 수 있습니다. 공포번호도 대조하세요."),
        prior_addenda_hint="없음 — 일반 적용례는 그 개정 부칙 전문(article_addenda promulgated)으로",
        appendix_lookup="law_article(law_name, article='별표 N', as_of)로 본문 조회",
        find_key_error=("법제처 OC 키가 없습니다 — 'LAW_OC' 환경변수 설정 필요 (https://open.law.go.kr). OC 키 없이는 "
                        "law_article/find_article 모두 사용할 수 없습니다."),
        find_key_hint="https://open.law.go.kr 에서 무료 OC 키 신청 후 환경변수 LAW_OC로 설정",
        law_name_hint="법령 정식 명칭 확인 (예: '소득세법').",
        english_key_error=("No official English translation found, or the LAW_OC key is not approved for "
                           "English laws (open.law.go.kr → OPEN API 신청 → 영문법령 체크)."),
    ),
)
configure(_runtime)


def _drf_source():
    drf = source.DrfSource(oc=_oc, base=DRF, ctx=CTX,
                           mask=_runtime.mask, scrub=scrub_oc, user_agent=net.USER_AGENT)
    drf.passthrough_errors = _runtime.interrupted
    return drf
