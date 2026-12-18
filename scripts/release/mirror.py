"""Copy the Hugging Face folder into the GitHub mirror that Software Heritage archives.

    mirror.py <hf dir> <mirror dir>

GitHub warns at 50 MB per file and refuses 100 MB, so files over 40 MiB are stored
gzip-compressed (with no name or time inside, so the same bytes give the same file).
The SHA-256 values in manifest.json apply to the decompressed files. Files that left
the edition are removed from the mirror.
"""
import gzip
import shutil
import sys
from pathlib import Path

LIMIT = 40 * 1024 * 1024


def compress(src: Path, dst: Path) -> None:
    with open(src, "rb") as f, open(dst, "wb") as out:
        with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0, compresslevel=9) as z:
            shutil.copyfileobj(f, z)


def mirror(hf: Path, dst: Path, limit: int = LIMIT) -> tuple[list[str], list[str]]:
    expected = []
    for src in sorted(hf.iterdir()):
        if not src.is_file() or src.name.startswith("."):
            continue
        if src.stat().st_size > limit:
            compress(src, dst / (src.name + ".gz"))
            expected.append(src.name + ".gz")
        else:
            shutil.copy2(src, dst / src.name)
            expected.append(src.name)
    removed = []
    for path in dst.iterdir():
        if path.is_file() and not path.name.startswith(".") and path.name not in expected:
            path.unlink()
            removed.append(path.name)
    return expected, removed


if __name__ == "__main__":
    kept, removed = mirror(Path(sys.argv[1]), Path(sys.argv[2]))
    print("mirror holds", len(kept), "files;", len(removed), "removed",
          "(compressed: " + ", ".join(n for n in kept if n.endswith(".gz")) + ")")
