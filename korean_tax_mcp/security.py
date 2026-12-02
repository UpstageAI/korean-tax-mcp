"""Local workspace and HTTP transport policy."""
import os
from contextvars import ContextVar
from pathlib import Path
from secrets import compare_digest

HTTP_MODE = ContextVar("http_mode", default=False)
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


def workspace_path(path, *, allow_local_absolute=False):
    if HTTP_MODE.get():
        raise ValueError("HTTP 모드에서는 서버 파일 경로를 사용할 수 없습니다")
    configured = os.environ.get("KTM_WORK_DIR")
    requested = Path(path)
    if allow_local_absolute and not configured and requested.is_absolute():
        return requested.resolve()
    root = Path(configured or ".").expanduser().resolve()
    if not configured and root.parent == root:
        root = (Path.home() / "korean-tax-mcp").resolve()
    resolved = (root / requested.expanduser()).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("허용 작업 폴더 밖의 경로입니다")
    return resolved


def bounded_read(stream, limit=MAX_RESPONSE_BYTES):
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("입력 크기 상한을 초과했습니다")
    return data


def http_app(mcp, host):
    from mcp.server.transport_security import TransportSecuritySettings
    from starlette.responses import Response

    token = os.environ.get("KTM_HTTP_TOKEN", "").strip()
    allowed_hosts = os.environ.get("KTM_HTTP_HOSTS", "")
    origins = os.environ.get("KTM_HTTP_ORIGINS", "")
    loopback = host in {"127.0.0.1", "localhost", "::1"}
    hosts = [part.strip() for part in allowed_hosts.split(",") if part.strip()]
    if not loopback and (not token or not hosts):
        raise ValueError("외부 바인딩에는 KTM_HTTP_TOKEN 및 KTM_HTTP_HOSTS 설정이 필요합니다")
    if loopback:
        hosts += ["127.0.0.1", "127.0.0.1:*", "localhost", "localhost:*", "[::1]", "[::1]:*"]
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=[part.strip() for part in origins.split(",") if part.strip()],
    )
    app = mcp.streamable_http_app(streamable_http_path="/mcp", host=host, transport_security=security)
    authorization = ("Bearer " + token).encode()

    async def authenticated(scope, receive, send):
        if scope["type"] != "http":
            await app(scope, receive, send)
            return
        headers = [value for name, value in scope["headers"] if name == b"authorization"]
        if token and (len(headers) != 1 or not compare_digest(headers[0], authorization)):
            response = Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})
            await response(scope, receive, send)
            return
        reset = HTTP_MODE.set(True)
        try:
            await app(scope, receive, send)
        finally:
            HTTP_MODE.reset(reset)

    return authenticated
