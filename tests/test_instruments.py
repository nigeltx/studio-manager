"""The instrument registry (spec section 33, app 1.69): one package per instrument, asked by the rest of the app."""
import os
import re

import pytest

from sm import instruments as I
from sm.instruments.base import Instrument

KEYS = ("take5", "sub37", "iridium", "deluge", "mpc")

# Where an instrument is still named in quotes outside sm/instruments, file by file, on the day 1.69 landed. Every
# 1.69.x step moves an instrument's code into its package and LOWERS these numbers; nothing may raise one or add a
# file. When the dict is empty the job in spec 33.6 is done, and this test keeps it done.
ALLOWED = {
    "sm/deluge.py": 6,
    "sm/kits/library/delugekit.py": 1,
    "sm/kits/library/layout.py": 5,
    "sm/kits/library/mpcbuild.py": 1,
    "sm/kits/library/mpcids.py": 1,
    "sm/kits/library/mpckits.py": 1,
    "sm/kits/library/mpcsources.py": 1,
    "sm/kits/ui/main_window.py": 9,
    "sm/mpcsong.py": 3,
    "sm/patches/drivers/deluge.py": 10,
    "sm/patches/drivers/sub37.py": 6,
    "sm/patches/drivers/take5.py": 5,
    "sm/patches/library/duplicates.py": 1,
    "sm/patches/library/factory.py": 12,
    "sm/patches/library/formats.py": 12,
    "sm/patches/library/patchrequest.py": 11,
    "sm/patches/library/ptypes.py": 1,
    "sm/patches/library/rebuild.py": 1,
    "sm/patches/library/scanner.py": 4,
    "sm/patches/library/search.py": 1,
    "sm/patches/library/sub37.py": 3,
    "sm/patches/library/sub37random.py": 1,
    "sm/patches/library/take5.py": 3,
    "sm/patches/library/take5random.py": 1,
    "sm/patches/library/userslots.py": 1,
    "sm/patches/ui/bankview.py": 5,
    "sm/patches/ui/details.py": 1,
    "sm/patches/ui/main_window.py": 35,
    "sm/patches/ui/sub37_ui.py": 5,
    "sm/patches/ui/synths.py": 12,
    "sm/patches/ui/take5_ui.py": 3,
    "sm/patches/ui/userslots.py": 15,
    "sm/patterns/model.py": 2,
    "sm/patterns/settings.py": 1,
    "sm/patterns/ui/main_window.py": 6,
    "sm/patterns/ui/mapping.py": 4,
    "sm/patterns/ui/send_ui.py": 4,
    "sm/regenre.py": 2,
    "sm/samples/library/reorganize.py": 1,
    "sm/samples/library/search.py": 2,
    "sm/samples/ui/main_window.py": 13,
    "sm/samples/ui/mpc_ui.py": 2,
    "sm/samples/ui/tags_ui.py": 2,
    "sm/selftest.py": 6,
    "sm/settings.py": 1,
    "sm/sheet.py": 3,
    "sm/song.py": 3,
    "sm/studio.py": 1,
    "sm/ui/card.py": 5,
    "sm/ui/dialogs.py": 5,
    "sm/ui/main_window.py": 24,
    "sm/usb/link.py": 2
}


def _named():
    rx = re.compile(r"""(["'])(%s)\1""" % "|".join(KEYS))
    out = {}
    for dp, _, fns in os.walk("sm"):
        if dp.replace(os.sep, "/").startswith("sm/instruments"):
            continue
        for f in fns:
            if f.endswith(".py"):
                p = os.path.join(dp, f).replace(os.sep, "/")
                n = len(rx.findall(open(p, encoding="utf-8").read()))
                if n:
                    out[p] = n
    return out


def test_nothing_outside_the_packages_names_an_instrument_more_than_it_did():
    now = _named()
    grew = {p: (ALLOWED.get(p, 0), n) for p, n in now.items() if n > ALLOWED.get(p, 0)}
    assert not grew, ("an instrument is named outside sm/instruments (was, now): %s - ask the registry instead "
                      "(spec 33)" % grew)
    shrank = {p: (n, now.get(p, 0)) for p, n in ALLOWED.items() if now.get(p, 0) < n}
    assert not shrank, "well done - lower these in ALLOWED so they stay down: %s" % shrank


def test_every_package_describes_itself():
    for key in I.PACKAGES:
        i = I.get(key)
        assert isinstance(i, Instrument) and i.key == key and i.label and i.roles, key
        assert set(i.roles) <= {"presets", "card", "kits", "samples", "patterns", "songs"}
    assert I.keys() == I.PACKAGES


def test_presets_tables_come_from_the_registry():
    from sm.patches.library import db, formats, layout, ptypes, rebuild, search, songcopy
    from sm.patches.ui import audition, session, synths
    from sm.patches.midi import hub
    assert layout.SYNTH_ORDER == ("take5", "sub37", "deluge", "iridium")      # unchanged by 1.69
    assert layout.REBUILT == ("take5", "sub37", "deluge")
    assert set(rebuild.EXT) == set(layout.SYNTH_ORDER) == set(formats.SYNTH_LABEL)
    assert rebuild.EXT["iridium"] == ".qpat" and rebuild.EXT["deluge"] == ".XML"
    assert ptypes.TAGS_FIRST == {"iridium"} and songcopy.RENAMEABLE == ("take5", "iridium")
    assert search.SYNTH_ALIASES["moog"] == "sub37" and search.SYNTH_ALIASES["t5"] == "take5"
    assert search.SYNTH_ALIASES["iridium"] == "iridium"                       # new in 1.69
    assert db.FACTORY_BANKS_DEFAULT["take5"] == "F1-F16" and db.FACTORY_BANKS_DEFAULT["sub37"] == "1-9"
    assert audition.AUDITION_SYNTHS == ("take5", "sub37")
    assert session.SYNTHS == synths.READ_SYNTHS == ("take5", "sub37", "deluge")
    assert set(synths.HOW) == {"take5", "sub37", "deluge"}
    assert hub.DEVICES["sub37"] == ("moog sub 37", "subsequent 37", "sub 37") and "keylab" in hub.DEVICES
    assert hub.NOT_IT["deluge"] == ("midiin2", "midiin3", "midiout2", "midiout3")


def test_the_song_card_asks_the_registry():
    from sm import genres, song as S
    assert set(genres.SYNTHS) == {"take5", "sub37", "deluge", "iridium"}
    assert genres.SYNTHS["take5"]["channel"] == 16 and genres.SYNTHS["sub37"]["clip"] == "SUB 37"
    assert not genres.SYNTHS["deluge"]["copies"] and genres.SYNTHS["iridium"]["copies"]
    assert S.slot_text("take5", (16, 15)) == "U16-15" and S.slot_text("sub37", (9, 12)) == "9-12"
    assert S.slot_text("iridium", (0, 7001)) == "7001"
    assert S.parse_slot("iridium", "7001") == [0, 7001] and S.parse_slot("take5", "U3-7") == [3, 7]
    assert S.program_for("take5", (16, 15)) == (None, 15, 14)
    assert S.program_for("sub37", (16, 16)) == (None, 1, 127) and S.program_for("sub37", (9, 4)) == (None, 1, 3)
    assert S.program_for("iridium", (0, 7001)) is None
    assert S.slot_text("syntakt", (1, 2)) == "1-02"                           # a retired one: the plain shape
    assert genres.synth_label("syntakt") == "Syntakt"


def test_kits_codes_keep_the_retired():
    from sm.kits.library import ids, layout
    assert ids.SYNTH_CODE == {"syntakt": "SY", "deluge": "DL", "mpc": "MP"}
    assert ids.GIVEN_OUT == ("deluge", "mpc")
    assert layout.SYNTH_DIR == {"syntakt": "Syntakt", "deluge": "Deluge", "mpc": "MPC"}
    assert layout.SYNTHS == ("deluge", "mpc")


def test_find_and_label():
    assert I.find("Moog") == "sub37" and I.find("Take 5") == "take5" and I.find("nope") == ""
    assert I.label("iridium") == "Iridium" and I.label("syntakt") == "Syntakt"
    with pytest.raises(ValueError):
        I.with_role("drums")


def test_the_installer_bundles_every_instrument_package():
    """The registry imports its packages by name, which PyInstaller cannot follow: 1.69.0's installed app hung on
    the clean PC because none of them were in it. The build has to collect them itself."""
    import os
    spec = open(os.path.join(os.path.dirname(__file__), "..", "packaging", "sm.spec"), encoding="utf-8").read()
    assert 'collect_submodules("sm.instruments")' in spec and "sys.path.insert(0, ROOT)" in spec
    import inspect
    from sm import instruments
    src = inspect.getsource(instruments._load)
    assert "importlib" not in src
    for name in instruments.PACKAGES:                # each package is imported where the build can see it
        assert name in src.split("from . import", 1)[1].split("\n", 1)[0]
