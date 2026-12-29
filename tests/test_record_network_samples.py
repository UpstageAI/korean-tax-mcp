"""실제 도구와 호출 상한을 거치되, HTTP 전송은 메모리 안에서 끝낸다."""
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.request
from collections import Counter
from datetime import datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest

from korean_tax_mcp import law, net
from korean_tax_mcp.lawcore import calls
from network_sample_fake import estimate_response
from scripts import record_network_samples as recorder
from scripts.network_sample_tape import InputFailure, SampleError, check_result, request_key


class FakeHTTP:
    def __init__(self):
        self.response = estimate_response()
        self.sent = []
        self.errors = {}

    def open(self, req, **kwargs):
        site = "nts" if req.data else "law"
        self.sent.append(request_key(req, site))
        if len(self.sent) in self.errors:
            raise self.errors[len(self.sent)]
        return BytesIO(self.response(req, site=site))


@pytest.fixture
def http(tmp_path, monkeypatch, network_clock):
    fake = FakeHTTP()
    connections = []

    def blocked(*args, **kwargs):
        connections.append(True)
        raise AssertionError("소켓 연결 시도")

    with monkeypatch.context() as env:
        env.setattr(socket.socket, "connect", blocked)
        env.setattr(socket.socket, "connect_ex", blocked)
        env.setattr(urllib.request, "urlopen", fake.open)
        env.setenv("LAW_OC", "offline-sample")
        env.setenv("KOREAN_TAX_MCP_TODAY", recorder.DAY)
        env.setenv("LAWCORE_CALL_LOG", str(tmp_path / "calls.jsonl"))
        env.delenv("LAWCORE_CALL_BUDGET", raising=False)
        calls.reset_for_tests()
        net.reset()
        yield fake
    calls.reset_for_tests()
    net.reset()
    law.clear_caches()
    assert connections == []


@pytest.fixture
def http_env(http):
    # 호출 상한을 시험 전 값으로 되돌린 뒤 http가 프로세스 공용 상한을 다시 읽는다.
    with pytest.MonkeyPatch.context() as env:
        yield env


@pytest.fixture
def catalog(monkeypatch):
    names = ("search_tax_rulings", "search_tribunal_decisions", "get_tribunal_decision")
    monkeypatch.setattr(recorder, "SAMPLES", {name: recorder.SAMPLES[name] for name in names})
    return recorder.select_samples()


def read_rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def test_budget_resume_and_final_replay(tmp_path, http_env, capsys, http, catalog):
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    first, rest = catalog[:4], catalog[4:]
    inputs = fixtures / recorder.INPUTS
    final = fixtures / recorder.OUTPUT
    http.errors[1] = TimeoutError()  # 첫 요청은 재시도 후 성공. 실측과 가짜 추정의 차이.
    http_env.setenv("LAWCORE_CALL_BUDGET", "6")
    calls.reset_for_tests()
    with pytest.raises(calls.CallBudgetExceeded, match="상한 6회, 사용 6회"):
        asyncio.run(recorder.record(fixtures, tmp_path, catalog))
    out = capsys.readouterr().out
    assert "확정 0개, 남은 6개" in out
    assert "이번 요청: 법제처 3회, 국세청 3회" in out
    assert "선택 중 남은 입력 " + ", ".join(s.label for s in rest) in out
    assert {p.name for p in inputs.iterdir() if p.is_dir()} == {s.label for s in first}
    assert list(fixtures.iterdir()) == [inputs]
    assert len(http.sent) == 6
    saved = {p: (p.stat().st_ino, p.read_bytes())
             for s in first for p in (inputs / s.label).iterdir()}
    progress_log = tmp_path / "calls.jsonl.progress.jsonl"
    steps = read_rows(progress_log)
    assert [r["input"] for r in steps] == [s.label for s in catalog[:5]]
    assert [r["status"] for r in steps] == ["확정"] * len(first) + ["상한 도달"]
    assert (steps[-1]["law"], steps[-1]["nts"]) == (1, 0)
    calls_log = read_rows(tmp_path / "calls.jsonl")
    assert calls_log[-1]["blocked"]
    for step in steps:
        start, end = (datetime.fromisoformat(step[k]) for k in ("start", "end"))
        by_site = Counter(r["site"] for r in calls_log if not r["blocked"]
                          and start <= datetime.fromisoformat(r["time"]) <= end)
        assert (step["law"], step["nts"]) == (by_site["law"], by_site["nts"])

    asyncio.run(recorder.estimate(fixtures, tmp_path, catalog))
    out = capsys.readouterr().out
    assert "확정 실측 4개: 법제처 2회, 국세청 3회" in out
    assert "남은 가짜 추정 2개: 법제처 4회, 국세청 0회" in out
    assert "실제는 이보다 클 수 있음" in out
    assert "지난 실측 참고" not in out
    assert len(http.sent) == 6

    calls.reset_for_tests()  # 같은 승인 상한으로 새 프로세스에서 이어받는 경우
    http.sent.clear()
    http.errors.clear()
    asyncio.run(recorder.record(fixtures, tmp_path, catalog))
    out = capsys.readouterr().out
    assert "확정 4개, 남은 2개" in out
    assert "이번 요청: 법제처 4회, 국세청 0회" in out
    assert "녹화 도구 출력 바이트 일치" in out
    assert [r["input"] for r in read_rows(progress_log)[len(steps):]] == [s.label for s in rest]
    expected = Counter()
    for s in rest:
        entries = json.loads((inputs / s.label / f"{s.label}.json").read_bytes())
        for entry in entries:
            key = tuple(entry[k] for k in ("site", "method", "url", "body"))
            expected[key] += len(entry["responses"])
    assert Counter(http.sent) == expected
    assert len(http.sent) == 4
    assert all((p.stat().st_ino, p.read_bytes()) == old for p, old in saved.items())
    assert final.read_bytes() == recorder.encode([
        json.loads((inputs / s.label / "output.json").read_bytes()) for s in catalog])
    inode = final.stat().st_ino
    http.sent.clear()
    http_env.delenv("LAW_OC")
    asyncio.run(recorder.replay_all(fixtures, tmp_path, catalog))
    asyncio.run(recorder.record(fixtures, tmp_path, catalog))
    assert http.sent == []
    assert final.stat().st_ino == inode


def test_selection_then_replay_mismatch(tmp_path, http, catalog, monkeypatch, capsys):
    selected = recorder.select_samples("get_tribunal_decision,search_tax_rulings", 1)
    assert selected == [catalog[0], catalog[4]]
    asyncio.run(recorder.estimate(tmp_path, tmp_path, selected))
    out = capsys.readouterr().out
    assert "남은 가짜 추정 2개: 법제처 2회, 국세청 1회" in out
    assert "지난 실측 참고: 앞 23개 입력 법제처 114회, 국세청 46회" in out
    asyncio.run(recorder.record(tmp_path, tmp_path, selected))
    assert "이번 요청: 법제처 2회, 국세청 1회" in capsys.readouterr().out
    assert not (tmp_path / recorder.OUTPUT).exists()
    assert set(recorder.confirmed_counts(tmp_path, catalog)) == {s.label for s in selected}

    # 다음 입력의 URL을 재생 때만 바꾼다. 저장되지 않은 요청이 도구 안에서 처리되어도 확정하면 안 된다.
    from scripts.network_sample_tape import SampleTape
    original = SampleTape.request

    def different_request(tape, req, **opts):
        if tape.mode == "replay":
            req = urllib.request.Request(req.full_url + "?different=1", data=req.data)
        return original(tape, req, **opts)

    monkeypatch.setattr(SampleTape, "request", different_request)
    with pytest.raises(SampleError, match="녹화와 다른 요청"):
        asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    assert set(recorder.confirmed_counts(tmp_path, catalog)) == {s.label for s in selected}
    assert not (tmp_path / recorder.OUTPUT).exists()


def test_transport_failure_exits_without_secret(tmp_path, http, catalog, monkeypatch, capsys):
    # CLI의 종료 처리까지 같은 가짜 HTTP로 검증한다.
    http.errors[2] = OSError("offline-sample")
    monkeypatch.setattr(recorder, "FIXTURES", tmp_path)
    monkeypatch.setattr(sys, "argv", ["recorder", "--record", "--only", catalog[0].tool])
    monkeypatch.setattr(sys, "path", sys.path.copy())
    with patch.dict(os.environ), pytest.raises(SystemExit) as exc:
        recorder.main()
    output = capsys.readouterr()
    assert exc.value.code and "전송 실패" in str(exc.value.code)
    assert "이번 요청: 법제처 0회, 국세청 2회" in output.out
    assert "offline-sample" not in output.out + output.err + str(exc.value.code)
    assert set(recorder.confirmed_counts(tmp_path, catalog)) == {catalog[0].label}
    assert all(b"offline-sample" not in p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert len(http.sent) == 2


@pytest.mark.parametrize("second", ["오류 결과", "전송 실패", "상한"])
def test_auth_failure_then_block_stops_before_third_input(tmp_path, http, http_env, catalog, monkeypatch, capsys, second):
    # 정상 HTTP 응답 안의 인증 오류는 실제 MCP에서 isError=False인 JSON 결과가 된다.
    http.response = lambda req, **opts: recorder.encode({"status": "FAIL", "message": "인증 실패\n상세 본문"})
    if second == "전송 실패":
        http.errors[2] = OSError("offline-sample")
    elif second == "상한":
        http_env.setenv("LAWCORE_CALL_BUDGET", "1")
        calls.reset_for_tests()
    monkeypatch.setattr(recorder, "FIXTURES", tmp_path)
    monkeypatch.setattr(sys, "argv", ["recorder", "--record"])
    monkeypatch.setattr(sys, "path", sys.path.copy())
    with patch.dict(os.environ), pytest.raises(SystemExit) as exc:
        recorder.main()
    assert exc.value.code
    out = capsys.readouterr().out
    assert f"{catalog[0].label}: 도구 오류" in out and "인증 실패" in out
    assert "상세 본문" not in out and "offline-sample" not in out
    assert f"녹화 중 {catalog[2].label}" not in out
    assert len(http.sent) == (1 if second == "상한" else 2)
    steps = read_rows(tmp_path / "calls.jsonl.progress.jsonl")
    assert [row["input"] for row in steps] == [s.label for s in catalog[:2]]
    assert list((tmp_path / recorder.INPUTS).iterdir()) == []
    assert not (tmp_path / recorder.OUTPUT).exists()


@pytest.mark.parametrize("field", ["isError", "error", "오류 종류", "error_kind"])
def test_result_markers_report_only_masked_first_line(http, field):
    line = "인증 실패 OC=test offline-sample\n상세 본문"
    payload = {field: line}
    packet = {"content": [{"type": "text", "text": json.dumps(payload)}]}
    if field == "isError":
        packet = {"isError": True, "content": [{"type": "text", "text": line}]}
    elif field == "error_kind":
        packet = {"structuredContent": payload}
    with pytest.raises(InputFailure) as exc:
        check_result("sample-1", packet)
    assert str(exc.value) == "sample-1: 도구 오류 — 인증 실패 OC=*** ***"
    with pytest.raises(InputFailure):
        check_result("sample-1", {"structuredContent": {"error": None}})
    check_result("sample-1", {"structuredContent": {"참고": {"error": "일부 항목"}}})


def test_success_between_failures_resets_streak(tmp_path, http, catalog, capsys, monkeypatch):
    respond = http.response

    def sometimes_denied(req, **opts):
        if len(http.sent) in (1, 3):
            return recorder.encode({"status": "FAIL", "message": "인증 실패"})
        return respond(req, **opts)

    http.response = sometimes_denied
    # 네 입력 모두 같은 국세청 도구의 독립된 검색이다.
    tool = catalog[0].tool
    monkeypatch.setattr(recorder, "SAMPLES", {tool: [{**catalog[0].args, "query": str(i)} for i in range(4)]})
    samples = recorder.select_samples()
    with pytest.raises(InputFailure, match=samples[2].label):
        asyncio.run(recorder.record(tmp_path, tmp_path, samples))
    assert len(http.sent) == len(samples)
    assert "연속 두 입력 실패" not in capsys.readouterr().out
    assert set(recorder.confirmed_counts(tmp_path, samples)) == {s.label for s in samples[1::2]}


def test_version_change_warns_and_hard_link_failure_resumes(tmp_path, http, catalog, monkeypatch, capsys):
    import korean_tax_mcp

    with monkeypatch.context() as env:
        def unsupported(*args):
            raise OSError("하드 링크 미지원")
        env.setattr(os, "link", unsupported)
        with pytest.raises(SampleError, match=r"하드 링크\(os.link\)"):
            asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    output = tmp_path / recorder.OUTPUT
    assert not output.exists()
    assert set(recorder.confirmed_counts(tmp_path, catalog)) == {s.label for s in catalog}
    http.sent.clear()
    meta = tmp_path / recorder.INPUTS / catalog[0].label / recorder.CHECKPOINT
    before = meta.read_bytes()
    assert json.loads(before)["package_version"] == korean_tax_mcp.__version__
    monkeypatch.setattr(korean_tax_mcp, "__version__", "different-version")
    asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    assert "패키지 판이 다릅니다" in capsys.readouterr().out
    assert http.sent == [] and before == meta.read_bytes() and output.is_file()


@pytest.mark.parametrize("part", ["*.bin", "manifest", "output.json", "counts.json", recorder.CHECKPOINT])
def test_corrupt_checkpoint_is_pending_before_requests(tmp_path, http, catalog, monkeypatch, capsys, part):
    asyncio.run(recorder.record(tmp_path, tmp_path, catalog[:-1]))
    first = catalog[0]
    folder = tmp_path / recorder.INPUTS / first.label
    path = next(folder.glob(first.label + ".json" if part == "manifest" else part))
    original = path.read_bytes()
    if part == recorder.CHECKPOINT:
        path.unlink()
    else:
        path.write_bytes(original + b" ")
    http.sent.clear()
    with monkeypatch.context() as env:
        env.delenv("LAW_OC")
        with pytest.raises(SampleError, match="LAW_OC"):
            asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    assert http.sent == []
    out = capsys.readouterr().out
    assert f"{first.label}: 확정 파일 손상" in out
    assert "확정 4개, 남은 2개" in out

    asyncio.run(recorder.record(tmp_path, tmp_path, catalog[-1:]))
    out = capsys.readouterr().out
    assert out.index(f"{first.label}: 확정 파일 손상") < out.index("녹화 중")
    assert len(http.sent) == 2
    assert set(recorder.confirmed_counts(tmp_path, catalog)) == {s.label for s in catalog[1:]}
    assert not (tmp_path / recorder.OUTPUT).exists()
    http.sent.clear()
    asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    assert len(http.sent) == 1
    assert path.read_bytes() == original
    assert set(recorder.confirmed_counts(tmp_path, catalog)) == {s.label for s in catalog}
    assert (tmp_path / recorder.OUTPUT).is_file()


def test_repair_keeps_published_output(tmp_path, http, catalog):
    asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    output = tmp_path / recorder.OUTPUT
    original = output.read_bytes()
    first = catalog[0]
    (tmp_path / recorder.INPUTS / first.label / "counts.json").unlink()
    respond = http.response

    def changed_title(req, **opts):
        return respond(req, **opts).replace("대손금".encode(), "변경된 제목".encode())

    http.sent.clear()
    http.response = changed_title
    with pytest.raises(SampleError, match="기존 최종 출력과 다릅니다"):
        asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    assert first.label not in recorder.confirmed_counts(tmp_path, catalog)
    assert output.read_bytes() == original
    http.response = respond
    asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    assert first.label in recorder.confirmed_counts(tmp_path, catalog)
    assert len(http.sent) == 2 and output.read_bytes() == original


def test_legacy_replay_and_estimate(tmp_path, http, catalog, capsys):
    asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    # 이전 판의 평면 녹화 형식으로 옮겨 같은 전체 출력 파일을 재생한다.
    legacy = tmp_path / "recorded"
    legacy.mkdir()
    inputs = tmp_path / recorder.INPUTS
    for sample in catalog:
        for part in (inputs / sample.label).iterdir():
            if part.name not in ("output.json", "counts.json", recorder.CHECKPOINT):
                shutil.copyfile(part, legacy / part.name)
    shutil.rmtree(inputs)
    final = tmp_path / recorder.OUTPUT
    original = final.read_bytes()
    http.sent.clear()
    asyncio.run(recorder.replay_all(tmp_path, tmp_path, catalog))
    asyncio.run(recorder.record(tmp_path, tmp_path, catalog))
    asyncio.run(recorder.estimate(tmp_path, tmp_path, catalog))
    assert "남은 녹화 요청 0회" in capsys.readouterr().out
    assert final.read_bytes() == original
    assert http.sent == []


def test_active_writer_and_changed_input_use_no_requests(tmp_path, http, catalog, monkeypatch):
    first = catalog[0]
    lock = tmp_path / recorder.INPUTS / ".writer.lock"
    orphan = tmp_path / (recorder.STAGE_PREFIX + "ab0_1234")
    orphan.mkdir()
    (orphan / "partial.bin").touch()
    old = tmp_path / "tmp12345678"
    (old / first.label).mkdir(parents=True)
    unrelated = tmp_path / "tmp87654321"
    unrelated.mkdir()
    (unrelated / "keep").touch()
    with recorder.recording_lock(tmp_path / recorder.INPUTS):
        with pytest.raises(SampleError, match="녹화 잠금"):
            asyncio.run(recorder.record(tmp_path, tmp_path, [first]))
        assert lock.is_file() and orphan.exists() and old.exists()
    assert not lock.exists()
    assert http.sent == []
    asyncio.run(recorder.record(tmp_path, tmp_path, [first]))
    assert not orphan.exists() and not old.exists() and not lock.exists()
    assert (unrelated / "keep").exists()
    http.sent.clear()
    monkeypatch.setitem(recorder.SAMPLES, first.tool, [{**first.args, "query": "다른 검색어"}])
    with pytest.raises(SampleError, match="확정 파일과 현재 입력"):
        asyncio.run(recorder.record(tmp_path, tmp_path, recorder.select_samples()))
    assert http.sent == []


@pytest.mark.parametrize("state,collect", [
    ("empty", False), ("partial", False), ("final", True), ("legacy", True),
    ("packed", False), ("packed_with_final", True),
])
def test_replay_collection(tmp_path, state, collect):
    # 실제 conftest의 일반 수집과 파일 직접 지정 경로를 임시 fixture 트리에서 검사한다.
    project = tmp_path / "tests"
    fixtures = project / "fixtures"
    fixtures.mkdir(parents=True)
    suite = Path(__file__).parent
    module = "test_recorded_network_tools.py"
    for name in ("conftest.py", module):
        shutil.copyfile(suite / name, project / name)
    if state == "partial":
        (fixtures / recorder.INPUTS / "example-1").mkdir(parents=True)
    elif state == "legacy":
        (fixtures / "recorded").mkdir()
    elif state == "final":
        (fixtures / recorder.OUTPUT).touch()
    elif state.startswith("packed"):
        (fixtures / "recorded" / "inputs").mkdir(parents=True)
        if state == "packed_with_final":
            (fixtures / recorder.OUTPUT).touch()
    target = project / module if state == "empty" else project
    result = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", str(target)],
                            cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(recorder.ROOT)},
                            capture_output=True, text=True)
    assert result.returncode == (0 if collect else 5), result.stderr + result.stdout
    assert (module + "::test_recorded_network_tools" in result.stdout) == collect


def test_sample_environment_drops_unlisted_server_settings(tmp_path):
    from korean_tax_mcp.settings import SETTINGS

    # 개발자 셸에 남은 서버 설정(정식·옛 이름)은 녹화·재생 프로세스에 넘기지 않는다.
    kept = {"LAW_OC": "test", "LAWCORE_CALL_LOG": "calls.jsonl", "LAWCORE_CALL_BUDGET": "10", "PATH": "bin"}
    environ = {name: "1" for canonical, setting in SETTINGS.items() for name in (canonical, *setting.aliases)}
    environ.update(kept, KOREAN_TAX_MCP_STRICT_ERROR_KIND="1", KOREAN_TAX_MCP_UNKNOWN="x")
    result = recorder.isolate_environment(tmp_path, environ, KOREAN_TAX_MCP_BLOCK_NET="1")
    assert result is environ
    assert environ == {**recorder.sample_environment(tmp_path), "KOREAN_TAX_MCP_BLOCK_NET": "1", **kept}


def test_server_setting_prefixes_cover_every_setting_name():
    from korean_tax_mcp.settings import SETTINGS

    names = {name for canonical, setting in SETTINGS.items() for name in (canonical, *setting.aliases)}
    assert all(name.startswith(recorder.SERVER_SETTING_PREFIXES) for name in names)
