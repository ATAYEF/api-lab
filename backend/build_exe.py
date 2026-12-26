"""Builds exe_build/dist/API-Lab/API-Lab.exe (one folder: copy the whole API-Lab folder to use it).

Run by build_exe.bat with the embeddable Python in exe_build/python. The spec file is written here every time.
"""

from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = HERE / "dist"
WORK = HERE / "build"
SPEC = HERE / "API-Lab.spec"

SPEC_TEXT = """# -*- mode: python ; coding: utf-8 -*-
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = [(os.path.join(ROOT, "ui"), "ui")]
if os.path.isdir(os.path.join(ROOT, "profiles")):
    datas.append((os.path.join(ROOT, "profiles"), "profiles"))

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=[],
    excludes=["tkinter", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="API-Lab",
    icon=os.path.join(ROOT, "ui", "app.ico"),
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="API-Lab")
"""


def make_release_archive(folder: Path, archive: Path) -> None:
    """The program folder as one zip file, with the folder name at the top of the archive (for distribution)."""
    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zipped:
        for path in (folder / "API-Lab.exe", *sorted((folder / "_internal").rglob("*"))):
            if path.is_file():
                zipped.write(path, path.relative_to(folder.parent).as_posix())


def main() -> int:
    required = [ROOT / "backend" / "main.py", ROOT / "ui" / "index.html", ROOT / "ui" / "app.ico", ROOT / "requirements.txt"]
    for path in required:
        if not path.exists():
            print(f"ERROR: {path} was not found. Copy the complete API Lab folder.")
            return 1

    SPEC.write_text(SPEC_TEXT, encoding="utf-8")
    for folder in (DIST, WORK):
        shutil.rmtree(folder, ignore_errors=True)

    import PyInstaller.__main__

    try:
        PyInstaller.__main__.run([
            "--noconfirm", "--clean",
            "--distpath", str(DIST),
            "--workpath", str(WORK),
            str(SPEC),
        ])
    except SystemExit as error:
        if error.code not in (None, 0):
            print("ERROR: PyInstaller failed. See the messages above.")
            return 1

    exe = DIST / "API-Lab" / "API-Lab.exe"
    if not exe.exists():
        print("ERROR: API-Lab.exe was not created.")
        return 1
    archive = DIST / "API-Lab-release.zip"
    make_release_archive(DIST / "API-Lab", archive)
    print(f"OK: {exe}")
    print(f"OK: {archive}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
