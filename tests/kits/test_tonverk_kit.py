"""The Tonverk as a drum target (1.74): the Deluge kit that plays DRUMS-3 patterns on two Tonverk tracks.

`PROVEN` is what his Tonverk played on 1 Jan 2027 in the bench test: track 1 on channel 10 and track 2 on
channel 11, both answering the same eight notes. Change it only with a new bench test.
"""
import pytest

from sm.kits.library import delugekit
from sm.kits.library import drumkits as D
from sm.patterns import send
from sm.patterns import standards as S
from sm.patterns.ui import mapping

NOTES = (60, 62, 64, 65, 67, 69, 71, 72)
TRACK_1 = ("kick", "snare", "chat", "ohat", "rim", "clap", "ride", "crash")
TRACK_2 = ("shaker", "toml", "tomm", "tomh", "perc", "perc2", "perc3", "perc4")
PROVEN = ([(v, 10, n) for v, n in zip(TRACK_1, NOTES)] + [(v, 11, n) for v, n in zip(TRACK_2, NOTES)]
          + [("kick2", 11, 72)])


@pytest.fixture
def stds():
    return S.load()


def test_every_row_plays_what_the_bench_test_heard(stds):
    rows = delugekit.read_xml(D.kit_xml("Tonverk", stds))
    voices = [v for _r, v, _l, _at in D.rows("Tonverk", stds)]
    assert [(v, r.channel, r.note) for v, r in zip(voices, rows)] == PROVEN
    assert {r.kind for r in rows} == {delugekit.MIDI}
    assert rows[0].name == "Kick" and rows[-1].name == "Kick 2"


def test_only_the_rumble_shares_a_sound(stds):
    """The same note on both tracks is two sounds. Read as notes, kick and shaker would be "shared"."""
    std = stds["Tonverk"]
    assert {v for v in S.VOICE_ORDER if S.shared(std, v)} == {"kick2", "perc4"}
    assert S.shared(std, "kick") == []


def test_track_two_follows_track_one_and_stops_at_sixteen(stds):
    assert {ch for ch, _n in D.row_channels("Tonverk", stds, 3)} == {3, 4}
    assert {ch for ch, _n in D.row_channels("Tonverk", stds, 15)} == {15, 16}
    for bad in (0, 16):
        with pytest.raises(D.KitError):
            D.kit_xml("Tonverk", stds, channel=bad)


def test_the_other_kits_still_use_one_channel(stds):
    assert D.row_channels("MPC", stds) == [(10, n) for n in range(36, 53)]
    assert {ch for ch, _n in D.row_channels("Syntakt", stds, 16)} == {16}


def test_it_is_on_the_card_but_never_sent(stds):
    std = stds["Tonverk"]
    assert not S.is_deluge_kit(std)
    assert mapping.reach(std) == "kit"


def test_a_cell_reads_back_as_the_place_it_shows(stds):
    std = stds["Tonverk"]
    for v in std["places"]:
        assert S.parse(std, S.text(std, v)) == S.place(std, v), v
    assert S.text(std, "shaker") == "track 2 sound 1 · note 60"
    assert S.parse(std, "track 2 note 64") == 10
    assert S.parse(std, "16") == 15


@pytest.mark.parametrize("said", ["note 64", "track 3 sound 1", "track 1 sound 9", "track 1 note 61", "17", "0"])
def test_a_cell_that_names_no_one_sound_is_not_guessed_at(stds, said):
    assert S.parse(stds["Tonverk"], said) is None


def test_written_to_a_card_and_undone(tmp_path, stds):
    card, kits = tmp_path / "card", str(tmp_path / "Kits")
    (card / "KITS").mkdir(parents=True)
    other = card / "KITS" / "SYNTAKT.XML"
    other.write_bytes(b"<kit>his</kit>")
    t = send.CardTarget(str(card))
    data = D.kit_xml("Tonverk", stds).encode()
    D.write(D.plan("Tonverk", data, t), t, kits)
    assert (card / "KITS" / "TONVERK.XML").read_bytes() == data
    D.undo(kits, t)
    assert not (card / "KITS" / "TONVERK.XML").exists()
    assert other.read_bytes() == b"<kit>his</kit>"


def test_the_dialog_shows_both_tracks(tmp_path, stds):
    from PySide6.QtWidgets import QApplication
    from sm.kits.ui.drumkits_ui import DelugeKitsDialog
    QApplication.instance() or QApplication([])
    d = DelugeKitsDialog(None, str(tmp_path), None, stds)
    d.pick.setCurrentIndex(list(D.KITS).index("Tonverk"))
    d.channel.setValue(10)
    heads = [d.table.horizontalHeaderItem(c).text() for c in range(d.table.columnCount())]
    assert heads == ["Row", "Voice", "Track", "Sound", "Channel", "Note sent"]

    def row(r):
        return [d.table.item(r, c).text() for c in range(2, 6)]
    assert row(0) == ["1", "1", "10", "C3  (60)"]
    assert row(8) == ["2", "1", "11", "C3  (60)"]
    d.channel.setValue(12)
    assert row(8)[2] == "13" and d.second.text() == "and 13"
    d.channel.setValue(16)
    assert d.channel.value() == 15, "track 2 needs a channel too"
    d.pick.setCurrentIndex(list(D.KITS).index("MPC"))
    assert d.channel.maximum() == 16 and d.second.text() == ""
    d.channel.setValue(10)
    d.close()
