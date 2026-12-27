"""확정한 입력은 새 프로세스에서 녹화 당시 환경으로 재생한다."""
import hashlib
import json
import shutil
import subprocess
import sys

import pytest

from scripts import pack_recorded_samples as packed
from scripts import record_network_samples as recorder
from scripts.network_sample_tape import SampleError, SampleTape

ROOT = packed.RECORDED
LABELS = sorted(packed.catalog(ROOT))


def run(label, root, *options):
    return subprocess.run([sys.executable, "-m", "scripts.replay_recorded_samples", label,
                           "--root", str(root), *options], cwd=recorder.ROOT,
                          text=True, encoding="utf-8", capture_output=True)


@pytest.mark.parametrize("label", LABELS)
def test_replay_bytes(label, request):
    result = run(label, ROOT)
    assert result.returncode == 0, result.stderr + result.stdout
    request.node.user_properties.append(("recorded_replay", result.stdout.strip()))


def test_recorded_files_are_public_and_complete():
    expected = {ROOT / "catalog.json"}
    hashes = set()
    for label in LABELS:
        folder = ROOT / "inputs" / label
        manifest = folder / f"{label}.json"
        hashes.update(packed.response_hashes(manifest.read_bytes()))
        expected.update(folder / name for name in packed.names(label))
    expected.update(ROOT / "responses" / f"{digest}.gz" for digest in hashes)
    paths = list(ROOT.rglob("*"))
    assert not any(path.is_symlink() for path in paths)
    assert {path for path in paths if path.is_file()} == expected
    for path in sorted(expected):
        if path.suffix == ".gz":
            raw = packed.read_response(ROOT, path.stem)
            assert hashlib.sha256(raw).hexdigest() == path.stem
        else:
            raw = path.read_bytes()
        packed.check_public(raw)


@pytest.fixture
def copy_of_recording(tmp_path):
    label = "search_tax_rulings-1"
    root = shutil.copytree(ROOT, tmp_path / "recorded")
    return label, root, root / "inputs" / label


def test_changed_byte_and_output_only_update(copy_of_recording):
    label, root, folder = copy_of_recording
    output = folder / "output.json"
    saved = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert saved[output].endswith(b"\n")
    output.write_bytes(saved[output][:-1] + b" ")
    result = run(label, root)
    assert result.returncode != 0 and "도구 출력 바이트 불일치" in result.stderr
    assert output.read_bytes() != saved[output]
    updated = run(label, root, "--update-output")
    assert updated.returncode == 0, updated.stderr
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == saved


def test_missing_request_blocks_replay_and_update(copy_of_recording):
    label, root, folder = copy_of_recording
    manifest = folder / f"{label}.json"
    rows = json.loads(manifest.read_bytes())
    rows.pop()
    manifest.write_bytes(recorder.encode(rows))
    output = folder / "output.json"
    before = output.read_bytes()
    for options in ((), ("--update-output",)):
        result = run(label, root, *options)
        assert result.returncode != 0 and "녹화에 없는 요청" in result.stderr
        assert before == output.read_bytes()


def test_extra_response_allowed_only_in_confirmed_replay(copy_of_recording):
    label, root, folder = copy_of_recording
    original = run(label, root)
    assert original.returncode == 0, original.stderr
    unused = int(original.stdout.strip().split()[-1].removesuffix("개"))
    manifest = folder / f"{label}.json"
    rows = json.loads(manifest.read_bytes())
    rows[0]["responses"].append(rows[0]["responses"][0])
    manifest.write_bytes(recorder.encode(rows))
    result = run(label, root)
    assert result.returncode == 0, result.stderr
    assert f"{label} 미사용 응답 {unused + 1}개" in result.stdout
    strict = SampleTape("replay", folder, label, None)
    with pytest.raises(SampleError, match="사용하지 않은 응답"):
        strict.finish()
