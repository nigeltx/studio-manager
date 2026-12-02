# PyInstaller build for Windows: one folder, no console window.
# Run from the repo root:  pyinstaller packaging/sm.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = [(os.path.join(ROOT, "sm", "data", n), os.path.join("sm", "data"))
         for n in ("icon.png", "icon.ico", "PC01.pmset", "sub37_init.bin", "take5_init.bin")]
# 1.10: the Sub 37's Init Preset; 1.18: the Take 5's Basic Program, the base every built program starts from
# 1.1: the self-test's little pattern library
for part in ("Bass", "Chords", "Drums", "Lead"):
    folder = os.path.join(ROOT, "sm", "data", "patterns", part)
    datas += [(os.path.join(folder, n), os.path.join("sm", "data", "patterns", part)) for n in os.listdir(folder)]
# 0.4: the Patches section plays samples (soundfile, sounddevice) and talks MIDI through mido as well
kits = os.path.join(ROOT, "sm", "data", "kits")               # 1.3: the Syntakt kit guides
datas += [(os.path.join(kits, n), os.path.join("sm", "data", "kits")) for n in os.listdir(kits)]
datas += collect_data_files("soundfile") + collect_data_files("sounddevice")
binaries = collect_dynamic_libs("rtmidi") + collect_dynamic_libs("soundfile") + collect_dynamic_libs("sounddevice")

a = Analysis([os.path.join(ROOT, "run_sm.py")], pathex=[ROOT], binaries=binaries, datas=datas,
             hiddenimports=["rtmidi", "_soundfile_data", "_sounddevice_data", "mido.backends.rtmidi"],
             excludes=["tkinter", "matplotlib", "PySide6.QtWebEngineCore", "PySide6.Qt3DCore"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="StudioManager", console=False,
          icon=os.path.join(ROOT, "sm", "data", "icon.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="StudioManager")
