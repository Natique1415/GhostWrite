"""Validate the Windows build and assemble a local review bundle. No publishing."""

import hashlib
import re
import sys
import tomllib
from importlib.metadata import distribution
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import win32api

from scripts.check_windows import check_archive

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def assemble():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    exe = ROOT / "dist/GhostWrite.exe"
    checksum = exe.with_suffix(".exe.sha256")
    if checksum.read_text().strip() != f"{digest(exe)}  GhostWrite.exe":
        raise ValueError("The executable checksum does not match")
    if win32api.GetFileVersionInfo(str(exe), r"\StringFileInfo\040904B0\FileVersion") != version:
        raise ValueError("File version differs from pyproject.toml")
    check_archive(exe)
    dest = ROOT / "build/release"
    dest.mkdir(parents=True, exist_ok=True)
    bundle = dest / f"GhostWrite-{version}-windows-x64.zip"
    with ZipFile(bundle, "w", ZIP_DEFLATED, compresslevel=5) as archive:
        for path in (exe, checksum, ROOT / "LICENSE", ROOT / "CHANGELOG.md", ROOT / "THIRD_PARTY.md"):
            archive.write(path, path.name)
        archive.write(ROOT / "docs/installation.md", "installation.md")
        for pattern in ("src/ghostwrite/**/*.py", "src/ghostwrite/icon.ico", "tests/*.py",
                        "benchmarks/*.py", "benchmarks/*.json", "assets/*.svg", "scripts/*.py",
                        "scripts/*.ps1", "main.py", "requirements*.txt", "build.spec",
                        "version_info.txt", "pyproject.toml", "BUILD.md", "LICENSE", "README.md",
                        "CHANGELOG.md", "THIRD_PARTY.md", ".github/workflows/windows.yml",
                        "docs/*.md", "docs/media/latency.svg", "docs/media/ghostwrite.mp4",
                        "docs/media/preview.gif"):
            for path in sorted(ROOT.glob(pattern)):
                archive.write(path, "source/" + path.relative_to(ROOT).as_posix())
        archive.write(Path(sys.base_prefix) / "LICENSE.txt", "licenses/Python.txt")
        requirements = (ROOT / "requirements.txt").read_text()
        for name in re.findall(r"^([\w-]+)(?:==| @ )", requirements, re.M) + ["pyinstaller"]:
            package = distribution(name)
            for item in package.files or []:
                if ".." not in item.parts and item.name.lower().startswith(("license", "copying", "notice")):
                    archive.write(item.locate(), f"licenses/{name}-{package.version}/{item.as_posix()}")
    with ZipFile(bundle) as archive:
        if archive.testzip() or hashlib.sha256(archive.read(exe.name)).hexdigest() != digest(exe):
            raise ValueError("Archive verification failed")
    sums = dest / "SHA256SUMS.txt"
    sums.write_text("".join(f"{digest(p)}  {p.name}\n" for p in (bundle, exe, ROOT / "docs/media/ghostwrite.mp4")),
                    encoding="ascii")
    print(sums.read_text())


if __name__ == "__main__":
    assemble()
