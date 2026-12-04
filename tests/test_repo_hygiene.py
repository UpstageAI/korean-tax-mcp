import os
from pathlib import Path, PurePosixPath
import re
import subprocess

import pytest


_TRACK_LABEL = re.compile(
    r"(?<![a-z0-9])track[-_.]?(?:[a-z][0-9]*|[0-9]+)(?![a-z0-9])",
    re.IGNORECASE | re.ASCII,
)
_LOCAL_PATH = re.compile(
    r"(?i:\bfile://)|(?<![\w./~-])"
    r"(?:/(?:Users|home)/|(?:/(?:private/)?tmp|~/work)(?![\w-]|\.\w))"
)
_WORK_ORDER = re.compile(r"[가-힣]+-[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]+")
_ORG_DIRECTORY = re.compile(r"(?<![\w.-])\.조직/")
# Public guidance also names reviewers. Look for the review action and
# development context together on the same line.
_REVIEW_ROLE = re.compile(
    r"(?<!\w)(?:[가-힣]*본부장?|감독관|총괄)(?:에서|의|이|가)?\s+"
    r"(?:확인|검토|검수|검증|시험\s+통과)"
)
_DEVELOPMENT_CONTEXT = re.compile(
    r"구현\s+(?i:Codex)\b|(?i:\bCodex)\s+구현|구현\s+순서|보류\s+세트"
)


def _repository_files(root: Path) -> list[str]:
    if (root / ".git").exists():
        try:
            tracked = subprocess.check_output(
                ["git", "ls-files", "-z"], cwd=root, stderr=subprocess.DEVNULL
            )
        except (FileNotFoundError, subprocess.CalledProcessError):
            pass
        else:
            return [os.fsdecode(name) for name in tracked.split(b"\0") if name]

    files = []
    for directory, subdirectories, filenames in os.walk(root):
        if ".git" in subdirectories:
            subdirectories.remove(".git")
        for name in filenames:
            files.append((Path(directory) / name).relative_to(root).as_posix())
    return files


def _is_public_markdown(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return path.endswith(".md") and (len(parts) == 1 or parts[0] == "docs")


def _is_internal_artifact(path: str) -> bool:
    return any(
        part.startswith(".pytest-") or _TRACK_LABEL.search(part)
        for part in PurePosixPath(path).parts
    )


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_audit_trackA.py", True),
        ("docs/TRACK-B12/summary.md", True),
        ("docs/track_02-summary.md", True),
        ("docs/track.c/report.md", True),
        ("docs/track12.md", True),
        ("tests/.pytest-verification-output", True),
        ("tests/test_tracking.py", False),
        ("docs/track_changes.md", False),
        ("docs/soundtrackA.md", False),
    ],
)
def test_internal_artifact_path_matching(path: str, expected: bool):
    assert _is_internal_artifact(path) == expected


def test_repository_has_no_internal_artifacts():
    root = Path(__file__).resolve().parents[1]
    violations = [path for path in _repository_files(root) if _is_internal_artifact(path)]

    assert not violations, "Repository contains internal artifacts:\n" + "\n".join(
        sorted(violations)
    )


def _internal_reference(line: str) -> str | None:
    if _LOCAL_PATH.search(line):
        return "local path"
    if _WORK_ORDER.search(line):
        return "work order"
    if _ORG_DIRECTORY.search(line) or (
        _REVIEW_ROLE.search(line) and _DEVELOPMENT_CONTEXT.search(line)
    ):
        return "internal workflow"
    return None


@pytest.mark.parametrize(
    "path",
    [
        PurePosixPath("/", "Users", "example", "memo"),
        PurePosixPath("/", "home", "example", "memo"),
        PurePosixPath("~", "work", "memo"),
        PurePosixPath("/", "private", "tmp"),
        PurePosixPath("/", "tmp", "memo"),
        f"file://{PurePosixPath('/', 'opt', 'memo')}",
    ],
)
def test_document_rejects_local_paths(path):
    assert _internal_reference(f"[문서]({path})") == "local path"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("-".join(("요청", "2000", "01", "01", "123")), "work order"),
        ("담당본부 확인과 구현 순서", "internal workflow"),
        ("담당본부 검토용 보류 세트", "internal workflow"),
        ("구현 Codex · 감독관 시험 통과", "internal workflow"),
        ("Codex 구현, 총괄 검증", "internal workflow"),
        ("결과를 `.조직/예시`에 저장한다.", "internal workflow"),
        ("재난안전대책본부 확인과 대응 순서", None),
        ("조사본부 검토용 자료와 근로감독관의 조사 결과", None),
        ("감독관 시험 통과 후 임용한다.", None),
        ("Codex 사용 안내는 담당본부 검토를 거쳤다.", None),
        ("담당 부서가 총괄 검증하고 조직/업무 안내에 게시한다.", None),
        ("[사용 안내](https://example.org/tmp/guide)", None),
        ("[사용 안내](docs/tmp/guide.md)", None),
    ],
)
def test_document_reference_matching(line, expected):
    assert _internal_reference(line) == expected


def _public_document_violations(root: Path) -> list[str]:
    violations = []
    for path in _repository_files(root):
        if not _is_public_markdown(path):
            continue
        document = root / path
        try:
            document.lstat()
        except FileNotFoundError:
            # The index still lists an unstaged deletion. A dangling link has
            # its own directory entry and will still fail the read below.
            continue
        lines = document.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, 1):
            reason = _internal_reference(line)
            if reason:
                violations.append(f"{path}:{number} ({reason})")
    return violations


def test_user_guide_is_checked_by_content(tmp_path):
    guide = tmp_path / "docs" / "REPORT_민원.md"
    guide.parent.mkdir()
    instructions = "조사본부 검토를 거쳐 민원인에게 회신합니다.\n"
    guide.write_text(instructions, encoding="utf-8")
    assert _public_document_violations(tmp_path) == []
    guide.write_text(instructions + "Codex 구현, 총괄 검증\n", encoding="utf-8")
    assert _public_document_violations(tmp_path) == [
        f"{guide.relative_to(tmp_path).as_posix()}:2 (internal workflow)"
    ]


def test_public_markdown_has_no_local_paths_or_work_orders():
    root = Path(__file__).resolve().parents[1]
    violations = _public_document_violations(root)
    assert not violations, "Public documents contain internal references:\n" + "\n".join(
        sorted(violations)
    )
