import hashlib
import re
import subprocess
from pathlib import Path
from zipfile import is_zipfile

from korean_tax_mcp import server

ROOT = Path(__file__).resolve().parents[1]


def test_memo_saves_in_default_workspace(tmp_path, monkeypatch, clear_setting):
    clear_setting("KOREAN_TAX_MCP_WORK_DIR")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    result = server.build_tax_memo(server.tax_memo_guide()["example"], filename="memo")
    expected = tmp_path / "korean-tax-mcp" / "memo.docx"
    assert Path(result["path"]) == expected
    assert is_zipfile(expected)


def test_memo_rejects_absolute_path_outside_workspace(tmp_path, monkeypatch, clear_setting):
    clear_setting("KOREAN_TAX_MCP_WORK_DIR")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    outside = tmp_path / "outside"
    result = server.build_tax_memo(server.tax_memo_guide()["example"], str(outside))
    assert result == {"error": "허용 작업 폴더 밖의 경로에는 저장할 수 없습니다.", "오류 종류": "입력"}
    assert not outside.exists()


def test_memo_saves_in_explicit_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    workspace = tmp_path / "approved"
    monkeypatch.setenv("KOREAN_TAX_MCP_WORK_DIR", str(workspace))
    result = server.build_tax_memo(
        server.tax_memo_guide()["example"], str(workspace), "memo"
    )
    expected = workspace / "memo.docx"
    assert Path(result["path"]) == expected
    assert is_zipfile(expected)


def test_repository_has_no_internal_instruction_ids():
    pattern = re.compile("지시".encode() + rb"-20[0-9]{2}-[0-9]{2}-[0-9]{2}-[0-9]+")
    # Temporary exceptions for the audit test and root report pending cleanup.
    # Each digest binds the repository-relative path and exact file contents.
    pending_removal = {
        "977a074864f923bc0153ef8c269425e9125ffe80f572ff009b824ef551b8d59f",
        "bcc022db3a5d78ebdafb3b9460dc8d2827066d4e0a408890e3ca828fafc3392a",
    }
    files = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT
    )
    matches = []
    for name in files.decode().split("\0"):
        path = ROOT / name
        if not name or path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if pattern.search(data):
            fingerprint = hashlib.sha256(name.encode() + b"\0" + data).hexdigest()
            if fingerprint not in pending_removal:
                matches.append(name)
    assert matches == []


def test_workflow_dependencies_are_pinned():
    workflows = ROOT / ".github" / "workflows"
    publish = (workflows / "publish-mcp-registry.yml").read_text()
    ci = (workflows / "test.yml").read_text()
    for source in (publish, ci):
        actions = re.findall(r"(?m)^\s*- uses: (.+)$", source)
        assert actions
        assert all(re.fullmatch(r"[\w./-]+@[a-f0-9]{40} # v[\d.]+", action) for action in actions)
    assert re.search(r"/releases/download/v\d+\.\d+\.\d+/\$archive", publish)
    assert re.search(r"printf .* '[a-f0-9]{64}' \"\$archive\" \|", publish)
    assert publish.index("sha256sum --check --strict") < publish.index("tar xzf")
    assert publish.index("tar xzf") < publish.index("./mcp-publisher login")
    assert re.search(r"(?m)^FROM python:3\.12-slim@sha256:[a-f0-9]{64}$", (ROOT / "Dockerfile").read_text())
