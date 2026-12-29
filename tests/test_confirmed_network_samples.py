"""확정한 입력은 새 프로세스에서 녹화 당시 환경으로 재생한다."""
import hashlib
import json
import shutil
import subprocess
import sys

import pytest

from scripts import pack_recorded_samples as packed
from scripts import record_network_samples as recorder
from scripts.network_sample_tape import InputFailure, SampleError, SampleTape
from scripts.replay_recorded_samples import check_update

ROOT = packed.RECORDED
LABELS = sorted(packed.catalog(ROOT))
# 재생에서 쓰지 않는 녹화 응답 수(2026-12-29 기준). 직렬·-n 8 반복 실행에서 매번 같았다.
# 코드가 녹화 때보다 요청을 덜 보내면 늘어난다. 작은 최적화(검색 한두 쪽)는 다시 녹화하지 않아도 되게
# 입력마다 2개까지 여유를 두고, 그보다 늘면 녹화가 코드와 멀어진 것으로 보고 실패한다.
# 7판에서 article_addenda-1은 사건일 주변의 본문을 비교해 조 단건 11개를 덜 쓴다.
# research_issue-1의 4개는 사건일 창과 별개다. 연혁 검색이 제명 경계를 지나면 뒤쪽 검색을 멈춘다.
# law_article-1은 빈 캐시에서 시행규칙 11개 조를 단건으로 읽어 녹화된 시행규칙 전문 1개를 쓰지 않는다.
UNUSED_BASELINE = {"article_addenda-1": 16, "article_history-1": 5, "find_article-1": 2,
                   "law_article-1": 24, "research_issue-1": 4, "verify_statement-1": 5}
UNUSED_SLACK = 2


def run(label, root, *options):
    return subprocess.run([sys.executable, "-m", "scripts.replay_recorded_samples", label,
                           "--root", str(root), *options], cwd=recorder.ROOT,
                          text=True, encoding="utf-8", capture_output=True)


@pytest.mark.parametrize("label", LABELS)
def test_replay_bytes(label, request):
    result = run(label, ROOT)
    assert result.returncode == 0, result.stderr + result.stdout
    summary = result.stdout.strip()
    request.node.user_properties.append(("recorded_replay", summary))
    check_unused(label, summary)


def check_unused(label, summary):
    unused = int(summary.split()[-1].removesuffix("개"))
    base = UNUSED_BASELINE.get(label, 0)
    assert unused <= base + UNUSED_SLACK, (
        f"{label}: 쓰지 않은 녹화 응답이 {unused}개로 상한 {base + UNUSED_SLACK}개(기준 {base}개 + 여유 "
        f"{UNUSED_SLACK}개)를 넘었습니다. 코드가 녹화 때보다 요청을 덜 보냅니다. 승인을 받아 이 입력을 다시 "
        f"녹화하고(scripts.record_network_samples --record) 묶음을 다시 만든 뒤 UNUSED_BASELINE을 새 값으로 고치세요.")


def test_unused_bound_allows_slack_then_asks_to_rerecord():
    limit = UNUSED_BASELINE["law_article-1"] + UNUSED_SLACK
    check_unused("law_article-1", f"law_article-1 미사용 응답 {limit}개")
    check_unused("new-1", f"new-1 미사용 응답 {UNUSED_SLACK}개")
    with pytest.raises(AssertionError, match="다시 녹화"):
        check_unused("law_article-1", f"law_article-1 미사용 응답 {limit + 1}개")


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
    # 갱신 전에 달라진 위치를 같은 실행에서 보여 준다(이 변경은 JSON 값이 같아 줄 단위 차이는 없다).
    assert "처음 다른 위치" in updated.stdout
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


def test_update_refuses_new_error_marks_only():
    def result(payload, text=None):
        return {"isError": False, "structuredContent": payload,
                "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False) if text is None else text}]}

    clean = result({"목록": [{"제목": "가"}]})
    partial = result({"목록": [{"제목": "가", "error": "일부 항목"}]})
    check_update("sample-1", clean, clean)
    check_update("sample-1", partial, partial)  # 녹화에 이미 있던 부분 오류는 그대로 둔다.
    truncated = {"content": [{"type": "text", "text": '{"목록": [{"오류 종류": "시간 초과", "message": "잘림'}]}
    plain = {"content": [{"type": "text", "text": "error: 시간 예산 초과"}]}
    for after in (partial, truncated, plain, result({"error": "실패", "오류 종류": "조회 실패"})):
        with pytest.raises(InputFailure):
            check_update("sample-1", clean, after)
