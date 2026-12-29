"""도구 입력 하나의 HTTP 요청과 응답을 기록하고, 요청 순서가 바뀌어도 같은 바이트를 돌려준다."""
import hashlib
import json
import os
import re
from collections import Counter, defaultdict, deque
from pathlib import Path
from threading import Lock
from urllib.parse import unquote_plus, urlsplit, urlunsplit

from korean_tax_mcp import _mask_oc
from korean_tax_mcp.lawcore import calls


class SampleError(RuntimeError):
    """요청 주소·응답 본문 없이 표시할 수 있는 녹화 오류."""


class InputFailure(SampleError):
    """이 입력의 전송이 실패했거나 도구가 오류 결과를 반환했다."""


# 도구 결과에서 오류를 알리는 칸 이름. 녹화 확인과 출력 갱신 확인이 같은 목록을 쓴다.
ERROR_KEYS = ("error", "오류 종류", "error_kind")


def check_result(label, result):
    """MCP 오류 표시와 구조화된 결과·텍스트 JSON의 최상위 오류 칸을 확인한다."""
    texts = [part["text"] for part in result.get("content", []) if part.get("type") == "text"]
    payloads = [result.get("structuredContent"), result]
    for text in texts:
        try:
            payloads.append(json.loads(text))
        except ValueError:
            pass
    message = None
    for payload in payloads:
        if isinstance(payload, dict):
            for key in ERROR_KEYS:
                if key in payload:
                    detail = payload[key]
                    if isinstance(detail, dict):
                        detail = detail.get("message")
                    if key != "error" and isinstance(payload.get("message"), str):
                        detail = payload["message"]
                    message = detail if isinstance(detail, str) and detail.strip() else key
                    break
        if message is not None:
            break
    if message is None:
        if not result.get("isError"):
            return
        message = next((s for s in texts if s.strip()), "MCP isError")
    line = _mask_oc(message.strip().splitlines()[0])
    try:
        check_clean(line.encode())
    except ValueError:
        line = "인증 정보가 포함된 오류"
    raise InputFailure(f"{label}: 도구 오류 — {line[:240]}")


def check_clean(raw):
    """주소·JSON 이스케이프를 풀어서도 인증 정보가 남아 있으면 쓰기 전에 멈춘다."""
    text = raw.decode(json.detect_encoding(raw))
    try:
        decoded = json.dumps(json.loads(text), ensure_ascii=False)
    except ValueError:
        decoded = text
    secret = os.environ.get("LAW_OC", "").strip()
    for view in (text, decoded):
        for candidate in (view, unquote_plus(view)):
            if (secret and secret in candidate) or _mask_oc(candidate, literal=False) != candidate:
                raise ValueError("인증 정보가 남아 있어 녹화를 중단합니다.")


def safe_response(raw):
    encoding = json.detect_encoding(raw)
    text = raw.decode(encoding)
    clean = _mask_oc(text, literal=False)
    data = raw if text == clean else clean.encode(encoding)
    check_clean(data)
    return data


def request_key(req, site):
    url = urlsplit(req.full_url)
    hosts = {"law": "www.law.go.kr", "nts": "taxlaw.nts.go.kr"}
    if site not in hosts or url.scheme != "https" or url.netloc != hosts[site]:
        raise ValueError("표본 범위 밖 사이트입니다.")
    query = "&".join(part for part in url.query.split("&")
                     if unquote_plus(part.partition("=")[0]).lower() != "oc")
    address = urlunsplit((url.scheme, url.netloc, url.path, query, ""))
    key = (site, req.get_method(), address, (req.data or b"").decode("ascii"))
    check_clean(json.dumps(key, ensure_ascii=False).encode())
    return key


class SampleTape:
    def __init__(self, mode, directory, label, transport, *, read_response=None, allow_unused=False):
        self.mode = mode
        self.directory = Path(directory)
        self.manifest = self.directory / f"{label}.json"
        self.transport = transport
        self.read_response = read_response
        self.allow_unused = allow_unused
        self.counts = Counter()
        self.entries = defaultdict(deque)
        self.failure = None
        self.lock = Lock()
        if mode == "replay":
            for row in json.loads(self.manifest.read_bytes()):
                key = (row["site"], row["method"], row["url"], row["body"])
                self.entries[key].extend(row["responses"])

    def unexpected_http(self, *args, **kwargs):
        self.failure = SampleError("오프라인 실행에서 연결을 시도했습니다.")
        raise self.failure

    def record_attempt(self, site, req):
        # net.request 안의 재시도마다 호출된다. 상한에 막힌 시도는 전송 횟수에서 빠진다.
        with self.lock:
            if self.failure:
                raise self.failure
            calls.attempt(site, req)
            self.counts[site] += 1

    def request(self, req, *, site, **options):
        if self.failure:
            raise self.failure
        try:
            key = request_key(req, site)
            with self.lock:
                if self.mode == "estimate":
                    self.counts[site] += 1
                if self.mode == "replay":
                    if self.allow_unused and not self.entries[key]:
                        raise SampleError(f"{self.manifest.stem}: 녹화에 없는 요청")
                    digest = self.entries[key].popleft()
            if self.mode == "replay":
                if not re.fullmatch("[0-9a-f]{64}", digest):
                    raise ValueError("응답 파일 이름 오류")
                data = (self.read_response(digest) if self.read_response is not None
                        else (self.directory / f"{digest}.bin").read_bytes())
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("응답 바이트 불일치")
                return data
            try:
                raw = self.transport(req, site=site, **options)
            except calls.CallBudgetExceeded:
                raise
            except Exception:
                raise InputFailure(f"{self.manifest.stem}: 전송 실패") from None
            if self.mode == "estimate":
                return raw
            data = safe_response(raw)
            if site == "nts" and data != raw:
                # 국세청 클라이언트는 응답을 디스크에 캐시한다.
                raise ValueError("인증 정보가 있는 국세청 응답")
            digest = hashlib.sha256(data).hexdigest()
            with self.lock:
                blob = self.directory / f"{digest}.bin"
                if not blob.exists():
                    blob.write_bytes(data)
                self.entries[key].append(digest)
            return raw  # 실조회 도구에는 원래 바이트를 주어 실제 출력을 기준으로 삼는다.
        except calls.CallBudgetExceeded as error:
            self.failure = error
            raise
        except Exception as error:
            # 도구가 오류를 출력 안에 담더라도 실패 원인을 입력 경계까지 전달한다.
            with self.lock:
                if self.failure is None:
                    self.failure = (error if isinstance(error, SampleError) else
                                    SampleError(f"{self.manifest.stem}: 녹화와 다른 요청·응답 또는 저장 실패"))
            raise self.failure from None

    def finish(self):
        if self.failure:
            raise self.failure
        if self.mode == "replay" and not self.allow_unused and any(self.entries.values()):
            raise SampleError(f"{self.manifest.stem}: 사용하지 않은 응답이 있습니다.")
        if self.mode == "record":
            rows = [dict(site=site, method=method, url=url, body=body, responses=list(responses))
                    for (site, method, url, body), responses in sorted(self.entries.items())]
            self.manifest.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
