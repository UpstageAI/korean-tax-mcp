"""확정 입력 하나를 오프라인으로 재생해 출력 바이트를 대조하거나 갱신한다."""
import argparse
import asyncio
import difflib
import json
import re
import sys
from collections import Counter
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import record_network_samples as recorder


def error_marks(result):
    """출력에서 오류 칸(ERROR_KEYS)이 나온 위치별 횟수. 목록 순서는 무시한다.

    JSON으로 읽히지 않는 텍스트(예: 글자 수 상한에서 잘린 JSON, 일반 문장)는 오류 칸처럼 보이는 곳을 센다.
    """
    from scripts.network_sample_tape import ERROR_KEYS

    names = "|".join(map(re.escape, ERROR_KEYS))
    plain = re.compile(rf'(?im)"(?:{names})"\s*:|^\s*(?:{names})\s*[:=]')
    marks = Counter()

    def walk(value, where):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ERROR_KEYS:
                    marks[f"{where}/{key}"] += 1
                walk(item, f"{where}/{key}")
        elif isinstance(value, list):
            for item in value:
                walk(item, f"{where}[]")

    if result.get("isError"):
        marks["isError"] += 1
    walk(result.get("structuredContent"), "structuredContent")
    texts = [part.get("text", "") for part in result.get("content", []) if part.get("type") == "text"]
    for index, text in enumerate(texts):
        try:
            walk(json.loads(text), f"content[{index}]")
        except ValueError:
            if found := len(plain.findall(text)):
                marks[f"content[{index}] 텍스트"] += found
    return marks


def check_update(label, before, after):
    """갱신으로 새 오류 표시가 들어오지 않는지 확인한다. 녹화 출력에 이미 있던 부분 오류는 그대로 둔다."""
    from scripts.network_sample_tape import InputFailure, check_result

    check_result(label, after)
    added = error_marks(after) - error_marks(before)
    if added:
        raise InputFailure(f"{label}: 재생 출력에 새 오류 표시가 있어 갱신하지 않습니다 — {', '.join(sorted(added))}")


async def replay(root, label, workspace, *, show_diff=False, update_output=False):
    from scripts.network_sample_tape import SampleError, SampleTape
    from scripts.pack_recorded_samples import catalog, check_public, read_response

    samples = {s.label: s for s in recorder.select_samples()}
    if label not in catalog(root) or label not in samples:
        raise SampleError("확정 목록과 도구 입력 이름을 확인하세요.")
    sample = samples[label]
    folder = root / "inputs" / label
    tape = SampleTape("replay", folder, label, None,
                      read_response=partial(read_response, root), allow_unused=True)
    actual = await recorder.run_sample(sample, tape, workspace)
    unused = sum(map(len, tape.entries.values()))
    print(f"{label} 미사용 응답 {unused}개")
    output = folder / "output.json"
    expected = output.read_bytes()
    if expected == actual:
        return
    if update_output or show_diff:
        check_public(actual)
        before, after = json.loads(expected), json.loads(actual)
        if before["tool"] != sample.tool or before["input"] != sample.args:
            raise SampleError(f"{label}: 도구 또는 입력이 달라 출력을 갱신할 수 없습니다.")
        # 갱신할 때도 바뀐 내용을 먼저 보여 준다. 오류 확인에서 멈추더라도 무엇이 달라졌는지 남는다.
        check_public(expected)
        offset = next((i for i, (old, new) in enumerate(zip(expected, actual)) if old != new),
                      min(len(expected), len(actual)))
        print(f"처음 다른 위치 {offset} (0부터), 녹화 {len(expected)}바이트, 재생 {len(actual)}바이트")

        def lines(packet):
            return json.dumps(packet, ensure_ascii=False, indent=2).splitlines()

        for line in difflib.unified_diff(lines(before), lines(after), "output.json", "재생 출력", lineterm=""):
            print(line)
        check_update(label, before["result"], after["result"])
        if update_output:
            with TemporaryDirectory(dir=folder) as tmp:
                staged = Path(tmp) / output.name
                staged.write_bytes(actual)
                staged.replace(output)
            return
    raise SampleError(f"{label}: 도구 출력 바이트 불일치")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", help="확정 입력 폴더 이름")
    parser.add_argument("--root", type=Path, default=recorder.FIXTURES / "recorded")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--diff", action="store_true", help="출력이 달라진 부분을 표시")
    action.add_argument("--update-output", action="store_true",
                        help="달라진 부분을 표시한 뒤 선택한 입력의 출력 파일만 교체(새 오류 표시가 있으면 중단)")
    options = parser.parse_args()
    sys.addaudithook(recorder.block_connections)
    with TemporaryDirectory() as work:
        workspace = Path(work)
        recorder.isolate_environment(workspace, LAW_OC="offline-sample", KOREAN_TAX_MCP_BLOCK_NET="1")
        from scripts.network_sample_tape import SampleError
        try:
            asyncio.run(replay(options.root, options.label, workspace,
                               show_diff=options.diff, update_output=options.update_output))
        except (SampleError, ValueError, OSError) as error:
            if isinstance(error, SampleError):
                raise SystemExit(str(error)) from None
            raise SystemExit("녹화 파일의 내용과 형식을 확인하세요.") from None


if __name__ == "__main__":
    main()
