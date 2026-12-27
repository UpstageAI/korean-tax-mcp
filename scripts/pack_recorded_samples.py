"""확정 녹화의 응답을 중복 없이 압축하고 입력별 원본 파일로 복원한다."""
import argparse
import gzip
import hashlib
import json
import re
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote

from scripts.network_sample_tape import check_clean
from scripts.record_network_samples import CHECKPOINT, FIXTURES, encode, file_hashes

RECORDED = FIXTURES / "recorded"
DIGEST = re.compile(r"[0-9a-f]{64}")
LABEL = re.compile(r"[a-z][a-z0-9_]*-[1-9][0-9]*")
LOCAL_PATH = re.compile(
    r"/(?:Users|home|tmp|private/(?:tmp|var/folders)|var/folders)/|file:/{3}|[a-z]:[/\\]+Users[/\\]",
    re.IGNORECASE,
)
OC_FIELD = re.compile(r"""(?i)(?<![a-z0-9])oc=([^&\s"'<>\\#;,)\]}|`]+)""")


def check_public(raw):
    check_clean(raw)
    text = raw.decode(json.detect_encoding(raw))
    try:
        text = json.dumps(json.loads(text), ensure_ascii=False)
    except ValueError:
        pass  # 응답에는 JSON 이외에 HTML·XML도 올 수 있다.
    text = unquote(unescape(text)).replace(r"\/", "/")
    if LOCAL_PATH.search(text):
        raise ValueError("녹화 파일에 내부 경로가 있습니다.")
    if any(value != "***" for value in OC_FIELD.findall(text)):
        raise ValueError("녹화 파일에 가리지 않은 인증값이 있습니다.")


def names(label):
    return (f"{label}.json", "output.json", "counts.json")


def response_hashes(manifest):
    hashes = {digest for row in json.loads(manifest) for digest in row["responses"]}
    if not all(DIGEST.fullmatch(digest) for digest in hashes):
        raise ValueError("응답 해시 형식 오류")
    return hashes


def catalog(root):
    versions = json.loads((root / "catalog.json").read_bytes())
    if not isinstance(versions, dict) or not versions or not all(
        LABEL.fullmatch(label) and isinstance(version, str) for label, version in versions.items()
    ):
        raise ValueError("확정 입력 목록 오류")
    return versions


def require_files(folder, expected):
    paths = list(folder.iterdir())
    if {p.name for p in paths} != set(expected) or any(p.is_symlink() or not p.is_file() for p in paths):
        raise ValueError("녹화 파일 목록 불일치")


def read_response(root, digest):
    data = (root / "responses" / f"{digest}.gz").read_bytes()
    if data[3:8] != bytes(5):  # 파일명·주석·기록 시각을 담지 않는 gzip
        raise ValueError("gzip 헤더 형식 오류")
    return gzip.decompress(data)


def unpack(root, destination):
    for label, version in catalog(root).items():
        source = root / "inputs" / label
        require_files(source, names(label))
        folder = destination / label
        folder.mkdir()
        for name in names(label):
            (folder / name).write_bytes((source / name).read_bytes())
        for digest in response_hashes((folder / f"{label}.json").read_bytes()):
            raw = read_response(root, digest)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("응답 바이트 불일치")
            (folder / f"{digest}.bin").write_bytes(raw)
        metadata = {"package_version": version, "files": file_hashes(folder)}
        (folder / CHECKPOINT).write_bytes(encode(metadata))


def pack(source, root):
    versions = {}
    responses = root / "responses"
    responses.mkdir()
    for original in sorted(source.iterdir()):
        label = original.name
        if original.is_symlink() or not original.is_dir() or not LABEL.fullmatch(label):
            raise ValueError("원본 입력 폴더 형식 오류")
        manifest, output, counts = names(label)
        hashes = response_hashes((original / manifest).read_bytes())
        require_files(original, [manifest, output, counts, CHECKPOINT, *(f"{h}.bin" for h in hashes)])
        metadata = json.loads((original / CHECKPOINT).read_bytes())
        versions[label] = metadata["package_version"]
        folder = root / "inputs" / label
        folder.mkdir(parents=True)
        for name in names(label):
            raw = (original / name).read_bytes()
            check_public(raw)
            (folder / name).write_bytes(raw)
        for digest in sorted(hashes):
            path = responses / f"{digest}.gz"
            if not path.exists():
                raw = (original / f"{digest}.bin").read_bytes()
                if hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError("원본 응답 해시 불일치")
                check_public(raw)
                with path.open("wb") as out, gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0) as stream:
                    stream.write(raw)
    index = encode(versions)
    check_public(index)
    (root / "catalog.json").write_bytes(index)

    total = 0
    with TemporaryDirectory() as tmp:
        restored = Path(tmp)
        unpack(root, restored)
        for label in versions:
            for part in (source / label).iterdir():
                raw = part.read_bytes()
                if raw != (restored / label / part.name).read_bytes():
                    raise ValueError(f"{label}: 원본 복원 바이트 불일치")
                total += len(raw)
    print(f"원본 왕복 일치 {total:,}바이트")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("pack", "unpack"))
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path, help="새로 만들 폴더")
    options = parser.parse_args()
    source, dest = options.source.resolve(), options.destination.resolve()
    if dest.exists() or source in dest.parents:
        parser.error("대상은 원본 밖에 새로 만들 폴더여야 합니다.")
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "data"
        stage.mkdir()
        if options.action == "pack":
            pack(source, stage)
        else:
            unpack(source, stage)
        stage.rename(dest)


if __name__ == "__main__":
    main()
