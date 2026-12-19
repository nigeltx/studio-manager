"""The clean-PC check: `StudioManager.exe --selftest <folder>` builds a small Studio folder (with PC01, shipped inside
the app) and a pretend Deluge card in <folder>, runs the app's parts against them with its own settings (never the
user's), and writes selftest.txt there. Exit code 0 when every step passed. The release workflow runs it on a fresh
Windows machine after installing the Setup .exe, so a release whose installed app can't start, read a studio, read a
card, write a song sheet or draw its window is never published."""
from __future__ import annotations

import os
import shutil
import sys
import time
import traceback

SONG = b"""<?xml version="1.0" encoding="UTF-8"?>
<song firmwareVersion="c1.3.0"><instruments><midi channel="15" suffix="-1" clipInstances="0x000000000000018000000000" />
<kit presetName="DRUMS"><soundSources><sound name="HAT"><osc1 type="sample" fileName="SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV" /></sound></soundSources></kit>
</instruments><sessionClips><instrumentClip midiChannel="15" midiSub="15" midiPGM="14" /></sessionClips></song>
"""


def data_file(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    p = os.path.join(base, "sm", "data", name)
    return p if os.path.exists(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", name)


def seed_libraries():
    """1.0.1: one patch (PD003 Glass Choir, Take 5 U16-15) and one sample (HO0046 Fun Hat) put straight into the
    Patches and Samples databases, as if each section had scanned them. -> the two databases."""
    from sm.patches.library.db import DB
    from sm.samples.library.db import LibraryDB
    from sm.samples.settings import app_dir
    pdb = DB()
    pdb.con.execute("INSERT OR IGNORE INTO patch(synth, name, hash, data, kind) VALUES ('take5','Glass Choir','p1',x'','sound')")
    pdb.con.execute("INSERT OR IGNORE INTO pid(hash, code, num) VALUES ('p1','PD',3)")
    pdb.con.execute("INSERT OR IGNORE INTO type_user(hash, types) VALUES ('p1',',Pad,')")
    pdb.con.execute("INSERT OR IGNORE INTO slot_state(synth, bank, slot, hash, place, name) "
                    "VALUES ('take5',15,14,'p1','U16-15','Glass Choir')")
    pdb.con.commit()
    sdb = LibraryDB(os.path.join(app_dir(), "library.db"))
    sdb.con.execute("INSERT OR IGNORE INTO sid(audio, code, num, name) VALUES ('a','HO',46,'Fun Hat')")
    sdb.con.execute("INSERT OR IGNORE INTO listed(audio, rel, folder, loop) VALUES ('a','Paid/V/Fun_Hat.wav','Open hat',0)")
    sdb.con.commit()
    return pdb, sdb


def build(where: str) -> tuple[str, str]:
    root = os.path.join(where, "Studio")
    shutil.copytree(data_file("patterns"), os.path.join(root, "Patterns", "AI", "Claude", "Psychill"))   # 1.1: patterns
    os.makedirs(os.path.join(root, "Songs", "PS01 Fractal Dawn"), exist_ok=True)
    from sm.samples.library import layout as sample_layout
    sample_layout.make_library(os.path.join(root, "Samples"))      # 0.6: a real (empty) sample library
    os.makedirs(os.path.join(root, "Patches"), exist_ok=True)   # where Patches keeps its library
    seed_libraries()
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
    # 1.69.1: a self-test that HANGS says nothing (1.69.0 stopped on the clean PC with no selftest.txt). faulthandler's
    # timer is a C thread, so it writes every thread's stack to hang.txt even when Python itself is stuck, and ends
    # the process so the build's log can print it.
    import faulthandler
    hang = open(os.path.join(where, "hang.txt"), "w")
    faulthandler.dump_traceback_later(150, exit=True, file=hang)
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
    from sm.patches.library.db import DB
    from sm.samples.library.db import LibraryDB
    from sm.samples.settings import app_dir
    st = step("open the studio", lambda: ST.open_studio(root, DB(), LibraryDB(os.path.join(app_dir(), "library.db"))))

    def make():
        s = st.new_song("PC", "Velvet Dusk")
        assert s.sid == "PC01", s.sid
        s.add_pattern("PCBS001")
        s.sounds().append({"synth": "take5", "origin": "PD003", "role": "pad", "plays_in": ["grvA"]})
        s.save()
        line = s.sounds()[0]
        assert st.slot_of(line) == [16, 15], line
        return f"{s.label}, Take 5 {st.name_of(line)} in {S.slot_text('take5', st.slot_of(line))}"
    step("make a card for PC01 and add a sound and a pattern", make)

    def read():
        files = deluge.read_card(card)
        s = st.song("PC01")
        deluge.apply(s, files[0], st)
        s.save()
        assert [x["id"] for x in s.samples()] == ["HO0046"]
        from sm import grid as G                        # 1.70: one bar is in its arranger
        assert G.of(st.song("PC01")), "the song's arrangement was not read"
        return f"{len(files)} song, {len(s.samples())} sample, read"
    step("read the card's songs", read)

    def names():                                        # 1.71: a name from the card written into the song
        from sm import grid as G
        from sm.instruments.deluge import names as N
        s, f = st.song("PC01"), deluge.read_card(card)[0]
        i = next(i for i, x in enumerate(G.of(s)["sections"]) if x["kind"] == "section")
        assert G.name_section(s, i, "Selftest") and G.name_track(s, "midi16", "Selftest")
        new, did = N.build(f.data, *G.to_write(s))
        assert did["tracks"], "the track's name was not written"
        plan = deluge.write_song(card, f, new, "song")
        assert plan.lines[0].result == "done", plan.lines[0].result
        from sm.patterns import send
        assert deluge.undo_song(card, send.record(plan))[0]["result"] == "done"
        assert deluge.read_card(card)[0].data == f.data, "Undo did not put the song back"
        return "written, checked and undone"
    step("write names into a song and undo it", names)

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
        assert w.patterns.lib is not None and w.patterns.lib.find("PCBS001"), "Patterns didn't read the test library"
        w.open_pattern("PCBS001")
        for _ in range(20):
            app.processEvents(); _t.sleep(0.05)
        w.grab().save(os.path.join(where, "patterns.png"))
        w.show_section("samples")                  # 0.6: the Sample Manager, moved in
        for _ in range(40):
            app.processEvents(); _t.sleep(0.05)
        assert w.samples is not None and w.sections.currentWidget() is w.samples
        w.grab().save(os.path.join(where, "samples.png"))
        w.close()
        return "drawn, with Presets, Patterns and Samples"
    step("open the window", window)

    def delete_and_undo():
        """1.30: a whole song deleted and put back, on the machine it was installed on. The point is the move
        itself — the library's own Trash folder, and Undo — which is the one thing in the app that takes a file
        out of a library, so it is proven on a real install rather than only in a test."""
        from sm import deletion as D
        s = st.song("PC01")
        assert s is not None and os.path.isdir(s.folder)
        plan = D.plan_song(root, s.sid, s.label, s.folder)
        assert plan.ok, [i.problem for i in plan.blocked]
        rec = D.run(plan)
        assert not rec.problems and rec.moves, rec.problems
        assert not os.path.isdir(s.folder), "the song's folder is still there"
        assert D.history(root)[0].title == s.label
        problems = D.undo(root, rec)
        assert not problems, problems
        assert os.path.isdir(s.folder), "Undo did not put the song back"
        n, _freed = D.empty(root)
        return f"{len(rec.moves)} moved to the trash, put back, {n} batch emptied"
    step("delete a song and undo it", delete_and_undo)

    def sound_libs():
        import sys
        import mido  # noqa: F401
        import soundfile  # noqa: F401
        if sys.platform == "win32":                # PortAudio comes inside the Windows wheel only
            import sounddevice  # noqa: F401
            return "soundfile, sounddevice, mido"
        return "soundfile, mido"
    step("load the Presets section's sound and MIDI libraries", sound_libs)

    def shipped_data():
        """1.11: every data file the app needs at run time, opened on the machine it was installed on.

        1.10 shipped without sm/data/sub37_init.bin because the PyInstaller spec listed data files by name
        and nobody added it. The self-test passed, because nothing in it touched the Sub 37. This step is
        here so that cannot happen quietly again: it opens each file rather than checking a path."""
        from sm.patches.library import sub37 as S37
        init = S37.init_data()
        assert len(init) == S37.DATA_LEN, f"the Sub 37 Init Preset is {len(init)} bytes"
        rec = S37.Recipe({"name": "Self Test", "synth": "sub37", "values": {"Filter Cutoff": 4200}})
        msg, left = rec.preset()
        assert len(msg) == 756 and S37.checksum_ok(msg) and not left, "a built Sub 37 preset is not valid"
        # 1.26: thirteen kit guide PDFs were checked here too. The app ships no kit data now.
        # 1.63: it does again - the empty drum program the MPC saved, which every built kit starts from.
        from sm.kits.library import mpcbuild as MB
        head, doc = MB.load(MB.blank_path())
        assert len(doc["data"]["drum"]["instruments"]) == 128 and "\nSerialisableProgramData\n" in head, \
            "the MPC's blank drum program is not the one bench check 37 used"
        return "Sub 37 Init Preset, a built preset, the MPC's blank drum program"
    step("open every data file the app ships", shipped_data)
    faulthandler.cancel_dump_traceback_later()
    lines.append("PASS" if not failed else "FAIL")
    with open(os.path.join(where, "selftest.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 1 if failed else 0
