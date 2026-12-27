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
    def __init__(self, mode, directory, label, transport):
        self.mode = mode
        self.directory = Path(directory)
        self.manifest = self.directory / f"{label}.json"
        self.transport = transport
        self.counts = Counter()
        self.entries = defaultdict(deque)
        self.failed = False
        self.lock = Lock()
        if mode == "replay":
            for row in json.loads(self.manifest.read_bytes()):
                key = (row["site"], row["method"], row["url"], row["body"])
                self.entries[key].extend(row["responses"])

    def unexpected_http(self, *args, **kwargs):
        self.failed = True
        raise RuntimeError("오프라인 실행에서 HTTP 연결을 시도했습니다.")

    def request(self, req, *, site, **options):
        try:
            key = request_key(req, site)
            with self.lock:
                self.counts[site] += 1
                if self.mode == "replay":
                    digest = self.entries[key].popleft()
            if self.mode == "replay":
                if not re.fullmatch("[0-9a-f]{64}", digest):
                    raise ValueError("응답 파일 이름 오류")
                data = (self.directory / f"{digest}.bin").read_bytes()
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("응답 바이트 불일치")
                return data
            raw = self.transport(req, site=site, **options)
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
        except Exception:
            # 도구가 조회 오류를 결과 안에 담아도 녹화·재생 전체가 실패해야 한다.
            self.failed = True
            raise RuntimeError("표본 요청 또는 응답을 확인하지 못했습니다.") from None

    def finish(self):
        if self.failed:
            raise RuntimeError(f"{self.manifest.stem}: 전송 실패 또는 녹화와 다른 요청")
        if self.mode == "replay" and any(self.entries.values()):
            raise ValueError(f"{self.manifest.stem}: 사용하지 않은 응답이 있습니다.")
        if self.mode == "record":
            rows = [dict(site=site, method=method, url=url, body=body, responses=list(responses))
                    for (site, method, url, body), responses in sorted(self.entries.items())]
            self.manifest.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
