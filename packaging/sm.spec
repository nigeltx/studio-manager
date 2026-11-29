# PyInstaller build for Windows: one folder, no console window.
# Run from the repo root:  pyinstaller packaging/sm.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_dynamic_libs

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = [(os.path.join(ROOT, "sm", "data", n), os.path.join("sm", "data")) for n in ("icon.png", "icon.ico", "PC01.pmset")]
binaries = collect_dynamic_libs("rtmidi")

a = Analysis([os.path.join(ROOT, "run_sm.py")], pathex=[ROOT], binaries=binaries, datas=datas,
             hiddenimports=["rtmidi"],
             excludes=["tkinter", "matplotlib", "numpy", "PySide6.QtWebEngineCore", "PySide6.Qt3DCore"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="StudioManager", console=False,
          icon=os.path.join(ROOT, "sm", "data", "icon.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="StudioManager")
