"""공통 픽스처.

KOREAN_TAX_MCP_BLOCK_NET=1: 모든 테스트에서 urllib.request.urlopen(net.request가 쓰는 가장 아래 HTTP 함수)이 연결 거부를 내게 해
네트워크가 막힌 환경(죽은 프록시·CI 격리망)을 프록시 없이 재현한다. net은 이를 '거부'로 분류해 20초 기억하므로,
urlopen을 직접 가짜로 바꾸는 테스트가 아니라 law._get·ntis._act 위에서 가짜 응답을 주는 테스트만 통과한다.
국세청 디스크 캐시(~/.cache/korean-tax-mcp)도 빈 임시 폴더로 돌려 지난 실제 응답이 네트워크 호출을 숨기지 않게 한다.
"""
import os
import re
import errno
import time
import urllib.error
import urllib.request
from pathlib import Path
from threading import Lock

import pytest

from korean_tax_mcp.settings import SETTINGS, get_setting
from scripts.record_network_samples import has_legacy_recording


# 입력별 확정분(recorded_inputs)만 있으면 이어받는 중이다. 최종 출력부터 전체 재생을 수집한다.
# 이전 일괄 형식(recorded)은 한쪽만 남은 경우에도 수집해 손상을 알린다.
_fixtures = Path(__file__).parent / "fixtures"
if not has_legacy_recording(_fixtures) and not (_fixtures / "recorded_outputs.json").exists():
    collect_ignore = ["test_recorded_network_tools.py"]

    def pytest_pycollect_makeitem(collector, name, obj):
        # 파일을 직접 지정하면 pytest가 collect_ignore를 거치지 않는다.
        if collector.path.name in collect_ignore:
            return []


def pytest_terminal_summary(terminalreporter):
    logs = sorted(value for report in terminalreporter.stats.get("passed", [])
                  for key, value in report.user_properties if key == "recorded_replay")
    if logs:
        terminalreporter.write_sep("-", "확정 입력별 미사용 응답")
        for line in logs:
            terminalreporter.write_line(line)


@pytest.fixture(scope="session")
def documented_tools():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    table = readme.split("<summary><b>도구 전체 ", 1)[1].split("</details>", 1)[0]
    return re.findall(r"^\|[^|]*\| `(\w+)` \|", table, re.M)


@pytest.fixture
def clear_setting(monkeypatch):
    def clear(name):
        for key in (name, *SETTINGS[name].aliases):
            monkeypatch.delenv(key, raising=False)
    return clear


@pytest.fixture(autouse=True)
def _memo_test_workspace(request, monkeypatch):
    if request.node.path.name.startswith("test_tax_memo_"):
        # 메모 내용 시험에서 사용하는 임시 저장 폴더를 명시적으로 허용한다.
        monkeypatch.setenv("KOREAN_TAX_MCP_WORK_DIR", str(request.getfixturevalue("tmp_path")))


@pytest.fixture(autouse=True)
def _block_net(monkeypatch, tmp_path, request):
    if get_setting("KOREAN_TAX_MCP_BLOCK_NET") != "1": return
    from korean_tax_mcp import ntis

    request.getfixturevalue("network_clock")

    def refused(req, *a, **k):
        raise urllib.error.URLError(ConnectionRefusedError(errno.ECONNREFUSED, "blocked by KOREAN_TAX_MCP_BLOCK_NET"))

    monkeypatch.setattr(urllib.request, "urlopen", refused)
    monkeypatch.setattr(ntis, "CACHE", tmp_path / "ntis-cache")


@pytest.fixture(autouse=True)
def _tp_review_facts_in_tmp(monkeypatch, tmp_path):
    """비교대상 검토의 모델 추출 저장분(tp_review_facts.json)을 시험마다 빈 임시 폴더로 — 사용자 캐시에 쓰지 않고, 앞 시험의 저장분이 뒤 시험의 모델 호출을 숨기지 않게."""
    from korean_tax_mcp import tp_review
    monkeypatch.setattr(tp_review, "_facts_path", lambda: tmp_path / "tp-facts" / "tp_review_facts.json")


@pytest.fixture(autouse=True)
def _strict_error_kinds(monkeypatch):
    monkeypatch.setenv("KOREAN_TAX_MCP_STRICT_ERROR_KIND", "1")


@pytest.fixture(autouse=True)
def _no_edition_recheck(request, monkeypatch):
    """확인 기준일 뒤 연혁 재확인은 법제처를 부른다. 그 시험만 켜고 나머지는 끈다."""
    if request.node.path.name.startswith(("test_verified_window", "test_judgment_window_2027", "test_lawcore_calls")):
        return
    from korean_tax_mcp import verified_window

    monkeypatch.setattr(verified_window, "recheck_history", lambda *a, **k: "조회 실패")


class NetworkClock:
    """가짜 조회와 재시도가 소비한 시간을 스레드 사이에서도 같은 시계로 잰다."""

    def __init__(self):
        # TEST_CLOCK_START: 시작값을 고정한다. 부팅 직후 CI처럼 작은 시작값에서 (s+3)-s가 3을 넘는
        # 부동소수 반올림을 push 전 훅이 일부러 재현해, 시계 경계에 기대는 시험을 미리 잡는다(12/27 #371).
        start = os.environ.get("TEST_CLOCK_START")
        self._start = float(start) if start else time.monotonic()
        self._wall_start = time.time()
        self._elapsed = 0.0
        self._lock = Lock()
        self.sleeps = []

    def sleep(self, seconds):
        with self._lock:
            self.sleeps.append(seconds)
            self._elapsed += seconds

    def monotonic(self):
        with self._lock:
            return self._start + self._elapsed

    def time(self):
        with self._lock:
            return self._wall_start + self._elapsed


@pytest.fixture
def network_clock(monkeypatch):
    from korean_tax_mcp import net, ntis

    clock = NetworkClock()
    monkeypatch.setattr(net, "time", clock)
    monkeypatch.setattr(ntis, "time", clock)
    monkeypatch.setattr(ntis, "_last", [0.0])
    return clock


@pytest.fixture
def budget_clock(network_clock, monkeypatch):
    """시간 예산 계산을 벽시계와 떼어 0초에서 멈춘 시계로 고정한다. 시간은 sleep(초)으로만 흐른다.

    시작값이 0이면 net.budget(s) 직후 남은 시간은 (0 + s) - 0 = s로 정확하다. 실제 시작값
    t에서는 (t + s) - t가 부동소수 반올림으로 s보다 커질 수 있다(예: t=61.001, s=3이면
    3.000000000000007). 경계값을 비교하는 시험은 이 고정 시계를 쓴다.
    """
    monkeypatch.setattr(network_clock, "_start", 0.0)
    return network_clock


@pytest.fixture
def recorded_drf():
    from drf_fake import FakeDrf
    from korean_tax_mcp import law, lawsource  # noqa: F401 — law를 읽어야 기본 조회원·시계가 등록된다

    recorded = FakeDrf()
    with lawsource.use(source=recorded):
        yield recorded


@pytest.fixture
def drf(recorded_drf):
    return recorded_drf


@pytest.fixture
def law_today():
    from contextlib import ExitStack
    from korean_tax_mcp import law, lawsource  # noqa: F401 — law를 읽어야 기본 조회원·시계가 등록된다

    with ExitStack() as stack:
        def freeze(day):
            if day is None:
                stack.close()
                return
            stack.enter_context(lawsource.use(clock=lawsource.FixedClock(day)))
        yield freeze
