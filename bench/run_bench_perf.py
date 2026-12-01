"""Measure ten MCP tools against the live APIs with isolated caches."""
import hashlib
import json
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from korean_tax_mcp import law, net, ntis, server

LAW = {"law_name": "법인세법", "as_of": "20251231"}
STATEMENT = "내국법인은 각 사업연도의 소득에 대한 법인세를 납부할 의무가 있다."
CASES = {
    "law_article": dict(LAW, article="제4조"),
    "find_article": {"keyword": "부당행위계산 부인", "as_of": LAW["as_of"]},
    "research_issue": {"law_name": "법인세법", "article": "제52조", "period": "2025", "tax": "법인", "n": 3},
    "article_addenda": {"law_name": "법인세법", "article": "제52조", "n": 3},
    "search_tax_rulings": {"query": "업무무관 가지급금 인정이자", "n": 3},
    "get_tax_ruling": {"id": "000000000000089528"},
    "verify_statement": dict(LAW, article="제4조", statement=STATEMENT),
    "judge_options": dict(LAW, articles=["제3조", "제4조"], statements=[STATEMENT]),
    "timing_rules": {"tax": "법인"},
    "interest_income_guide": {"year": 2025, "income_type": "예금 이자"},
}


def request_label(req):
    if req.data:
        params = parse_qs(req.data.decode())
        action = params["actionId"][0]
        payload = json.loads(params["paramData"][0])
        detail = next((payload[k] for k in ("schVcb", "ntstSysClCd", "rgtYr") if k in payload), "")
        return f"{action}/{detail}".rstrip("/")
    # Only keep allowlisted fields. The full URL carries credentials.
    params = parse_qs(urlsplit(req.full_url).query)
    return "/".join(params[k][0] for k in ("target", "query", "page", "MST", "JO") if k in params)


def main():
    original = net.urllib.request.urlopen
    lock = threading.Lock()

    for name, args in CASES.items():
        law.clear_caches()
        net.reset()
        for cache in (ntis.laws, ntis._rules, ntis._standards):
            cache.cache_clear()
        with TemporaryDirectory(prefix="ktm-ntis-") as cache_dir, patch.object(ntis, "CACHE", Path(cache_dir)):
            for call in ("first", "second"):
                trace = []
                start = time.monotonic()

                def opened(req, **kwargs):
                    with lock:
                        trace.append([round(time.monotonic() - start, 3), request_label(req)])
                    return original(req, **kwargs)

                with patch.object(net.urllib.request, "urlopen", opened):
                    result = getattr(server, name)(**args)
                seconds = round(time.monotonic() - start, 4)
                encoded = json.dumps(result, ensure_ascii=False, sort_keys=True).encode()
                print(json.dumps({
                    "tool": name, "call": call, "seconds": seconds, "requests": len(trace),
                    "trace": trace, "error": "error" in result, "partial": "부분 결과" in result,
                    "output_sha256": hashlib.sha256(encoded).hexdigest(),
                }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
