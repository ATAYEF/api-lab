# -*- mode: python ; coding: utf-8 -*-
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
