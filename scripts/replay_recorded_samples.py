"""확정 입력 하나를 오프라인으로 재생해 출력 바이트를 대조하거나 갱신한다."""
import argparse
import asyncio
import difflib
import json
import os
import sys
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import record_network_samples as recorder


async def replay(root, label, workspace, *, show_diff=False, update_output=False):
    from scripts.network_sample_tape import SampleError, SampleTape, check_result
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
        check_result(label, after["result"])
        if show_diff:
            check_public(expected)
            offset = next((i for i, (old, new) in enumerate(zip(expected, actual)) if old != new),
                          min(len(expected), len(actual)))
            print(f"처음 다른 위치 {offset} (0부터), 녹화 {len(expected)}바이트, 재생 {len(actual)}바이트")

            def lines(packet):
                return json.dumps(packet, ensure_ascii=False, indent=2).splitlines()

            for line in difflib.unified_diff(lines(before), lines(after), "output.json", "재생 출력", lineterm=""):
                print(line)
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
    action.add_argument("--update-output", action="store_true", help="선택한 입력의 출력 파일만 교체")
    options = parser.parse_args()
    sys.addaudithook(recorder.block_connections)
    with TemporaryDirectory() as work:
        workspace = Path(work)
        os.environ.update(recorder.sample_environment(workspace), LAW_OC="offline-sample",
                          KOREAN_TAX_MCP_BLOCK_NET="1")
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
