# PyInstaller build for Windows: one folder, no console window.
# Run from the repo root:  pyinstaller packaging/sm.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
import sys
sys.path.insert(0, ROOT)     # so collect_submodules("sm.instruments") can import the package
datas = [(os.path.join(ROOT, "sm", "data", n), os.path.join("sm", "data"))
         for n in ("icon.png", "icon.ico", "PC01.pmset", "sub37_init.bin", "take5_init.bin",
                   "mpc-blank-drum.xpm", "deluge-midi-kit.XML")]
# 1.10: the Sub 37's Init Preset; 1.18: the Take 5's Basic Program, the base every built program starts from
# 1.1: the self-test's little pattern library
for part in ("Bass", "Chords", "Drums", "Lead"):
    folder = os.path.join(ROOT, "sm", "data", "patterns", part)
    datas += [(os.path.join(folder, n), os.path.join("sm", "data", "patterns", part)) for n in os.listdir(folder)]
# 0.4: the Patches section plays samples (soundfile, sounddevice) and talks MIDI through mido as well
# 1.26: sm/data/kits held thirteen kit guide PDFs for an instrument the app no longer covers; they went too.
datas += collect_data_files("soundfile") + collect_data_files("sounddevice")
binaries = collect_dynamic_libs("rtmidi") + collect_dynamic_libs("soundfile") + collect_dynamic_libs("sounddevice")

a = Analysis([os.path.join(ROOT, "run_sm.py")], pathex=[ROOT], binaries=binaries, datas=datas,
             # 1.69.1: the instrument registry imports its packages BY NAME (importlib), which PyInstaller cannot
             # see - 1.69.0's installed app hung at start-up on the clean PC for want of them.
             hiddenimports=["rtmidi", "_soundfile_data", "_sounddevice_data", "mido.backends.rtmidi"]
                           + collect_submodules("sm.instruments"),
             excludes=["tkinter", "matplotlib", "PySide6.QtWebEngineCore", "PySide6.Qt3DCore"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="StudioManager", console=False,
          icon=os.path.join(ROOT, "sm", "data", "icon.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="StudioManager")
