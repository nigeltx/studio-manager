"""1.49: reading the Waldorf Iridium's patch files.

The four `.qpat` files in `tests/patches/data/iridium` are Nigel's own, captured 12 Dec 2026 from the
library he put in `Patches\\Iridium\\Sources\\Factory`. Each is here because it is the only example of
something:

    00001-Distant Galaxies Wheel 3   v9, the ordinary case, with all four attributes filled in
    00184-Roslin Pad                 attributes that name TWO types (FX and Pad), and a name that names one
    00202-BT Sabers of Sinai         v8, TWO LAYERS, and no attributes at all
    00403-PPG And Some WMF           the smallest file in his library (78,372 bytes) and the only v6

The format was established by measurement rather than from the third-party specification, which describes a
later version than any of his: see `sm/instruments/iridium/qpat.py`. The check that matters is that the parser
accounts for **every byte** - that is what makes the header offsets more than a plausible story.
"""
import os
import struct

import pytest
from PySide6.QtWidgets import QApplication

from sm.patches.library import formats as F
from sm.patches.library import ptypes
from sm.instruments.iridium.qpat import MAGIC, FormatError, describe, layers, read_qpat

DATA = os.path.join(os.path.dirname(__file__), "data", "iridium")
FILES = {"galaxies": "00001-Distant Galaxies Wheel 3.qpat",
         "roslin": "00184-Roslin Pad.qpat",
         "sabers": "00202-BT Sabers of Sinai.qpat",
         "ppg": "00403-PPG And Some WMF.qpat"}


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def raw(key):
    with open(os.path.join(DATA, FILES[key]), "rb") as f:
        return f.read()


def patch(key):
    return read_qpat(raw(key), FILES[key])[0]


# ------------------------------------------------------------------ the format, on his own files
@pytest.mark.parametrize("key", list(FILES))
def test_every_byte_is_accounted_for(key):
    """The one check that makes the header offsets believable rather than plausible: the parameter count and
    the resource table together land exactly on the end of the file."""
    d = raw(key)
    assert layers(d)[-1].end == len(d)


def test_the_header_reads_what_the_instrument_shows():
    p = layers(raw("galaxies"))[0]
    assert p.version == 9
    assert p.name == "Distant Galaxies Wheel 3"
    assert p.author == "Lukas S."
    assert p.bank == "ZK"
    assert p.attrs == ["Pad", "Synth", "Atmo", "Epic"]
    assert p.count == 2163
    # and the arithmetic that proves those offsets are right
    assert 512 + 68 * p.count == 147596 == p.end


def test_a_multi_layer_patch_is_whole_patches_concatenated():
    """His `BT Sabers of Sinai` is two layers. They are found by looking for the magic again where the
    previous layer ended - NOT by the header's layer-offset fields, which hold junk on these versions."""
    d = raw("sabers")
    ls = layers(d)
    assert len(ls) == 2
    assert [x.name for x in ls] == ["BT Sabers of Sinai"] * 2
    assert ls[1].start == ls[0].end
    assert struct.unpack_from("<I", d, ls[1].start)[0] == MAGIC
    # the fields the third-party spec puts the layer offsets in are not offsets here
    assert struct.unpack_from("<H", d, 428)[0] != len(ls)


def test_a_multi_layer_patch_is_one_sound():
    """Layers are one sound played layered or split, so the library gets one patch, not two."""
    got = read_qpat(raw("sabers"), FILES["sabers"])
    assert len(got) == 1
    assert got[0].layers == 2


def test_the_five_digit_prefix_is_not_in_the_file():
    """So it is an import position, not identity - which is why the hash is of the bytes."""
    d = raw("galaxies")
    assert b"00001" not in d[:512]
    assert read_qpat(d, "00001-Distant Galaxies Wheel 3.qpat")[0].name == "Distant Galaxies Wheel 3"
    # the same bytes under another number are the same sound
    assert read_qpat(d, "09999-Whatever.qpat")[0].sound_hash == read_qpat(d, FILES["galaxies"])[0].sound_hash


def test_a_patch_with_no_attributes_is_read_anyway():
    p = patch("sabers")
    assert p.name == "BT Sabers of Sinai"
    assert p.tags == []


def test_the_oldest_version_in_his_library_reads():
    """v6, and the smallest file he has. Three format versions are in one library (6, 8, 9), which is why
    nothing here branches on the version: every field this reader uses sits at the same offset in all of
    them, and the size arithmetic proves it per file rather than per version."""
    p = patch("ppg")
    assert p.version == 6
    assert p.name == "PPG And Some WMF"
    assert p.meta_tags == ["Wolfram Franke", "WMF"]
    assert len(raw("ppg")) == 78372


def test_parameters_are_a_flat_dictionary():
    params = layers(raw("galaxies"))[0].params(raw("galaxies"))
    assert len(params) > 2000
    assert params["Osc1Type"] == 3.0
    assert "Osc1CoarsePitch" in params


def test_describe_says_what_is_in_a_file():
    assert "2 layers" in describe(raw("sabers"))
    assert "v9" in describe(raw("galaxies"))


# ------------------------------------------------------------------ refusing what it cannot read
def test_a_file_that_is_not_a_patch_is_refused():
    with pytest.raises(FormatError, match="magic"):
        layers(b"\x00" * 600)


def test_an_empty_file_is_refused():
    with pytest.raises(FormatError):
        layers(b"")


def test_a_truncated_patch_is_refused_not_half_read():
    d = raw("galaxies")[:1000]
    with pytest.raises(FormatError, match="past the end"):
        layers(d)


def test_a_header_that_is_cut_short_is_refused():
    with pytest.raises(FormatError, match="shorter than its own header"):
        layers(raw("galaxies")[:100])


# ------------------------------------------------------------------ into the library
def test_the_dispatcher_knows_the_extension():
    got = F.read_file(raw("galaxies"), FILES["galaxies"], None)
    assert len(got) == 1 and got[0].synth == "iridium"
    assert ".qpat" in F.PATCH_EXT
    assert F.SYNTH_LABEL["iridium"] == "Iridium"


def test_attributes_become_tags_and_the_author_and_bank_do_not():
    """The author and the bank are worth searching for and say nothing about what a sound IS, so they are
    kept apart - the type guess reads only tags with origin "file"."""
    p = patch("galaxies")
    assert p.tags == ["Pad", "Synth", "Atmo", "Epic"]
    assert p.meta_tags == ["Lukas S.", "ZK"]


def test_the_type_comes_from_the_attributes_not_the_name():
    """Nigel, 12 Dec 2026, choosing attributes over the name guess. "Stargate" names no type and its
    attributes do."""
    types, why = ptypes.guess("Distant Galaxies Wheel 3", ["Pad", "Synth", "Atmo", "Epic"], [], tags_first=True)
    assert types == ["Pad"]
    assert "Pad" in why


def test_all_the_types_the_attributes_name_are_kept():
    """His `Roslin Pad` is tagged Granular, FX, Pad, Synth. Taking the FIRST matching tag made it FX alone -
    worse than the name it was meant to beat - so every type the tags name is kept."""
    p = patch("roslin")
    assert p.tags == ["Granular", "FX", "Pad", "Synth"]
    types, _why = ptypes.guess(p.name, p.tags, [], tags_first=True)
    assert set(types) == {"FX", "Pad"}


def test_atmo_names_a_pad():
    """The rule had `atmos` and his files say `Atmo`, so two of the four sampled patches typed as Unknown."""
    assert ptypes.types_in("atmo") == ["Pad"]
    assert ptypes.types_in("atmos") == ["Pad"]
    assert ptypes.types_in("atmosphere") == ["Pad"]


def test_the_name_is_still_read_when_no_attribute_names_a_type():
    types, why = ptypes.guess("Fat Bass Thing", ["Granular", "Kernels"], [], tags_first=True)
    assert types == ["Bass"] and why == "name"


def test_other_synths_still_read_the_name_first():
    """`tags_first` is the Iridium's alone: every other synth names a patch and says nothing else."""
    assert ptypes.TAGS_FIRST == {"iridium"}
    types, why = ptypes.guess("Big Pad", ["Bass"], [])
    assert types == ["Pad"] and why == "name"


def test_the_iridium_has_slots_but_no_channel():
    """1.49 said "no slots": there was no route at all. 1.67 has one - files on a transfer card, Import on the
    instrument - and a record of what is in each slot, so a song's sound line shows a slot. The channel stays None:
    Nigel loads a patch by hand, and nothing selects a program on it (17 Dec 2026)."""
    from sm import genres
    from sm import song as S
    assert genres.SYNTHS["iridium"]["copies"] is True
    assert genres.SYNTHS["iridium"]["channel"] is None
    assert genres.synth_label("iridium") == "Iridium"
    assert S.parse_slot("iridium", "7003") == [0, 7003] and S.slot_text("iridium", [0, 7003]) == "7003"
    assert S.parse_slot("iridium", "0") is None and S.parse_slot("iridium", "10000") is None
    assert S.program_text("iridium", [0, 7003]) == ""


def test_there_is_still_no_waldorf_sysex():
    """A guard, not a formality. The Iridium has no SysEx patch dump and Waldorf publish no model ID, so nothing may
    build a message carrying Waldorf's 3E - the Sub 37 lost its firmware to an opcode sweep (7 Dec 2026). The one
    thing the app asks it over USB is the loaded patch's name, by universal MIDI-CI (sm/instruments/iridium/midici.py)."""
    import sm.patches.drivers as drivers
    names = [n.lower() for n in os.listdir(os.path.dirname(drivers.__file__))]
    assert not any("iridium" in n or "waldorf" in n for n in names)
    import inspect
    from sm.instruments.iridium import midici
    src = inspect.getsource(midici)
    assert "0x3E" not in src and "0x3e" not in src
    for msg in (midici.discovery(5), midici.pe_caps(5, 9), midici.pe_get(5, 9, 1, "ChannelList")):
        assert msg[:4] == bytes([0xF0, 0x7E, 0x7F, 0x0D]) and msg[-1] == 0xF7
        assert all(b < 0x80 for b in msg[1:-1])


def test_the_types_are_in_a_canonical_order():
    """Otherwise one patch stores "FX,Pad" and the next "Pad,FX" for the same pair, and anything that
    groups on the stored string sees two kinds. `types_in` was already canonical; the tag path is now too."""
    a, _ = ptypes.guess("x", ["FX", "Pad"], [], tags_first=True)
    b, _ = ptypes.guess("x", ["Pad", "FX"], [], tags_first=True)
    assert a == b == ["Pad", "FX"]                       # ALL_TYPES order, not attribute order
    assert ptypes.pack(a) == ptypes.pack(b)


# ------------------------------------------------------------------ what the window must not promise
def test_the_iridium_is_a_target_shown_as_a_list():
    """1.67: a target now that there is a route. Its slots are one numbered run, not 16x16 banks, so it is shown as
    the list and never handed to BankView, which raises for a synth it has no layout for."""
    import inspect
    from sm.patches.ui import main_window as mw
    assert "iridium" in mw.SYNTH_ORDER and "iridium" in mw.TARGET_SYNTHS
    from sm import instruments
    assert instruments.get("iridium").slots_as_list            # 1.69: its description says so (spec 33)
    src = inspect.getsource(mw.MainWindow._scope_changed)
    assert "slots_as_list" in src and "not as_list" in src


def test_the_audition_panel_says_why_rather_than_something_false(qapp):
    """The fallback for a synth that cannot be auditioned is "not a single sound", which is untrue of an
    Iridium patch and would send him looking for a fault in the file."""
    from sm.patches.ui.audition import AuditionPanel, AUDITION_SYNTHS
    assert "iridium" not in AUDITION_SYNTHS

    from PySide6.QtCore import QObject, Signal

    class _Session(QObject):
        transport_changed = Signal(bool)
        state = {}
        transport = type("T", (), {"running": staticmethod(lambda: False)})()
        restart_transport = False
        def ready(self, syn): return False

    class _DB:
        def setting(self, key, default=None): return default
        def tags_for(self, h): return []
    panel = AuditionPanel(_Session(), _DB())
    panel.show_row({"synth": "iridium", "kind": "sound", "hash": "x"})
    said = panel.safe.text()
    assert "not a single sound" not in said
    assert "SysEx" in said and "on the instrument itself" in said
    assert not panel.load_btn.isEnabled()


# ---------------------------------------------------------------- the rebuild (1.50.1)
def test_every_synth_in_synth_order_has_a_file_extension():
    """The test that would have caught `KeyError: 'iridium'`.

    1.49 put the Iridium in the library and in `layout.SYNTH_ORDER`, and nothing added it to `rebuild.EXT`.
    Every test passed, because none of them ran a rebuild over a library that actually held an Iridium
    patch. It surfaced on Nigel's PC the first time a rebuild ran after his 1,248 patches were scanned —
    `targets()` does `EXT[w.synth]` — and it took the app down with it.

    **A table keyed by synth covers every synth in SYNTH_ORDER.** That is the rule, asserted rather than
    remembered, so the next instrument cannot repeat it."""
    from sm.patches.library import layout, rebuild
    missing = [s for s in layout.SYNTH_ORDER if s not in rebuild.EXT]
    assert not missing, f"rebuild.EXT has no extension for {missing}"
    from sm.patches.library.formats import SYNTH_LABEL
    assert not [s for s in layout.SYNTH_ORDER if s not in SYNTH_LABEL]


def test_the_iridium_is_not_rebuilt():
    """A rebuilt `Patches\\<Type>` view is the by-type copy you would browse or carry to a device, and 1.67 sends
    Iridium patches to the transfer card straight from the library, so it buys nothing. His library
    is 1,248 `.qpat` files and 152 MB, so rebuilding it would put a second 152 MB on Drive for a synth
    nothing can be sent to — while the Patches section already lists it by type without copying a byte."""
    from sm.patches.library import layout, rebuild
    assert "iridium" in layout.SYNTH_ORDER
    assert "iridium" not in layout.REBUILT
    assert set(layout.REBUILT) | {"iridium"} == set(layout.SYNTH_ORDER)
    # the default is REBUILT, so a caller that passes nothing never reaches the Iridium
    import inspect
    assert inspect.signature(rebuild.plan).parameters["synths"].default == layout.REBUILT
    src = inspect.getsource(rebuild._prune_empty)
    assert "REBUILT" in src and "SYNTH_ORDER" not in src, "pruning walks the rebuilt synths only"


def test_the_rebuild_window_and_its_offer_use_the_rebuilt_list():
    """`open_rebuild` and the after-a-scan offer both took `layout.SYNTH_ORDER`, which is how the Iridium
    reached `plan()` on Nigel's PC even though nothing asked for it."""
    import inspect
    from sm.patches.ui import main_window as mw
    src = inspect.getsource(mw.MainWindow.open_rebuild)
    assert "layout.REBUILT" in src and "layout.SYNTH_ORDER" not in src
    assert "layout.REBUILT" in inspect.getsource(mw.MainWindow._scan_done)
