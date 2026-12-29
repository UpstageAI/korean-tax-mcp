"""네트워크 도구 표본. 기본은 오프라인 횟수 추정, --record는 승인 뒤 실조회, --replay는 녹화 대조.
저장소에는 확정 입력 폴더와 recorded_outputs.json을 올리며 잠금·진행 기록·임시 폴더는 제외한다.
"""
import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import sys
import time
from collections import Counter
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import NamedTuple
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
OUTPUT = "recorded_outputs.json"
INPUTS = "recorded_inputs"
CHECKPOINT = "checkpoint.json"
STAGE_PREFIX = ".record-network-"
DAY = "20261227"

# 같은 도구의 입력은 위에서부터 실행한다. 각 입력은 빈 캐시에서 시작한다.
INCOME = {"law_name": "소득세법", "article": "제12조"}
CORP = {"law_name": "법인세법", "article": "제52조"}
SPECIAL = {"law_name": "조세특례제한법", "article": "제136조"}
DECREE = {"law_name": "법인세법 시행령", "article": "제53조"}
SAMPLES = {
    "search_tax_rulings": [
        {"query": "법인세과-476", "kinds": ["해석"], "n": 3},
        {"query": "매입세액 공제", "tax": "부가", "sort": "최신", "n": 3}],
    "search_rulings_by_issue": [
        {"issues": ["가지급금 인정이자", "지급이자 손금불산입"], "tax": "법인", "n_per": 2},
        {"issues": ["취득세 중과"], "n_per": 2}],
    "search_tribunal_decisions": [
        {"query": "조심2023서9158"}, {"query": "취득세 중과", "local_only": True, "n": 2}],
    "get_tribunal_decision": [{"id": "tt:2058951"}, {"id": "tt:2098157"}],
    "get_tax_ruling": [
        {"id": "010000000000141191"},  # 법인세과-476
        {"id": "000000000000016897"}],  # 대법원 2001두489
    "rulings_by_article": [{**CORP, "n": 2}, {**DECREE, "kinds": ["해석"], "n": 2}],
    "basic_rules": [{**CORP, "as_of": "20250101"}, {**INCOME, "keyword": "비과세"}],
    "execution_standards": [{**CORP, "as_of": "20250101"}, {**INCOME, "keyword": "근로"}],
    "law_article": [
        {**INCOME, "as_of": "20250101", "with_delegation": True, "with_addenda": True, "event_date": "20250101"},
        {**SPECIAL, "as_of": "20260331", "with_addenda": True, "event_date": "20260331"},
        {**DECREE, "as_of": "20250101"}],
    "find_article": [
        {"keyword": "밀린 세금", "law_name": "국세징수법", "as_of": "20250101", "n": 2},
        {"keyword": "가족에게 싸게", "law_name": "법인세법", "as_of": "20260331", "n": 2}],
    "compare_outcomes": [
        {"issue": "가지급금 인정이자", "tax": "법인", "n": 4},
        {"issue": "사실과 다른 세금계산서", "tax": "부가", "n": 4}],
    "compare_with_case": [
        {"facts": "법인이 임원에게 무이자로 빌려주었다.", "our_view": "가지급금 인정이자", "tax": "법인"},
        {"facts": "계약 해제 뒤 수정세금계산서를 발급했다.", "our_view": "계약 해제에 따른 수정 발급", "tax": "부가"}],
    "research_issue": [
        {**CORP, "period": "2024", "tax": "법인", "n": 2},
        {**INCOME, "period": "2025-01-01", "event": "원천", "tax": "소득", "n": 2}],
    "verify_citations": [
        {"text": "법인세법 제52조 및 법인세과-476", "as_of": "20250101"},
        {"text": "소득세법 제12조와 대법원 2001두489", "as_of": "20260331"}],
    "tax_treaty": [{"country": "미국", "keyword": "이자"}, {"country": "베트남", "article": "제10조", "english": True}],
    "search_nts_publications": [{"query": "이전가격 정상가격", "n": 2}, {"query": "해외현지법인 명세서", "n": 2}],
    # search_local_documents는 네트워크를 쓰지 않아 녹화 대상이 아니다(동작은 tests/test_offline.py가 확인).
    "treaty_withholding_rates": [{"country": "미국", "income": "배당"}, {"country": "베트남", "income": "이자"}],
    "search_forms": [{"query": "국제거래명세서", "kind": "서식", "n": 2},
                     {"query": "기준내용연수", "kind": "별표", "n": 2}],
    "article_history": [{**INCOME, "last": 3}, {**DECREE, "last": 2}],
    "article_addenda": [{**INCOME, "event_date": "20250101"}, {**SPECIAL, "promulgated": "20251223"}],
    "verify_statement": [
        {**INCOME, "statement": "비과세소득은 소득세를 과세하지 아니한다.", "as_of": "20250101"},
        {**DECREE, "statement": "업무와 관련이 없는 자산의 지급이자를 계산한다.", "as_of": "20260331"}],
    "judge_options": [
        {"statements": ["특수관계인과의 거래에 해당한다.", "시가를 기준으로 판단한다."],
         "law_name": "법인세법", "articles": ["제52조"], "as_of": "20250101"},
        {"statements": [{"id": "A", "text": "비과세소득의 범위를 확인한다."}],
         "mode": "evidence", "references": {"A": [INCOME]}, "as_of": "20260331"}],
    "interest_withholding_guide": [
        {"payment_date": "2025-01-01", "recipient_country": "미국", "payment_kind": "차입금 이자"},
        {"payment_date": "2026-03-31", "recipient_country": "베트남", "payment_kind": "채권 이자"}],
}


def encode(value):
    # 도구가 내보낸 칸 순서와 내용(문자열 안의 공백 포함)을 보존한다.
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


class Sample(NamedTuple):
    label: str
    tool: str
    args: dict


def select_samples(only=None, per_tool=None):
    names = set(part.strip() for part in only.split(",")) if only is not None else set(SAMPLES)
    if not names.issubset(SAMPLES):
        raise ValueError("--only에 표본이 없는 도구 이름이 있습니다.")
    if per_tool is not None and per_tool < 1:
        raise ValueError("--per-tool에는 1 이상의 정수가 필요합니다.")
    return [Sample(f"{name}-{i}", name, args) for name, cases in SAMPLES.items() if name in names
            for i, args in enumerate(cases[:per_tool], 1)]


def has_legacy_recording(fixtures):
    """예전 일괄 녹화는 입력별 요청 목록을 recorded 바로 아래에 둔다."""
    folder = fixtures / "recorded"
    return folder.exists() and (not (folder / "inputs").is_dir() or any(folder.glob("*-*.json")))


async def run_sample(sample, tape, workspace):
    from korean_tax_mcp import law, net, ntis, tribunal
    from korean_tax_mcp.server import mcp
    from scripts.network_sample_tape import check_clean, check_result

    law.clear_caches()
    for cached in (ntis.laws, ntis._standards, ntis._rules, ntis.treaties):
        cached.cache_clear()
    tribunal._BILL.clear()
    with TemporaryDirectory(dir=workspace) as cache, ExitStack() as stack:
        stack.enter_context(patch.object(ntis, "CACHE", Path(cache)))
        stack.enter_context(patch.object(net, "request", tape.request))
        if tape.mode == "record":
            stack.enter_context(patch.object(net, "attempt", tape.record_attempt))
        else:
            if not os.environ.get("LAW_OC", "").strip():
                stack.enter_context(patch.dict(os.environ, LAW_OC="offline-sample"))
            for endpoint in ("urllib.request.urlopen", "socket.socket.connect", "socket.socket.connect_ex"):
                stack.enter_context(patch(endpoint, tape.unexpected_http))
            stack.enter_context(patch.object(ntis, "time", SimpleNamespace(time=time.time, sleep=lambda _: None)))
        try:
            # 시간 예산이 끝난 net.batch는 실행 중인 작업보다 먼저 반환할 수 있다.
            # 마지막 작업까지 이 입력의 전송·캐시·횟수 장치를 유지한다.
            with ExitStack() as workers:
                executor = net.ThreadPoolExecutor

                def batch_pool(*args, **kwargs):
                    return workers.enter_context(executor(*args, **kwargs))

                workers.enter_context(patch.object(net, "ThreadPoolExecutor", batch_pool))
                result = await mcp.call_tool(sample.tool, sample.args)
        finally:
            if tape.failure:
                raise tape.failure from None
        tape.finish()
    if tape.mode != "estimate":
        packet = result.model_dump(mode="json", by_alias=True)
        if tape.mode == "record":
            check_result(sample.label, packet)
        row = encode({"tool": sample.tool, "input": sample.args, "result": packet})
        check_clean(row)
        return row


def file_hashes(folder):
    hashes = {}
    for path in sorted(folder.iterdir()):
        if path.is_symlink() or not path.is_file():
            raise ValueError("확정 파일 형식 오류")
        if path.name != CHECKPOINT:
            hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def confirmed_counts(fixtures, samples):
    from korean_tax_mcp import __version__
    from scripts.network_sample_tape import InputFailure, SampleError, check_result

    confirmed = {}
    for sample in samples:
        folder = fixtures / INPUTS / sample.label
        if folder.is_symlink():
            raise SampleError(f"{sample.label}: 확정 폴더가 심볼릭 링크입니다.")
        if not folder.exists():
            continue
        try:
            hashes = file_hashes(folder)
            metadata = json.loads((folder / CHECKPOINT).read_bytes())
            if metadata["files"] != hashes:
                raise ValueError("파일 해시 불일치")
            version = metadata["package_version"]
            row = json.loads((folder / "output.json").read_bytes())
            counts = json.loads((folder / "counts.json").read_bytes())
            if row["tool"] != sample.tool or encode(row["input"]) != encode(sample.args):
                raise SampleError(f"{sample.label}: 확정 파일과 현재 입력을 확인하세요.")
            if (not isinstance(version, str) or not (folder / f"{sample.label}.json").is_file()
                    or not isinstance(counts, dict) or set(counts) != {"law", "nts"}
                    or any(type(n) is not int or n < 0 for n in counts.values())):
                raise ValueError("확정 기록 형식 오류")
            check_result(sample.label, row["result"])
        except InputFailure as error:
            print(f"{error}. 남은 입력으로 돌립니다.", flush=True)
            continue
        except (FileNotFoundError, NotADirectoryError, ValueError, TypeError, KeyError):
            print(f"{sample.label}: 확정 파일 손상 또는 해시 기록 누락. 남은 입력으로 돌립니다.", flush=True)
            continue
        if version != __version__:
            print(f"{sample.label}: 확정 때와 현재 패키지 판이 다릅니다. 기존 확정을 유지합니다.", flush=True)
        confirmed[sample.label] = counts
    return confirmed


async def estimate(fixtures, workspace, selected):
    from network_sample_fake import estimate_response
    from scripts.network_sample_tape import SampleError, SampleTape

    measured_inputs = confirmed_counts(fixtures, select_samples())
    confirmed = {s.label: measured_inputs[s.label] for s in selected if s.label in measured_inputs}
    legacy = has_legacy_recording(fixtures)
    if legacy and not (fixtures / OUTPUT).is_file():
        raise SampleError("기존 일괄 녹화의 최종 출력이 없습니다.")
    fake = estimate_response() if len(confirmed) < len(selected) else None
    measured, remaining = Counter(), Counter()
    print("입력\t인자\t출처\t법제처\t국세청")
    for sample in selected:
        if sample.label in confirmed:
            counts = confirmed[sample.label]
            source = "확정 실측"
            measured.update(counts)
        else:
            tape = SampleTape("estimate", workspace, sample.label, fake)
            await run_sample(sample, tape, workspace)
            counts = tape.counts
            source = "가짜 추정"
            remaining.update(counts)
        print(sample.label, json.dumps(sample.args, ensure_ascii=False), source, counts["law"], counts["nts"], sep="\t")
    fake_title = "기존 일괄 녹화 가짜 추정" if legacy else "남은 가짜 추정"
    for title, size, counts in (("확정 실측", len(confirmed), measured),
                                (fake_title, len(selected) - len(confirmed), remaining),
                                ("합계", len(selected), measured + remaining)):
        print(f"{title} {size}개: 법제처 {counts['law']}회, 국세청 {counts['nts']}회")
    if legacy:
        print("기존 일괄 녹화에는 입력별 실측 횟수가 없습니다. 남은 녹화 요청 0회")
    elif len(confirmed) < len(selected):
        print("남은 입력은 가짜 응답 기준이며 실제는 이보다 클 수 있음")
    if not measured_inputs:
        print("지난 실측 참고: 앞 23개 입력 법제처 114회, 국세청 46회. 24번째 입력에서 상한 도달.")


async def replay_sample(sample, folder, workspace, expected):
    from scripts.network_sample_tape import SampleError, SampleTape

    tape = SampleTape("replay", folder, sample.label, None)
    actual = await run_sample(sample, tape, workspace)
    if actual != expected:
        raise SampleError(f"{sample.label}: 도구 출력 바이트 불일치")


async def replay_all(fixtures, workspace, samples, *, publish=False):
    from scripts.network_sample_tape import SampleError

    output = fixtures / OUTPUT
    legacy = fixtures / "recorded"
    if has_legacy_recording(fixtures):
        rows = json.loads(output.read_bytes())
        if len(rows) != len(samples):
            raise SampleError("기존 녹화의 입력 수가 다릅니다.")
        for sample, row in zip(samples, rows):
            await replay_sample(sample, legacy, workspace, encode(row))
    else:
        rows = []
        for sample in samples:
            folder = fixtures / INPUTS / sample.label
            row = (folder / "output.json").read_bytes()
            await replay_sample(sample, folder, workspace, row)
            rows.append(json.loads(row))
    combined = encode(rows)
    if publish and not output.exists():
        with TemporaryDirectory(dir=fixtures, prefix=STAGE_PREFIX) as stage:
            candidate = Path(stage) / OUTPUT
            candidate.write_bytes(combined)
            try:
                os.link(candidate, output)
            except FileExistsError:
                if output.read_bytes() != combined:
                    raise SampleError("전체 도구 출력 바이트 불일치") from None
            except (OSError, NotImplementedError):
                raise SampleError("최종 출력에 하드 링크(os.link)를 만들 수 없습니다. "
                                  "파일시스템의 하드 링크 지원과 쓰기 권한을 확인하세요.") from None
    elif output.read_bytes() != combined:
        raise SampleError("전체 도구 출력 바이트 불일치")
    print("녹화 도구 출력 바이트 일치")


@contextmanager
def recording_lock(folder):
    """두 녹화 프로세스가 같은 미확정 입력에 동시에 요청을 쓰지 않게 한다."""
    from scripts.network_sample_tape import SampleError

    folder.mkdir(exist_ok=True)
    path = folder / ".writer.lock"
    with ExitStack() as stack:
        try:
            # Windows에서는 마지막 핸들이 닫힐 때 운영체제가 잠금 파일을 지운다.
            fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_TEMPORARY", 0), 0o600)
            lock = stack.enter_context(os.fdopen(fd, "r+b"))
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                # 앞 실행이 unlink하기 전에 연 파일이면 새 잠금의 소유자가 아니다.
                if not os.path.samestat(os.fstat(fd), path.stat()):
                    raise SampleError("녹화 잠금이 바뀌었습니다. 다시 실행하세요.")
        except OSError:
            raise SampleError("다른 녹화가 실행 중이거나 녹화 잠금을 얻지 못했습니다.") from None
        try:
            yield
        finally:
            if os.name != "nt":
                path.unlink()


def clear_staging(fixtures, samples):
    labels = {s.label for s in samples}
    for path in fixtures.iterdir():
        if path.is_symlink() or not path.is_dir():
            continue
        if re.fullmatch(re.escape(STAGE_PREFIX) + "[a-z0-9_]{8}", path.name):
            shutil.rmtree(path)
        elif re.fullmatch("tmp[a-z0-9_]{8}", path.name):
            # 이전 판의 범용 임시 이름은 녹화 내용까지 식별되는 경우만 정리한다.
            parts = list(path.iterdir())
            if len(parts) != 1 or parts[0].is_symlink():
                continue
            part = parts[0]
            if part.name == OUTPUT and part.is_file():
                shutil.rmtree(path)
            elif part.name in labels and part.is_dir() and all(
                p.is_file() and not p.is_symlink() and
                (p.name in {part.name + ".json", "output.json", "counts.json"} or
                 re.fullmatch(r"[0-9a-f]{64}\.bin", p.name)) for p in part.iterdir()
            ):
                shutil.rmtree(path)


def write_progress(label, start, counts, status):
    log = os.environ.get("LAWCORE_CALL_LOG")
    if log:
        row = dict(input=label, start=start, end=datetime.now(timezone.utc).isoformat(),
                   law=counts["law"], nts=counts["nts"], status=status)
        with open(log + ".progress.jsonl", "ab") as stream:
            stream.write(encode(row))


async def record_sample(sample, fixtures, workspace, total, *, expected=None):
    from korean_tax_mcp import __version__, net
    from scripts.network_sample_tape import InputFailure, SampleError, SampleTape

    start = datetime.now(timezone.utc).isoformat()
    with TemporaryDirectory(dir=fixtures, prefix=STAGE_PREFIX) as stage:
        folder = Path(stage) / sample.label
        folder.mkdir()
        tape = SampleTape("record", folder, sample.label, net.request)
        status = "실패"
        try:
            row = await run_sample(sample, tape, workspace)
            if expected is not None and row != expected:
                raise SampleError(f"{sample.label}: 다시 받은 결과가 기존 최종 출력과 다릅니다.")
            await replay_sample(sample, folder, workspace, row)
            (folder / "output.json").write_bytes(row)
            counts = {site: tape.counts[site] for site in ("law", "nts")}
            (folder / "counts.json").write_bytes(encode(counts))
            metadata = {"package_version": __version__, "files": file_hashes(folder)}
            (folder / CHECKPOINT).write_bytes(encode(metadata))
            target = fixtures / INPUTS / sample.label
            if target.exists():  # 시작 때 검사에서 탈락한 입력만 잠금 안에서 교체한다.
                target.rename(Path(stage) / "damaged")
            folder.rename(target)
            status = "확정"
        except InputFailure:
            status = "입력 실패"
            raise
        except net.CallBudgetExceeded:
            status = "상한 도달"
            raise
        finally:
            total.update(tape.counts)
            write_progress(sample.label, start, tape.counts, status)


async def record(fixtures, workspace, selected):
    from scripts.network_sample_tape import InputFailure, SampleError

    samples = select_samples()
    total = Counter()
    with recording_lock(fixtures / INPUTS):
        clear_staging(fixtures, samples)
        if has_legacy_recording(fixtures):
            if not (fixtures / OUTPUT).is_file():
                raise SampleError("기존 일괄 녹화의 최종 출력이 없습니다.")
            print(f"기존 일괄 녹화: 확정 {len(selected)}개, 남은 0개", flush=True)
            await replay_all(fixtures, workspace, samples)
            return
        confirmed = set(confirmed_counts(fixtures, samples))
        pending = [sample for sample in selected if sample.label not in confirmed]
        print(f"확정 {len(selected) - len(pending)}개, 남은 {len(pending)}개", flush=True)
        if pending and not os.environ.get("LAW_OC", "").strip():
            raise SampleError("녹화할 때만 환경변수 LAW_OC가 필요합니다.")
        published = {}
        if pending and (fixtures / OUTPUT).is_file():
            rows = json.loads((fixtures / OUTPUT).read_bytes())
            if len(rows) != len(samples):
                raise SampleError("최종 출력과 입력별 확정 파일이 맞지 않습니다.")
            for sample, row in zip(samples, rows):
                if row["tool"] != sample.tool or encode(row["input"]) != encode(sample.args):
                    raise SampleError(f"{sample.label}: 최종 출력과 현재 입력이 다릅니다.")
                published[sample.label] = encode(row)
        consecutive = 0
        last_failure = None
        try:
            for sample in pending:
                print(f"녹화 중 {sample.label}", flush=True)
                try:
                    await record_sample(sample, fixtures, workspace, total, expected=published.get(sample.label))
                except InputFailure as error:
                    print(str(error), flush=True)
                    consecutive += 1
                    last_failure = error
                    if consecutive == 2:
                        raise SampleError(f"연속 두 입력 실패로 녹화를 중단합니다. {error}") from None
                else:
                    consecutive = 0
                    confirmed.add(sample.label)
            if last_failure:
                raise last_failure
            if len(confirmed) == len(samples):
                await replay_all(fixtures, workspace, samples, publish=True)
        finally:
            done = [s.label for s in selected if s.label in confirmed]
            left = [s.label for s in selected if s.label not in done]
            print("선택 중 끝난 입력", ", ".join(done) or "없음")
            print("선택 중 남은 입력", ", ".join(left) or "없음")
            print(f"이번 요청: 법제처 {total['law']}회, 국세청 {total['nts']}회")


def block_connections(event, args):
    if event == "socket.connect":
        raise RuntimeError("오프라인 표본 실행에서는 연결할 수 없습니다.")


def sample_environment(workspace):
    return dict(KOREAN_TAX_MCP_TODAY=DAY, KOREAN_TAX_MCP_DOCS="",
                KOREAN_TAX_MCP_CACHE=str(workspace), KOREAN_TAX_MCP_SOLAR_KEY="",
                UPSTAGE_API_KEY="", KOREAN_TAX_MCP_SOLAR_BASE_URL="",
                KOREAN_TAX_MCP_CACHE_TTL="86400", KOREAN_TAX_MCP_RESP_MAX_CHARS="20000",
                KOREAN_TAX_MCP_LAW_ARTICLE_BUDGET="45", KOREAN_TAX_MCP_TOOL_PROFILE="default",
                KOREAN_TAX_MCP_TOOL_GROUPS="")


# 서버 설정의 정식 이름과 옛 이름이 쓰는 앞머리(korean_tax_mcp.settings.SETTINGS와 시험으로 맞춘다).
# 서버 패키지를 가져오면 고정 환경을 넣기 전에 엔진 캐시가 만들어지므로 여기서는 이름만 쓴다.
SERVER_SETTING_PREFIXES = ("KOREAN_TAX_MCP_", "KTM_", "KTCM_")


def isolate_environment(workspace, environ=None, **extra):
    """녹화 환경의 고정 설정만 남긴다. 셸에 있던 다른 서버 설정(옛 이름 포함)은 지운 뒤 고정값을 넣는다.

    LAW_OC와 LAWCORE_CALL_LOG·LAWCORE_CALL_BUDGET은 녹화 실행에 필요한 인증·기록·상한이라 그대로 둔다.
    """
    environ = os.environ if environ is None else environ
    fixed = {**sample_environment(workspace), **extra}
    for key in list(environ):
        if key not in fixed and key.startswith(SERVER_SETTING_PREFIXES):
            del environ[key]
    environ.update(fixed)
    return environ


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for mode in ("estimate", "record", "replay"):
        group.add_argument("--" + mode, dest="mode", action="store_const", const=mode)
    parser.add_argument("--only", metavar="도구[,도구]", help="지정한 도구의 입력만 녹화하거나 추정")
    parser.add_argument("--per-tool", type=int, metavar="N", help="도구마다 앞에서 N개만 녹화하거나 추정")
    options = parser.parse_args()
    mode = options.mode or "estimate"
    if mode == "replay" and (options.only is not None or options.per_tool is not None):
        parser.error("--replay는 전체 녹화를 대조합니다.")
    try:
        selected = select_samples(options.only, options.per_tool)
    except ValueError as error:
        parser.error(str(error))
    if mode != "record":
        sys.addaudithook(block_connections)
        os.environ["LAW_OC"] = "offline-sample"
    # 독립 실행 프로세스에서 서버를 가져오기 전에 개인 문서·모델·시계·캐시를 격리한다.
    sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
    with TemporaryDirectory() as work:
        workspace = Path(work)
        isolate_environment(workspace)
        from korean_tax_mcp.lawcore.calls import CallBudgetExceeded
        from scripts.network_sample_tape import SampleError

        action = {"estimate": estimate, "record": record, "replay": replay_all}[mode]
        try:
            asyncio.run(action(FIXTURES, workspace, selected))
        except (CallBudgetExceeded, SampleError) as error:
            raise SystemExit(str(error)) from None
        except Exception:
            # 라이브러리 예외는 요청 주소·본문·개인 파일 경로를 담을 수 있다.
            raise SystemExit("표본 처리 실패. 입력별 진행 기록과 녹화 파일을 확인하세요.") from None


if __name__ == "__main__":
    main()
