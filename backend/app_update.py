"""Download and stage a verified Windows release from the project's GitHub repository."""

import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen
from zipfile import ZipFile

from backend import settings

REPOSITORY = "ATAYEF/api-lab"  # https://github.com/ATAYEF/api-lab
ASSET = "API-Lab-release.zip"
COMPONENTS = ("API-Lab.exe", "_internal")
MAX_PACKAGE = 512 * 1024 * 1024


def version(value):
    match = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})", value)
    if not match:
        raise ValueError("شمارهٔ نسخهٔ انتشار معتبر نیست.")
    return tuple(map(int, match.groups()))


def install_supported():
    return (sys.platform == "win32" and getattr(sys, "frozen", False)
            and Path(sys.executable).name.lower() == COMPONENTS[0].lower()
            and (settings.app_folder() / COMPONENTS[1]).is_dir())


def latest_release():
    request = Request(f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
                      headers={"Accept": "application/vnd.github+json", "User-Agent": "API-Lab"})
    with urlopen(request, timeout=15) as response:
        release = json.loads(response.read(1024 * 1024))
    tag = release["tag_name"]
    available = version(tag) > version(settings.APP_VERSION)
    package_url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{ASSET}"
    asset = next((item for item in release["assets"]
                  if item.get("browser_download_url") == package_url and item.get("state") == "uploaded"), {})
    digest = re.fullmatch(r"sha256:([a-fA-F0-9]{64})", asset.get("digest") or "")
    size = asset.get("size")
    return {
        "current": settings.APP_VERSION, "latest": tag, "available": available,
        "install_supported": install_supported(),
        "package_ready": bool(digest and type(size) is int and 0 < size <= MAX_PACKAGE),
        "url": package_url, "digest": digest[1].lower() if digest else None, "size": size,
    }


def download(release, target, report_progress):
    request = Request(release["url"], headers={"User-Agent": "API-Lab"})
    digest = hashlib.sha256()
    received = 0
    with urlopen(request, timeout=30) as response, target.open("xb") as output:
        while chunk := response.read(1024 * 1024):
            received += len(chunk)
            if received > release["size"]:
                raise ValueError("اندازهٔ فایل به‌روزرسانی نامعتبر است.")
            digest.update(chunk)
            output.write(chunk)
            report_progress(received * 85 // release["size"])
    if received != release["size"] or digest.hexdigest() != release["digest"]:
        raise ValueError("صحت فایل به‌روزرسانی تأیید نشد.")


def unpack(archive, destination):
    with ZipFile(archive) as zipped:
        entries = zipped.infolist()
        if len(entries) > 20000 or sum(entry.file_size for entry in entries) > 2 * MAX_PACKAGE:
            raise ValueError("حجم محتوای بستهٔ به‌روزرسانی بیش از حد مجاز است.")
        seen = set()
        for entry in entries:
            parts = PurePosixPath(entry.filename).parts
            if parts == ("API-Lab",) and entry.is_dir():
                continue
            if (len(parts) < 2 or parts[0] != "API-Lab" or parts[1] not in COMPONENTS
                    or (parts[1] == COMPONENTS[0] and (len(parts) != 2 or entry.is_dir()))
                    or stat.S_ISLNK(entry.external_attr >> 16)
                    or any(not part or part.endswith((".", " ")) or re.search(r'[\\:"<>|?*\x00-\x1f]', part)
                           or PurePosixPath(part).name != part
                           or re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])(?:\..*)?", part)
                           for part in parts)):
                raise ValueError("ساختار بستهٔ به‌روزرسانی نامعتبر است.")
            target = destination.joinpath(*parts[1:])
            key = tuple(part.casefold() for part in parts)
            if key in seen:
                raise ValueError("بستهٔ به‌روزرسانی فایل تکراری دارد.")
            seen.add(key)
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zipped.open(entry) as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)
    if not (destination / COMPONENTS[0]).is_file() or not (destination / COMPONENTS[1]).is_dir():
        raise ValueError("بستهٔ به‌روزرسانی کامل نیست.")


INSTALL_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$app = $env:APILAB_UPDATE_APP
$stage = $env:APILAB_UPDATE_STAGE
$incoming = Join-Path $stage 'incoming'
$backup = Join-Path $stage 'previous'
$exe = Join-Path $app 'API-Lab.exe'
$log = Join-Path $app 'update-error.log'
$moved = @()
$installed = @()
try {
    $process = Get-Process -Id ([int]$env:APILAB_UPDATE_PID) -ErrorAction SilentlyContinue
    if ($process -and -not $process.WaitForExit(120000)) { throw 'API Lab did not exit.' }
    New-Item -ItemType Directory -Path $backup | Out-Null
    foreach ($name in @('_internal')) {
        Move-Item -LiteralPath (Join-Path $app $name) -Destination (Join-Path $backup $name)
        $moved += $name
    }
    foreach ($name in @('_internal')) {
        Move-Item -LiteralPath (Join-Path $incoming $name) -Destination (Join-Path $app $name)
        $installed += $name
    }
    [System.IO.File]::Replace((Join-Path $incoming 'API-Lab.exe'), $exe, (Join-Path $backup 'API-Lab.exe'))
    Start-Process -FilePath $exe -WorkingDirectory $app
} catch {
    $_ | Out-File -FilePath $log
    $previousExe = Join-Path $backup 'API-Lab.exe'
    if (Test-Path -LiteralPath $previousExe) {
        try {
            [System.IO.File]::Replace($previousExe, $exe, (Join-Path $incoming 'API-Lab.exe'))
        } catch {
            $_ | Out-File -FilePath $log -Append
        }
    }
    foreach ($name in $installed) {
        Move-Item -LiteralPath (Join-Path $app $name) -Destination (Join-Path $incoming $name) -ErrorAction Continue
    }
    foreach ($name in $moved) {
        Move-Item -LiteralPath (Join-Path $backup $name) -Destination (Join-Path $app $name) -ErrorAction Continue
    }
    if ($moved.Count -gt 0 -and (Test-Path -LiteralPath $exe)) {
        Start-Process -FilePath $exe -WorkingDirectory $app
    }
    exit 1
}
if ((Split-Path -Parent $stage) -eq $app -and (Split-Path -Leaf $stage) -like '.apilab-update-*') {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
}
"""


def stage_install(release, port, report_progress):
    if not install_supported() or not release["available"] or not release["package_ready"]:
        raise ValueError("این نسخه برای نصب خودکار آماده نیست.")
    app = settings.app_folder()
    stage = Path(tempfile.mkdtemp(prefix=".apilab-update-", dir=app)).resolve()
    try:
        archive = stage / ASSET
        download(release, archive, report_progress)
        report_progress(90)
        unpack(archive, stage / "incoming")
        archive.unlink()
        encoded = base64.b64encode(INSTALL_SCRIPT.encode("utf-16-le")).decode("ascii")
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        subprocess.Popen(
            [str(powershell), "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
            cwd=app, creationflags=subprocess.CREATE_NO_WINDOW,
            env={**os.environ, "APILAB_UPDATE_APP": str(app), "APILAB_UPDATE_STAGE": str(stage),
                 "APILAB_UPDATE_PID": str(os.getpid()), "APILAB_REOPEN_PORT": str(port),
                 "PYINSTALLER_RESET_ENVIRONMENT": "1"},
        )
    except Exception:
        if stage.parent == app and stage.name.startswith(".apilab-update-"):
            shutil.rmtree(stage, ignore_errors=True)
        raise


# Incremental GitHub tree updater. These definitions intentionally override the
# legacy release-zip implementation above while keeping it available for rollback.
UPDATE_BRANCH = os.environ.get("APILAB_UPDATE_BRANCH", "main")
MANIFEST_PATH = "github_publish/manifest.json"


def _file_digest(path):
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def latest_release():
    base = f"https://raw.githubusercontent.com/{REPOSITORY}/{UPDATE_BRANCH}/github_publish/"
    request = Request(base + "manifest.json", headers={"User-Agent": "API-Lab"})
    with urlopen(request, timeout=15) as response:
        manifest = json.loads(response.read(4 * 1024 * 1024))
    tag = str(manifest.get("version", ""))
    files = manifest.get("files", {})
    valid = bool(re.fullmatch(r"v?\d+\.\d+\.\d+", tag) and isinstance(files, dict))
    return {"current": settings.APP_VERSION, "latest": tag,
            "available": valid and version(tag) > version(settings.APP_VERSION),
            "install_supported": install_supported(), "package_ready": valid,
            "files": files, "base_url": base}


def _changed_files(release, app):
    changed = []
    for name, meta in release["files"].items():
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or not isinstance(meta, dict):
            raise ValueError("manifest ساختار نامعتبر دارد.")
        size = int(meta.get("size", 0))
        digest = str(meta.get("sha256", ""))
        if not 0 < size <= MAX_PACKAGE or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
            raise ValueError("اطلاعات فایل manifest نامعتبر است.")
        target = app.joinpath(*path.parts)
        if _file_digest(target) != digest.lower():
            changed.append((str(path), target, size, digest))
    return changed


def _download_incremental(url, target, size, digest):
    hasher = hashlib.sha256()
    received = 0
    with urlopen(Request(url, headers={"User-Agent": "API-Lab"}), timeout=45) as response, target.open("xb") as output:
        while chunk := response.read(1024 * 1024):
            received += len(chunk)
            if received > size:
                raise ValueError("اندازه فایل بیشتر از manifest است.")
            hasher.update(chunk)
            output.write(chunk)
    if received != size or hasher.hexdigest().lower() != digest.lower():
        raise ValueError("صحت فایل به‌روزرسانی تأیید نشد.")


INCREMENTAL_INSTALL_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
$app = $env:APILAB_UPDATE_APP; $stage = $env:APILAB_UPDATE_STAGE
$incoming = Join-Path $stage 'incoming'; $backup = Join-Path $stage 'previous'
try {
  $p = Get-Process -Id ([int]$env:APILAB_UPDATE_PID) -ErrorAction SilentlyContinue
  if ($p -and -not $p.WaitForExit(120000)) { throw 'API Lab did not exit.' }
  New-Item -ItemType Directory -Path $backup | Out-Null
  Get-ChildItem -LiteralPath $incoming -Recurse -File | ForEach-Object {
    $relative = $_.FullName.Substring($incoming.Length + 1)
    $destination = Join-Path $app $relative; $old = Join-Path $backup $relative
    New-Item -ItemType Directory -Path (Split-Path $old) -Force | Out-Null
    if (Test-Path -LiteralPath $destination) { Move-Item -LiteralPath $destination -Destination $old -Force }
    New-Item -ItemType Directory -Path (Split-Path $destination) -Force | Out-Null
    Move-Item -LiteralPath $_.FullName -Destination $destination -Force
  }
  Start-Process -FilePath (Join-Path $app 'API-Lab.exe') -WorkingDirectory $app
} catch { $_ | Out-File (Join-Path $app 'update-error.log'); exit 1 }
Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
'''


def stage_install(release, port, report_progress):
    if not install_supported() or not release["available"] or not release["package_ready"]:
        raise ValueError("این نسخه برای نصب خودکار آماده نیست.")
    app = settings.app_folder()
    changed = _changed_files(release, app)
    stage = Path(tempfile.mkdtemp(prefix=".apilab-update-", dir=app)).resolve()
    try:
        total = sum(item[2] for item in changed) or 1
        done = 0
        for relative, _, size, digest in changed:
            target = stage / "incoming" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            _download_incremental(release["base_url"] + relative.replace("\\", "/"), target, size, digest)
            done += size
            report_progress(10 + done * 80 // total)
        encoded = base64.b64encode(INCREMENTAL_INSTALL_SCRIPT.encode("utf-16-le")).decode("ascii")
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        subprocess.Popen([str(powershell), "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
                         cwd=app, creationflags=subprocess.CREATE_NO_WINDOW,
                         env={**os.environ, "APILAB_UPDATE_APP": str(app), "APILAB_UPDATE_STAGE": str(stage),
                              "APILAB_UPDATE_PID": str(os.getpid()), "APILAB_REOPEN_PORT": str(port),
                              "PYINSTALLER_RESET_ENVIRONMENT": "1"})
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
