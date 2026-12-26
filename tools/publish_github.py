"""Create the incremental GitHub tree consumed by the in-app updater."""
from __future__ import annotations
import hashlib, json, shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import settings

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "build_exe" / "dist" / "API-Lab"
DEST = ROOT / "github_publish"

def main() -> int:
    if not (SOURCE / "API-Lab.exe").is_file():
        print("ERROR: run build_exe.bat before publishing.")
        return 1
    shutil.rmtree(DEST, ignore_errors=True)
    DEST.mkdir()
    files = {}
    for source in sorted(SOURCE.rglob("*")):
        if not source.is_file():
            continue
        relative = source.relative_to(SOURCE).as_posix()
        target = DEST / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        files[relative] = {"size": source.stat().st_size, "sha256": digest}
    (DEST / "manifest.json").write_text(json.dumps({"version": settings.APP_VERSION, "files": files}, indent=2), encoding="utf-8")
    print(f"Published tree prepared: {len(files)} files, version {settings.APP_VERSION}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
