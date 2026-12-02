"""Scanning reports bytes within a file, not just which file (1.18.2).

A Deluge song is the biggest XML on the card and comes back 512 bytes at a time over USB, so a scan that only
says which file it is on sits on one name for the whole read and looks stuck — which is how Nigel reported it
(2 Dec 2026: "Samples seems to get stuck when scanning, this time on SONGS/Ht01.XML").
"""
from __future__ import annotations

from sm.samples.index.xmlrefs import scan_card

SONG = b'<song><fileName>SAMPLES/KICK.WAV</fileName></song>'


class FakeCard:
    """A card whose reads arrive in blocks, like the real one over USB."""

    def __init__(self, data=SONG, blocks=4):
        self.data, self.blocks = data, blocks

    def stat(self, rel):
        return len(self.data), 1.0

    def resolve(self, path):
        return path

    def read_bytes(self, rel, progress=None, fresh=False):
        step = max(1, len(self.data) // self.blocks)
        for got in range(step, len(self.data) + step, step):
            got = min(got, len(self.data))
            if progress:
                progress(got, len(self.data))
        return self.data


def test_scan_card_reports_bytes_as_they_arrive():
    seen = []
    doc = scan_card(FakeCard(), "SONGS/HT01.XML", progress=lambda got, total: seen.append((got, total)))
    assert doc.refs, "the file should still be parsed"
    assert len(seen) > 1, "a block-by-block read should report more than once"
    assert seen[-1] == (len(SONG), len(SONG)), "and finish at the full size"


def test_scan_card_still_works_with_no_progress():
    assert scan_card(FakeCard(), "SONGS/HT01.XML").refs


def test_an_unreadable_file_is_reported_not_fatal():
    class Broken(FakeCard):
        def read_bytes(self, rel, progress=None, fresh=False):
            raise OSError("the Deluge went away")

    doc = scan_card(Broken(), "SONGS/HT01.XML")
    assert "Can't read" in doc.error


def test_build_index_shows_the_size_within_a_big_file():
    """The label must move while one big song is read — that is the whole point."""
    from sm.samples.index.index import BIG, build_index

    big = b"<song>" + b" " * (BIG * 2) + b"<fileName>SAMPLES/KICK.WAV</fileName></song>"

    class Card(FakeCard):
        files = {"songs/ht01.xml": (len(big), 1.0)}

        def xml_files(self):
            return ["SONGS/HT01.XML"]

    labels = []
    build_index(Card(big), progress=lambda i, n, label: labels.append(label))
    sized = [s for s in labels if "KB" in s]
    assert len(sized) > 1, f"the label should move as the file is read, got {labels}"
    assert all("HT01.XML" in s for s in sized), "and keep saying which file it is on"


def test_build_index_does_not_report_bytes_for_small_files():
    """A synth preset is a few KB: "0 of 0 KB" on hundreds of files is noise, not progress."""
    from sm.samples.index.index import build_index

    class Card(FakeCard):
        files = {"synths/syn001.xml": (len(SONG), 1.0)}

        def xml_files(self):
            return ["SYNTHS/SYN001.XML"]

    labels = []
    build_index(Card(), progress=lambda i, n, label: labels.append(label))
    assert [s for s in labels if s] == ["SYNTHS/SYN001.XML"], f"just the file name, got {labels}"
