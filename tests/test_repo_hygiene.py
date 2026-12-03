import os
from pathlib import Path, PurePosixPath
import re
import subprocess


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


def test_repository_has_no_internal_artifacts():
    root = Path(__file__).resolve().parents[1]
    track_label = re.compile(r"(?<![A-Za-z0-9])track[a-z](?![A-Za-z])", re.IGNORECASE)
    violations = []
    for path in _repository_files(root):
        filename = PurePosixPath(path).name
        if (
            filename == ".pytest-verification-output"
            or track_label.search(filename)
        ):
            violations.append(path)

    assert not violations, "Repository contains internal artifacts:\n" + "\n".join(
        sorted(violations)
    )
