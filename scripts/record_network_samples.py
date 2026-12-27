"""네트워크 도구 표본. 기본은 오프라인 횟수 추정, --record는 승인 뒤 실조회, --replay는 녹화 대조."""
import argparse
import asyncio
import json
import os
import sys
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
OUTPUT = "recorded_outputs.json"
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
    "search_local_documents": [{"query": "comparability analysis", "k": 2}, {"query": "무형자산", "k": 2}],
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


async def run(mode, fixtures, workspace):
    from korean_tax_mcp import law, net, ntis, tribunal
    from korean_tax_mcp.server import mcp
    from network_sample_tape import SampleTape, check_clean

    directory = fixtures / "recorded"
    outputs = []
    total = Counter()
    if mode == "estimate":
        from network_sample_fake import estimate_response
        transport = estimate_response()
    else:
        transport = net.request if mode == "record" else None
    for name, cases in SAMPLES.items():
        for number, args in enumerate(cases, 1):
            label = f"{name}-{number}"
            law.clear_caches()
            for cached in (ntis.laws, ntis._standards, ntis._rules, ntis.treaties):
                cached.cache_clear()
            tribunal._BILL.clear()
            tape = SampleTape(mode, directory, label, transport)
            with ExitStack() as stack:
                stack.enter_context(patch.object(net, "request", tape.request))
                stack.enter_context(patch.object(ntis, "CACHE", workspace / label))
                if mode != "record":
                    stack.enter_context(patch("urllib.request.urlopen", side_effect=tape.unexpected_http))
                    stack.enter_context(patch.object(ntis, "time", SimpleNamespace(time=time.time, sleep=lambda _: None)))
                result = await mcp.call_tool(name, args)
                tape.finish()
            if mode == "estimate":
                print(label, json.dumps(args, ensure_ascii=False), tape.counts["law"], tape.counts["nts"], sep="\t")
                total.update(tape.counts)
            else:
                row = {"tool": name, "input": args, "result": result.model_dump(mode="json", by_alias=True)}
                check_clean(encode(row))
                outputs.append(row)
    if mode == "estimate":
        print("합계", total["law"], total["nts"], sep="\t")
    return encode(outputs)


def block_connections(event, args):
    if event == "socket.connect":
        raise RuntimeError("오프라인 표본 실행에서는 연결할 수 없습니다.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for mode in ("estimate", "record", "replay"):
        group.add_argument("--" + mode, dest="mode", action="store_const", const=mode)
    mode = parser.parse_args().mode or "estimate"
    if mode == "record" and not os.environ.get("LAW_OC", "").strip():
        raise SystemExit("녹화할 때만 환경변수 LAW_OC가 필요합니다.")
    if mode != "record":
        sys.addaudithook(block_connections)
        os.environ["LAW_OC"] = "offline-sample"
    # 독립 실행 프로세스에서 서버를 가져오기 전에 개인 문서·모델·시계·캐시를 격리한다.
    sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
    with TemporaryDirectory() as work:
        workspace = Path(work)
        os.environ.update(KOREAN_TAX_MCP_TODAY=DAY, KOREAN_TAX_MCP_DOCS="",
                          KOREAN_TAX_MCP_CACHE=str(workspace), KOREAN_TAX_MCP_SOLAR_KEY="",
                          UPSTAGE_API_KEY="", KOREAN_TAX_MCP_SOLAR_BASE_URL="",
                          KOREAN_TAX_MCP_CACHE_TTL="86400", KOREAN_TAX_MCP_RESP_MAX_CHARS="20000",
                          KOREAN_TAX_MCP_LAW_ARTICLE_BUDGET="45", KOREAN_TAX_MCP_TOOL_PROFILE="default",
                          KOREAN_TAX_MCP_TOOL_GROUPS="")
        if mode == "estimate":
            asyncio.run(run(mode, FIXTURES, workspace))
        elif mode == "replay":
            actual = asyncio.run(run(mode, FIXTURES, workspace))
            compare(FIXTURES, actual)
        else:
            if (FIXTURES / OUTPUT).exists() or (FIXTURES / "recorded").exists():
                raise SystemExit("기존 녹화 파일이 있습니다.")
            with TemporaryDirectory(dir=FIXTURES) as stage:
                staged = Path(stage)
                (staged / "recorded").mkdir()
                (staged / OUTPUT).write_bytes(asyncio.run(run(mode, staged, workspace / "record")))
                sys.addaudithook(block_connections)
                compare(staged, asyncio.run(run("replay", staged, workspace / "replay")))
                # 기존 파일을 덮어쓰지 않고, 두 번째 이동이 실패하면 첫 번째도 되돌린다.
                os.link(staged / OUTPUT, FIXTURES / OUTPUT)
                try:
                    (staged / "recorded").rename(FIXTURES / "recorded")
                except BaseException:
                    (FIXTURES / OUTPUT).unlink()
                    raise


def compare(fixtures, actual):
    expected = (fixtures / OUTPUT).read_bytes()
    if actual != expected:
        for old, new in zip(json.loads(expected), json.loads(actual)):
            if encode(old) != encode(new):
                raise SystemExit(f"도구 출력 바이트 불일치: {new['tool']} {new['input']}")
        raise SystemExit("도구 표본 수 또는 JSON 바이트 불일치")
    print("녹화 도구 출력 바이트 일치")


if __name__ == "__main__":
    main()
