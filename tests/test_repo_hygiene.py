import os
from pathlib import Path, PurePosixPath
import re
import subprocess

import pytest


_TRACK_LABEL = re.compile(
    r"(?<![a-z0-9])track[-_.]?(?:[a-z][0-9]*|[0-9]+)(?![a-z0-9])",
    re.IGNORECASE | re.ASCII,
)


def _repository_files(root: Path) -> list[str]:
    if (root / ".git").exists():
        try:
            tracked = subprocess.check_output(
                ["git", "ls-files", "-z"], cwd=root, stderr=subprocess.DEVNULL
            )
            deleted = subprocess.check_output(
                ["git", "ls-files", "--deleted", "-z"],
                cwd=root,
                stderr=subprocess.DEVNULL,
            )
        except (FileNotFoundError, subprocess.CalledProcessError):
            pass
        else:
            # A pending working-tree deletion can still be listed in the index.
            deleted_paths = set(deleted.split(b"\0"))
            return [
                os.fsdecode(name)
                for name in tracked.split(b"\0")
                if name not in deleted_paths
            ]

    files = []
    for directory, subdirectories, filenames in os.walk(root):
        if ".git" in subdirectories:
            subdirectories.remove(".git")
        for name in filenames:
            files.append((Path(directory) / name).relative_to(root).as_posix())
    return files


def _is_internal_artifact(path: str) -> bool:
    return any(
        part == ".pytest-verification-output" or _TRACK_LABEL.search(part)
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
