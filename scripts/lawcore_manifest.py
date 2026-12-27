"""법령 핵심 층의 SHA-256 목록을 대조한다. 정본에서 --write로 갱신한다."""
import argparse
import hashlib
import json
import runpy
from pathlib import Path


def snapshot(core):
    hashes = {}
    manifest = core / "MANIFEST.json"
    for path in sorted(core.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"사본에 심볼릭 링크가 있습니다: {path.relative_to(core)}")
        if not path.is_file() or path == manifest:
            continue
        if path.parent.name == "__pycache__" and path.suffix == ".pyc":
            continue
        hashes[path.relative_to(core).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    version = runpy.run_path(str(core / "__init__.py"))["CORE_VERSION"]
    return {"CORE_VERSION": version, "files": hashes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", nargs="?", type=Path,
                        default=Path(__file__).resolve().parents[1] / "korean_tax_mcp" / "lawcore")
    parser.add_argument("--write", action="store_true", help="정본 목록을 다시 만든다")
    args = parser.parse_args()
    actual = snapshot(args.core)
    path = args.core / "MANIFEST.json"
    if args.write:
        path.write_text(json.dumps(actual, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"새 판은 tests/fixtures/lawcore_editions.json에 판 번호와 MANIFEST.json SHA-256을 "
              f"한 줄 추가하세요: {actual['CORE_VERSION']} → {digest}")
    else:
        expected = json.loads(path.read_text(encoding="utf-8"))
        if actual != expected:
            files = expected["files"].keys() | actual["files"].keys()
            diff = [name for name in sorted(files) if actual["files"].get(name) != expected["files"].get(name)]
            if expected.get("CORE_VERSION") != actual["CORE_VERSION"]:
                diff.insert(0, "CORE_VERSION")
            raise SystemExit("정본 목록과 다름: " + ", ".join(diff or ["MANIFEST.json"]))
    print(f"CORE_VERSION {actual['CORE_VERSION']}, 파일 {len(actual['files'])}개, " +
          ("목록 갱신" if args.write else "다름 0"))


if __name__ == "__main__":
    main()
