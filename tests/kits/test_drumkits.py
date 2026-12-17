"""Deluge drum kits (1.64): the Syntakt standing in for the MPC.

Nigel, 16 Dec 2026, after settling the Syntakt's rows one by one: *I indeed need the mapping kept in the app*,
and of the two options, the one where the app writes the Deluge kit too. The table in
`test_the_syntakt_rows_are_nigels` is his, copied from the chat; change it only when he changes it.
"""
from __future__ import annotations

import os

import pytest

from sm.kits.library import delugekit
from sm.kits.library import drumkits as D
from sm.patterns import send
from sm.patterns import standards as S
from sm.patterns.ui import mapping

# (row, voice, Syntakt track, note name) - his table of 16 Dec 2026, rim and toms swapped, channel 10
NIGELS = [
    (1, "kick", 9, "G#-2"), (2, "snare", 10, "A-2"), (3, "chat", 1, "C-2"), (4, "ohat", 2, "C#-2"),
    (5, "rim", 11, "A#-2"), (6, "clap", 4, "D#-2"), (7, "ride", 12, "B-2"), (8, "crash", 12, "B-2"),
    (9, "shaker", 5, "E-2"), (10, "toml", 3, "D-2"), (11, "tomm", 3, "D-2"), (12, "tomh", 3, "D-2"),
    (13, "perc", 6, "F-2"), (14, "perc2", 7, "F#-2"), (15, "perc3", 6, "F-2"), (16, "perc4", 7, "F#-2"),
    (17, "kick2", 8, "G-2"),
]


@pytest.fixture
def stds():
    return S.load()


def test_note_names_are_the_deluges():
    assert S.note_name(0) == "C-2"
    assert S.note_name(60) == "C3"          # middle C, as the Deluge and the MPC name it
    assert S.note_name(36) == "C1"          # DRUMS-3's kick, pad A01


def test_the_syntakt_rows_are_nigels(stds):
    got = [(row, v, note + 1, S.note_name(note)) for row, v, _label, note in D.rows("Syntakt", stds)]
    assert got == NIGELS
    assert D.channel_of("Syntakt", stds) == 10


def test_the_mpc_kit_is_drums3_pads(stds):
    notes = [note for _r, _v, _l, note in D.rows("MPC", stds)]
    assert notes == list(range(36, 53)), "pads A01-A16 then the rumble on B01"


def test_the_kit_reads_back_through_the_apps_own_reader(stds):
    """The written kit is a Deluge kit by the app's own parser: seventeen MIDI rows, channel 10, the notes above."""
    rows = delugekit.read_xml(D.kit_xml("Syntakt", stds))
    assert len(rows) == 17
    assert {r.kind for r in rows} == {delugekit.MIDI}
    assert {r.channel for r in rows} == {10}
    assert [r.note for r in rows] == [S.place(stds["Syntakt"], v) for _row, v, _t, _n in NIGELS]
    assert rows[0].name == "Kick" and rows[-1].name == "Kick 2"


def test_the_channel_can_be_changed(stds):
    rows = delugekit.read_xml(D.kit_xml("Syntakt", stds, channel=11))
    assert {r.channel for r in rows} == {11}
    with pytest.raises(D.KitError):
        D.kit_xml("Syntakt", stds, channel=17)


def test_a_voice_with_no_note_stops_the_kit_rather_than_guessing(stds):
    S.set_place(stds["Syntakt"], "ride", None, "taken out")
    with pytest.raises(D.KitError, match="Ride"):
        D.rows("Syntakt", stds)


def test_the_syntakt_is_on_the_card_but_never_sent(stds):
    std = stds["Syntakt"]
    assert not S.is_deluge_kit(std), "patterns go in DRUMS-3; the KIT folds the voices, not a second file"
    assert mapping.reach(std) == "kit"
    assert "kit" in mapping.REACH_WORDS


def test_every_drums3_voice_places_on_the_syntakt(stds):
    order = S.row_names(stds["DRUMS-3"])
    assert all(S.place(stds["Syntakt"], v) is not None for v in order)


def test_a_card_cell_reads_back_as_the_note_it_shows(stds):
    std = stds["Syntakt"]
    for _row, v, track, name in NIGELS:
        cell = S.text(std, v)
        assert cell.startswith(f"track {track} ") and name in cell
        assert S.parse(std, cell) == S.place(std, v), cell
    assert S.parse(std, "track 3") == 2
    assert S.parse(std, "5") == 5


# ------------------------------------------------------------------ writing, on a card in a reader
def _card(tmp_path):
    root = tmp_path / "card"
    (root / "KITS").mkdir(parents=True)
    return str(root)


def test_write_new_then_up_to_date(tmp_path, stds):
    card, kits = _card(tmp_path), str(tmp_path / "Kits")
    data = D.kit_xml("Syntakt", stds).encode()
    p = D.write(D.plan("Syntakt", data, send.CardTarget(card)), send.CardTarget(card), kits)
    assert p.lines[0].kind == "new" and p.lines[0].result == "done"
    with open(os.path.join(card, "KITS", "SYNTAKT.XML"), "rb") as f:
        assert f.read() == data
    assert D.plan("Syntakt", data, send.CardTarget(card)).lines[0].kind == "uptodate"
    assert D.last_write(kits)["lines"][0]["path"] == "KITS/SYNTAKT.XML"


def test_replace_keeps_the_old_kit_and_undo_puts_it_back(tmp_path, stds):
    card, kits = _card(tmp_path), str(tmp_path / "Kits")
    old = b"<kit>his old fourteen-row Syntakt kit</kit>"
    with open(os.path.join(card, "KITS", "SYNTAKT.XML"), "wb") as f:
        f.write(old)
    data = D.kit_xml("Syntakt", stds).encode()
    p = D.plan("Syntakt", data, send.CardTarget(card))
    assert p.lines[0].kind == "replace"
    D.write(p, send.CardTarget(card), kits)
    assert p.lines[0].trash.startswith("SM_TRASH/")
    with open(os.path.join(card, *p.lines[0].trash.split("/")), "rb") as f:
        assert f.read() == old, "the replaced kit is kept, never deleted"

    steps = D.undo(kits, send.CardTarget(card))
    assert [s["result"] for s in steps] == ["done"]
    with open(os.path.join(card, "KITS", "SYNTAKT.XML"), "rb") as f:
        assert f.read() == old
    assert D.last_write(kits) is None


def test_undo_leaves_a_kit_the_deluge_has_changed_since(tmp_path, stds):
    card, kits = _card(tmp_path), str(tmp_path / "Kits")
    data = D.kit_xml("Syntakt", stds).encode()
    D.write(D.plan("Syntakt", data, send.CardTarget(card)), send.CardTarget(card), kits)
    with open(os.path.join(card, "KITS", "SYNTAKT.XML"), "wb") as f:
        f.write(b"<kit>saved again on the Deluge</kit>")
    steps = D.undo(kits, send.CardTarget(card))
    assert steps[0]["result"].startswith("skipped")
    assert os.path.exists(os.path.join(card, "KITS", "SYNTAKT.XML"))
    assert D.last_write(kits) is not None, "not undone, so it stays the last write"


def test_the_template_ships(stds):
    assert os.path.exists(D.template_path())


# ------------------------------------------------------------------ the dialog, driven for real
def test_the_dialog_writes_the_kit(tmp_path, monkeypatch, stds):
    from PySide6.QtWidgets import QApplication, QMessageBox
    from tests.conftest import pump_until
    from sm.kits.ui.drumkits_ui import DelugeKitsDialog
    app = QApplication.instance() or QApplication([])
    card, kits = _card(tmp_path), str(tmp_path / "Kits")

    class Hooks:
        def deluge_source(self):
            return card

        def deluge_busy(self, who):
            return False

        def take_deluge(self, who):
            return True

        def give_deluge(self, who):
            pass

    said = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: said.append(a[2]))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: said.append("WARN " + a[2]))
    d = DelugeKitsDialog(None, kits, Hooks(), stds)
    d.pick.setCurrentIndex(list(D.KITS).index("Syntakt"))
    assert d.table.rowCount() == 17
    assert d.table.horizontalHeaderItem(2).text() == "Track"
    assert d.table.item(0, 2).text() == "9" and d.table.item(0, 3).text().startswith("G#-2")
    d.write()
    path = os.path.join(card, "KITS", "SYNTAKT.XML")
    assert pump_until(app, lambda: any(s.startswith("Written") for s in said), 10), said
    assert len(delugekit.read_file(path)) == 17
    d.pick.setCurrentIndex(list(D.KITS).index("MPC"))
    assert d.table.columnCount() == 3, "no Track column for the MPC"
    d.close()
