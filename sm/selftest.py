"""The clean-PC check: `StudioManager.exe --selftest <folder>` builds a small Studio folder (with PC01, shipped inside
the app) and a pretend Deluge card in <folder>, runs the app's parts against them with its own settings (never the
user's), and writes selftest.txt there. Exit code 0 when every step passed. The release workflow runs it on a fresh
Windows machine after installing the Setup .exe, so a release whose installed app can't start, read a studio, read a
card, write a song sheet or draw its window is never published."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import traceback

SONG = b"""<?xml version="1.0" encoding="UTF-8"?>
<song firmwareVersion="c1.3.0"><instruments><midi channel="15" suffix="-1" />
<kit presetName="SYNTAKT"><soundSources><sound name="HAT"><osc1 type="sample" fileName="SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV" /></sound></soundSources></kit>
</instruments><sessionClips><instrumentClip midiChannel="15" midiSub="15" midiPGM="14" /></sessionClips></song>
"""


def data_file(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    p = os.path.join(base, "sm", "data", name)
    return p if os.path.exists(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", name)


def build(where: str) -> tuple[str, str]:
    root = os.path.join(where, "Studio")
    dest = os.path.join(root, "Patterns", "Claude", "Psychill", "PC01 Velvet Dusk")
    os.makedirs(dest, exist_ok=True)
    shutil.copy(data_file("PC01.pmset"), os.path.join(dest, "PC01.pmset"))
    os.makedirs(os.path.join(root, "Songs", "PS01 Fractal Dawn"), exist_ok=True)
    os.makedirs(os.path.join(root, "Patches", "_Patch Manager"), exist_ok=True)
    with open(os.path.join(root, "Patches", "_Patch Manager", "index.json"), "w", encoding="utf-8") as f:
        json.dump({"patches": [{"id": "PD003", "name": "Glass Choir", "synth": "take5", "type": "Pad",
                              "slots": [{"bank": 15, "slot": 14, "place": "U16-15", "name": "Glass Choir"}]}]}, f)
    from sm.samples.library import layout as sample_layout
    sample_layout.make_library(os.path.join(root, "Samples"))      # 0.6: a real (empty) sample library
    os.makedirs(os.path.join(root, "Samples", "_Sample Manager"), exist_ok=True)
    with open(os.path.join(root, "Samples", "_Sample Manager", "index.json"), "w", encoding="utf-8") as f:
        json.dump({"samples": [{"id": "HO0046", "label": "HO0046 Fun Hat", "file": "Paid/V/Fun_Hat.wav"}]}, f)
    card = os.path.join(where, "card")
    os.makedirs(os.path.join(card, "SONGS"), exist_ok=True)
    os.makedirs(os.path.join(card, "SAMPLES"), exist_ok=True)
    with open(os.path.join(card, "SONGS", "PC01.XML"), "wb") as f:
        f.write(SONG)
    return root, card


def run(where: str) -> int:
    where = os.path.abspath(where)
    os.makedirs(where, exist_ok=True)
    os.environ["LOCALAPPDATA"] = os.path.join(where, "appdata")
    lines: list[str] = []
    failed = False

    def step(name, fn):
        nonlocal failed
        t = time.time()
        try:
            got = fn()
            lines.append(f"ok   {name}" + (f" — {got}" if isinstance(got, str) else "") + f" ({time.time() - t:.1f} s)")
            return got
        except Exception as e:  # noqa: BLE001
            failed = True
            lines.append(f"FAIL {name}: {e.__class__.__name__}: {e}")
            lines.append(traceback.format_exc())
            return None

    from sm import __version__
    lines.append(f"Studio Manager {__version__} self-test, {time.strftime('%Y-%m-%d %H:%M:%S')}")
    root, card = step("build a test studio and card", lambda: build(where)) or ("", "")
    from sm import deluge, studio as ST
    from sm import song as S
    st = step("open the studio", lambda: ST.open_studio(root))

    def make():
        s = st.make_song("PC01")
        s.sounds().append({"synth": "take5", "origin": "PD003", "role": "pad", "plays_in": ["grvA"]})
        s.save()
        line = s.sounds()[0]
        assert st.slot_of(line) == [16, 15], line
        return f"{s.label}, Take 5 {st.name_of(line)} in {S.slot_text('take5', st.slot_of(line))}"
    step("make song PC01 and add a sound", make)

    def read():
        files = deluge.read_card(card)
        s = st.song("PC01")
        deluge.apply(s, files[0], st)
        s.save()
        assert [x["id"] for x in s.samples()] == ["HO0046"]
        return f"{len(files)} song, {len(s.samples())} sample, read"
    step("read the card's songs", read)

    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])

    def sheet():
        from sm import sheet as SH
        p = SH.write_pdf(st.song("PC01"), st)
        assert os.path.getsize(p) > 1000
        return os.path.basename(p)
    step("write a song sheet", sheet)

    def window():
        from sm.settings import Settings
        from sm.ui.main_window import MainWindow
        s = Settings.load()
        s["studio_root"], s["first_run_done"], s["deluge"] = root, True, card
        w = MainWindow(s)
        w.current = ("song", "PC01")
        w.rescan()
        w.show()
        app.processEvents()
        w.grab().save(os.path.join(where, "window.png"))
        w.show_section("patches")                  # 0.4: the Patch Manager, moved in
        app.processEvents()
        assert w.patches is not None and w.sections.currentWidget() is w.patches
        w.grab().save(os.path.join(where, "patches.png"))
        w.show_section("patterns")                 # 0.5: the Pattern Manager, moved in
        import time as _t
        end = _t.time() + 15
        while _t.time() < end and (w.patterns.lib is None or w.patterns.scanning):
            app.processEvents(); _t.sleep(0.05)
        assert w.patterns.lib is not None and w.patterns.lib.set("PC01"), "Patterns didn't read the test library"
        w.open_pattern("PC01", w.patterns.lib.set("PC01").patterns[0].pid)
        for _ in range(20):
            app.processEvents(); _t.sleep(0.05)
        w.grab().save(os.path.join(where, "patterns.png"))
        w.show_section("samples")                  # 0.6: the Sample Manager, moved in
        for _ in range(40):
            app.processEvents(); _t.sleep(0.05)
        assert w.samples is not None and w.sections.currentWidget() is w.samples
        w.grab().save(os.path.join(where, "samples.png"))
        w.close()
        return "drawn, with Patches, Patterns and Samples"
    step("open the window", window)

    def sound_libs():
        import sys
        import mido  # noqa: F401
        import soundfile  # noqa: F401
        if sys.platform == "win32":                # PortAudio comes inside the Windows wheel only
            import sounddevice  # noqa: F401
            return "soundfile, sounddevice, mido"
        return "soundfile, mido"
    step("load the Patches section's sound and MIDI libraries", sound_libs)
    lines.append("PASS" if not failed else "FAIL")
    with open(os.path.join(where, "selftest.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 1 if failed else 0
