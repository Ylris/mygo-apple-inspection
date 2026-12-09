"""Build a byte-reproducible, Windows-friendly ZIP from the project checkout."""
import argparse
from pathlib import Path
import os
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def collect(git):
    result = subprocess.check_output([git, "ls-files", "-z", "--", "."], cwd=ROOT)
    paths = {ROOT / os.fsdecode(name) for name in result.split(b"\0") if name}
    # These source assets may be git-ignored in the local research workspace.
    photos = {p for p in (ROOT / "01-数据准备/data/images").rglob("*")
              if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}}
    if len(photos) != 5000:
        raise ValueError(f"Expected 5000 source photographs, found {len(photos)}")
    paths |= photos
    paths.add(ROOT / "02-图像模型与评估/artifacts/resnet18-f37072fd.pth")
    files = {p.relative_to(ROOT).as_posix(): p for p in paths if not p.is_dir()}
    for alias in (p for p in paths if p.is_symlink() and p.is_dir()):
        canonical = alias.resolve(strict=True)
        canonical.relative_to(ROOT)
        for p in paths:
            if p.is_relative_to(canonical) and p.is_file():
                name = (alias.relative_to(ROOT) / p.relative_to(canonical)).as_posix()
                files[name] = p
    return files


def build(output, git):
    files = collect(git)
    with zipfile.ZipFile(output, "w", allowZip64=True) as archive:
        for name, path in sorted(files.items()):
            path.resolve(strict=True).relative_to(ROOT)
            info = zipfile.ZipInfo("mygo/" + name, date_time=(2026, 12, 9, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith((".command", ".sh")) else 0o100644) << 16
            info.file_size = path.stat().st_size
            # Identical bytes across macOS and Linux, regardless of the installed zlib.
            with path.open("rb") as source, archive.open(info, "w") as target:
                shutil.copyfileobj(source, target, 1024 * 1024)
    print(f"{len(files)} files / {output.stat().st_size} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--git", default="git")
    args = parser.parse_args()
    build(args.output, args.git)
