"""Settings (also the first-run window, spec 11.1), New song, and the sound line editor with its patch picker (4.2)."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from sm import instruments as _instruments
from sm import genres
from sm import song as S
from sm.deluge import find_cards
from sm.ui import look, style
from sm.updater import MODES


class SettingsDialog(QDialog):
    def __init__(self, parent, settings, first_run=False, extras=(), genres_fn=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Welcome to Studio Manager" if first_run else "Settings")
        self.setMinimumWidth(600)
        v = QVBoxLayout(self)
        if first_run:
            intro = QLabel("<b>Three things to set once.</b> You can change them later in Settings.<br><br>"
                           "The Studio folder is the one on Google Drive that holds Songs, Patterns, Presets and "
                           "Samples. Studio Manager keeps its song cards in <i>Songs</i> and reads the other three; "
                           "it moves and renames nothing that is already there.")
            intro.setWordWrap(True)
            v.addWidget(intro)
        form = QFormLayout()
        row = QHBoxLayout()
        self.root = QLineEdit(settings["studio_root"])
        b = QPushButton("Browse…")
        b.clicked.connect(self._browse)
        row.addWidget(self.root, 1)
        row.addWidget(b)
        w = QWidget(); w.setLayout(row)
        form.addRow("Studio folder", w)
        self.deluge = QComboBox()
        self.deluge.addItem("USB — the Deluge's own cable to this PC", "usb")
        for r in find_cards():
            self.deluge.addItem(f"Card in the reader — {r}", r)
        cur = settings.get("deluge", "usb")
        if self.deluge.findData(cur) < 0:
            self.deluge.addItem(f"Card in the reader — {cur}", cur)
        self.deluge.addItem("Card in the reader — choose the drive…", "__pick__")
        self.deluge.setCurrentIndex(max(0, self.deluge.findData(cur)))
        self.deluge.activated.connect(self._deluge_pick)
        self.deluge.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)     # a long path is cut, not
        self.deluge.setMinimumContentsLength(36)                                             # the words beside it
        form.addRow("Read the Deluge from", self.deluge)
        self.upd = QComboBox()
        for k, text in MODES.items():
            self.upd.addItem(text, k)
        mode = settings.get("update_check") or "start_and_every"
        self.upd.setCurrentIndex(max(0, list(MODES).index(mode) if mode in MODES else 0))
        form.addRow("Check for updates", self.upd)
        self.read_on = QCheckBox("Read the Take 5 when it connects")
        self.read_on.setToolTip("Presets: a quiet read (about 80 seconds for the Take 5) that keeps the green rows "
                                "current. Off: they show the last Get from synth, Back up or Read again.")
        self.read_on.setChecked(bool(settings.get("read_synths_on_connect")))
        form.addRow("Synths", self.read_on)
        if genres_fn is not None:                # 1.1.3 (Nigel, 29 Nov 2026): manage the list of genres
            gb = QPushButton("Genres…")
            gb.setToolTip("The genres for songs and patterns: each a name and a two-letter abbreviation (TM)")
            gb.clicked.connect(genres_fn)
            gw = QWidget(); gl = QHBoxLayout(gw); gl.setContentsMargins(0, 0, 0, 0)
            gl.addWidget(gb); gl.addStretch(1)
            form.addRow("Genres", gw)
        v.addLayout(form)
        if extras:                             # 1.0 (spec 13.3): each section's own settings, from here
            er = QHBoxLayout()
            er.addWidget(QLabel("Sections:"))
            for text, fn in extras:
                b = QPushButton(text)
                b.clicked.connect(fn)
                er.addWidget(b)
            er.addStretch(1)
            v.addLayout(er)
        note = QLabel("Songs <b>reads</b> the Deluge and writes only to Studio › Songs. Presets writes the preset "
                      "library and the synths, always after showing its plan.")
        note.setWordWrap(True)
        v.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Studio folder", self.root.text())
        if d:
            self.root.setText(os.path.normpath(d))

    def _deluge_pick(self, i):
        if self.deluge.itemData(i) != "__pick__":
            return
        d = QFileDialog.getExistingDirectory(self, "The Deluge's card (its drive)", "")
        if d:
            d = os.path.normpath(d)
            self.deluge.insertItem(i, f"Card in the reader — {d}", d)
            self.deluge.setCurrentIndex(i)
        else:
            self.deluge.setCurrentIndex(0)

    def _ok(self):
        root = self.root.text().strip()
        if not root:
            QMessageBox.warning(self, "Settings", "Choose the Studio folder.")
            return
        self.settings["studio_root"] = root
        self.settings["deluge"] = self.deluge.currentData() or "usb"
        self.settings["update_check"] = self.upd.currentData()
        self.settings["read_synths_on_connect"] = self.read_on.isChecked()
        self.settings["first_run_done"] = True
        self.settings.save()
        self.accept()


class GenresDialog(QDialog):
    """Settings › Genres (1.1.3): the genres for songs and patterns, each a name and a two-letter abbreviation. A genre
    an ID already uses is locked (its abbreviation is in those IDs and its name in the pattern folders)."""

    def __init__(self, parent, studio):
        super().__init__(parent)
        self.studio = studio
        self.in_use = studio.genres_in_use()
        self.setWindowTitle("Genres")
        self.resize(720, 700)
        v = QVBoxLayout(self)
        lb = QLabel("The genres for songs and patterns. Since 1.12 each is a <b>genre</b> and a <b>sub-genre</b>, "
                    "and the abbreviation is one letter of each: Psy › Chill is PC, and that starts every song ID "
                    "(PC01) and pattern ID (PCBS001). A sub-genre's letter only has to be unlike the others in its "
                    "own genre, so Techno can have both Melodic (M) and Minimal (N). A genre that IDs already use is "
                    "locked: it can't be renamed or removed. The short name (PSYCHILL) is what its kit pattern is "
                    "is only a label and can always be changed. The order here is the order of every genre "
                    "list in the app.")
        lb.setWordWrap(True)
        v.addWidget(lb)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Abbreviation", "Genre", "Sub-genre", "Short name", "Used by"])
        self.table.horizontalHeaderItem(1).setToolTip("The genre, shared by every sub-genre whose abbreviation "
                                                      "starts with the same letter. Renaming it here renames it "
                                                      "for all of them.")
        self.table.horizontalHeaderItem(3).setToolTip("1.3: the genre's short label "
                                                      "(PSYCHILL): capitals, 15 at most. It can always be changed.")
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 100)
        self.table.setColumnWidth(1, 130)
        self.table.setColumnWidth(2, 150)
        self.table.setColumnWidth(3, 120)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        for c in genres.SUBS:
            self._add_row(c, genres.family_of(c), genres.sub_of(c))
        self.table.itemSelectionChanged.connect(self._sel)
        v.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.add_b = QPushButton("Add genre")
        self.add_b.clicked.connect(self._add)
        self.up_b, self.down_b = QPushButton("Move up"), QPushButton("Move down")
        self.up_b.clicked.connect(lambda: self._move(-1))
        self.down_b.clicked.connect(lambda: self._move(1))
        self.rm_b = QPushButton("Remove")
        self.rm_b.clicked.connect(self._remove)
        for b in (self.add_b, self.up_b, self.down_b, self.rm_b):
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._sel()

    def _add_row(self, code="", family="", sub="", at=None):
        r = self.table.rowCount() if at is None else at
        self.table.insertRow(r)
        locked = code in self.in_use and code in genres.GENRES
        for j, text in enumerate([code, family, sub, genres.SHORTS.get(code, "") if code else "",
                                  self.in_use.get(code, "") if locked else ""]):
            it = QTableWidgetItem(text)
            if (locked and j != 3) or j == 4:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if locked:
                it.setToolTip(f"Locked: {self.in_use[code]} use {code}")
            self.table.setItem(r, j, it)
        return r

    def _row_locked(self, r) -> bool:
        it = self.table.item(r, 0)
        return bool(it) and not (it.flags() & Qt.ItemIsEditable)

    def _sel(self):
        r = self.table.currentRow()
        ok = r >= 0 and bool(self.table.selectedItems())
        self.rm_b.setEnabled(ok and not self._row_locked(r))
        self.up_b.setEnabled(ok and r > 0)
        self.down_b.setEnabled(ok and r < self.table.rowCount() - 1)

    def _add(self):
        r = self._add_row()
        self.table.setCurrentCell(r, 0)
        self.table.editItem(self.table.item(r, 0))

    def _remove(self):
        r = self.table.currentRow()
        if r >= 0 and not self._row_locked(r):
            self.table.removeRow(r)
        self._sel()

    def _move(self, step):
        r = self.table.currentRow()
        t = r + step
        if r < 0 or not 0 <= t < self.table.rowCount():
            return
        items = [self.table.takeItem(r, j) for j in range(self.table.columnCount())]
        self.table.removeRow(r)
        self.table.insertRow(t)
        for j, it in enumerate(items):
            self.table.setItem(t, j, it)
        self.table.setCurrentCell(t, 1)

    def table_now(self) -> dict:
        """-> {code: (genre, sub-genre)} in the table's order."""
        out, dup = {}, []
        self._shorts = {}

        def cell(r, j):
            it = self.table.item(r, j)
            return (it.text() if it else "").strip()

        for r in range(self.table.rowCount()):
            code = cell(r, 0).upper()
            fam, sub = cell(r, 1), cell(r, 2)
            if not code and not fam and not sub:
                continue
            if code in out:
                dup.append(code)
            out[code] = (fam, sub)
            self._shorts[code] = cell(r, 3).upper() or genres.default_short(code, f"{fam} {sub}".strip())
        self._dups = dup
        return out

    def _ok(self):
        table = self.table_now()
        problems = [f"{c} is used by two genres." for c in self._dups]
        problems += self.studio.save_genres(table, self._shorts) if not problems else []
        if problems:
            QMessageBox.warning(self, "Genres", "\n".join(problems))
            return
        self.accept()


class NewSongDialog(QDialog):
    """New song (spec 11.2): genre and name; the ID is the next free one in the genre."""

    def __init__(self, parent, studio, name="", genre_code="PG", title="New song"):
        super().__init__(parent)
        self.studio = studio
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.idl = QLabel()         # 1.71.1: made first — filling the sub-genres below already writes the ID on it
        # 1.12: a genre and then a sub-genre, because that is what a code now is (Nigel, 1 Dec 2026)
        self.family = QComboBox()
        for letter, fam in genres.families_in_use():
            self.family.addItem(fam, letter)
        self.genre = QComboBox()
        self.family.currentIndexChanged.connect(self._fill_subs)
        self.family.setCurrentIndex(max(0, self.family.findData((genre_code or "")[:1])))
        self._fill_subs()
        self.genre.setCurrentIndex(max(0, self.genre.findData(genre_code)))
        self.genre.currentIndexChanged.connect(self._update)
        form.addRow("Genre", self.family)
        form.addRow("Sub-genre", self.genre)
        self.name = QLineEdit(name)
        self.name.setPlaceholderText("Ember Gate")
        form.addRow("Name", self.name)
        form.addRow("Song ID", self.idl)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._update()

    def _fill_subs(self):
        """The sub-genres of the genre that is picked, each with the code the two of them make."""
        letter = self.family.currentData() or ""
        self.genre.blockSignals(True)
        self.genre.clear()
        for c in genres.codes_in(letter):
            self.genre.addItem(f"{genres.sub_of(c)}  ({c})", c)
        self.genre.blockSignals(False)
        self._update()

    def _update(self):
        self.idl.setText(f"<b>{self.studio.next_id(self.genre.currentData())}</b> — the next free number")

    @property
    def code(self):
        return self.genre.currentData()


class ChangeGenreDialog(QDialog):
    """Change a song's genre (1.15, Nigel 1 Dec 2026: "I need to change the genre of EL01 to HT01 (House Tech)").

    A song's ID says its genre, so this changes the ID too — and with it the folder, the card, every file named
    after the song and the song copies the other libraries keep. The dialog plans all of that first and shows
    what it would do, so nothing happens until you have read it."""

    def __init__(self, parent, studio, song):
        super().__init__(parent)
        from sm import regenre
        self.regenre, self.studio, self.song, self.plan = regenre, studio, song, None
        self.setWindowTitle("Change genre")
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        head = QLabel(f"<b>{song.label}</b> is {genres.label(song.genre_code) or 'in no genre'}.")
        head.setWordWrap(True)
        v.addWidget(head)
        form = QFormLayout()
        self.family = QComboBox()
        for letter, fam in genres.families_in_use():
            self.family.addItem(fam, letter)
        self.genre = QComboBox()
        self.family.currentIndexChanged.connect(self._fill_subs)
        self.family.setCurrentIndex(max(0, self.family.findData((song.genre_code or "")[:1])))
        self._fill_subs()
        self.genre.setCurrentIndex(max(0, self.genre.findData(song.genre_code)))
        self.genre.currentIndexChanged.connect(self._update)
        form.addRow("Genre", self.family)
        form.addRow("Sub-genre", self.genre)
        v.addLayout(form)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.RichText)
        v.addWidget(self.note)
        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.button(QDialogButtonBox.Ok).setText("Change it")
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        v.addWidget(self.bb)
        self._update()

    def _fill_subs(self):
        letter = self.family.currentData() or ""
        self.genre.blockSignals(True)
        self.genre.clear()
        for c in genres.codes_in(letter):
            self.genre.addItem(f"{genres.sub_of(c)}  ({c})", c)
        self.genre.blockSignals(False)
        self._update()

    def _update(self):
        code = self.genre.currentData()
        if not code or not hasattr(self, "bb"):      # the sub-genres are filled before the buttons exist
            return
        try:
            self.plan = self.regenre.plan(self.studio, self.song, code)
        except Exception as e:  # noqa: BLE001 — a plan that can't even be worked out is still something to say
            self.plan = None
            self.note.setText(f"{e}")
            self.bb.button(QDialogButtonBox.Ok).setEnabled(False)
            return
        p = self.plan
        self.bb.button(QDialogButtonBox.Ok).setEnabled(p.ok)
        if not p.ok:
            self.note.setText("<br>".join(p.problems))
            return
        bits = [f"<b>{p.old_id}</b> becomes <b>{p.new_id}</b>.",
                f"The folder becomes “{os.path.basename(p.folder_to)}”."]
        if p.files:
            bits.append(style.plural(len(p.files), "file") + " named after the song are renamed.")
        if p.copies:
            bits.append(style.plural(len(p.copies), "song-copy folder") + " in the other libraries move too: "
                        + ", ".join(w for w, _f, _t in p.copies) + ".")
        bits.append(f"{p.old_id} is never given to another song.")
        self.note.setText("<br>".join(bits))

    def chosen(self):
        return self.plan


class SoundDialog(QDialog):
    """One sound line (spec Table 4.2): the synth, the library patch it is a copy of, role, the sections it plays in
    and — for the Sub 37 and Take 5 — where the patch is on the synth and the program the Deluge clip sends to select
    it. Save the song's sounds on the synth yourself (named for the song, e.g. PT01A); after Patches reads
    the synth they are in this list, at the top."""

    def __init__(self, parent, studio, card, line: dict | None = None, audition=None, get_from_synth=None):
        super().__init__(parent)
        self.studio, self.card = studio, card
        self.audition, self.get_from_synth = audition, get_from_synth     # 0.4: from the Patches section
        self.line = dict(line or {"synth": "take5", "origin": "", "role": "", "plays_in": []})
        self.setWindowTitle("Sound" if line else "Add sound")
        self.setMinimumSize(640, 600)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.synth = QComboBox()
        for k in _instruments.keys("card"):         # 1.69: every instrument a card line can be on (spec 33)
            self.synth.addItem(genres.synth_label(k), k)
        self.synth.setCurrentIndex(max(0, self.synth.findData(self.line.get("synth"))))
        self.synth.currentIndexChanged.connect(self._fill)
        form.addRow("Synth", self.synth)
        v.addLayout(form)
        v.addWidget(QLabel("Library preset (from Presets):"))
        self.find = QLineEdit()
        self.find.setPlaceholderText("Search ID, name or type — e.g. bs014, pad, choir")
        self.find.textChanged.connect(self._fill)
        v.addWidget(self.find)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(lambda *_: self._slot_note())
        v.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.play_btn = QPushButton("▶ Play")
        self.play_btn.setToolTip("Play the highlighted preset on its synth before you pick it")
        self.play_btn.clicked.connect(self._play)
        self.get_btn = QPushButton("Get from synth…")
        self.get_btn.setToolTip("Read the synth and keep the sounds you saved on it, then list them here")
        self.get_btn.clicked.connect(self._get)
        row.addWidget(self.play_btn); row.addWidget(self.get_btn); row.addStretch(1)
        self.play_btn.setVisible(audition is not None); self.get_btn.setVisible(get_from_synth is not None)
        v.addLayout(row)
        form2 = QFormLayout()
        self.role = QComboBox()
        self.role.setEditable(True)
        self.role.addItems([""] + S.ROLES)
        self.role.setCurrentText(self.line.get("role", ""))
        form2.addRow("Role", self.role)
        self.name = QLineEdit(self.line.get("name", ""))
        self.name.setPlaceholderText("For a Deluge sound: its clip or preset name")
        form2.addRow("Name on the Deluge", self.name)
        secs = QWidget()
        grid = QGridLayout(secs)
        grid.setContentsMargins(0, 0, 0, 0)
        self.secs = {}
        for i, (sec, _bars) in enumerate(card.arrangement()):
            cb = QCheckBox(card.section_label(sec))
            cb.setChecked(sec in self.line.get("plays_in", []))
            self.secs[sec] = cb
            grid.addWidget(cb, i // 4, i % 4)
        if not self.secs:
            grid.addWidget(QLabel("The card has no arrangement yet."), 0, 0)
        form2.addRow("Plays in", secs)
        self.note = QLabel()
        self.note.setWordWrap(True)
        form2.addRow("", self.note)
        v.addLayout(form2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill()

    def _fill(self):
        synth = self.synth.currentData()
        q = self.find.text().strip().lower()
        self.list.clear()
        sid = (self.card.sid or "").lower()
        none = QListWidgetItem("— none (the song's own sound)" if synth == "deluge" else "— choose a preset")
        none.setData(Qt.UserRole, "")
        self.list.addItem(none)
        pick = none
        mine = sorted((p for p in self.studio.patches if p.get("synth") == synth),
                      key=lambda p: (not (p.get("name") or "").lower().startswith(sid), p.get("id", "")))
        for p in mine:
            text = f"{p['id']}  {p.get('name', '')}  ·  {p.get('type', '')}" + ("  · factory" if p.get("factory") else "")
            if q and q not in text.lower():
                continue
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, p["id"])
            self.list.addItem(it)
            if p["id"] == self.line.get("origin"):
                pick = it
        self.list.setCurrentItem(pick)
        copies = genres.SYNTHS[synth]["copies"]
        self.name.setEnabled(not copies)
        self.play_btn.setEnabled(copies); self.get_btn.setEnabled(copies)
        if not self.studio.patches:
            self.note.setText("No presets yet: open PRESETS and let it scan the library.")
        self._slot_note()

    def _current_patch(self):
        it = self.list.currentItem()
        pid = it.data(Qt.UserRole) if it else ""
        return self.studio.patch(pid) if pid else None

    def _play(self):
        p = self._current_patch()
        if not p or not self.audition:
            return
        why = self.audition(p.get("hash", ""))
        if why:
            self.note.setText(f"<span style='color:{look.c('warn')}'>{why}</span>")

    def _get(self):
        if not self.get_from_synth:
            return
        self.get_from_synth(self.synth.currentData())       # reads, keeps, and refreshes studio.patches
        self._fill()

    def _slot_note(self):
        synth = self.synth.currentData()
        if not genres.SYNTHS[synth]["copies"]:
            self.note.setText("The Deluge keeps its synths inside the song file: no slot.")
            return
        it = self.list.currentItem()
        origin = it.data(Qt.UserRole) if it else ""
        if not origin:
            self.note.setText("Save the song's sound on the synth under the song's name (e.g. "
                              f"{self.card.sid}A), use Get from synth in Presets (or the button below), then pick it here.")
            return
        sl = self.studio.slot_of({"synth": synth, "origin": origin})
        if not sl:
            inst = _instruments.get(synth)
            self.note.setText(f"<span style='color:{look.c('warn')}'>Presets hasn't seen this preset in a slot on the "
                              f"{inst.label}. {inst.unplaced_help}</span>")
            return
        if S.program_for(synth, sl) is None:         # nothing selects it (the Iridium): loaded by hand
            self.note.setText(f"In slot <b>{S.slot_text(synth, sl)}</b>. Load it on the "
                              f"{_instruments.label(synth)} by hand.")
            return
        self.note.setText(f"In slot <b>{S.slot_text(synth, sl)}</b>. Set the Deluge clip to send "
                          f"<b>{S.program_text(synth, sl)}</b>.")

    def _ok(self):
        synth = self.synth.currentData()
        it = self.list.currentItem()
        origin = it.data(Qt.UserRole) if it else ""
        if genres.SYNTHS[synth]["copies"] and not origin:
            QMessageBox.warning(self, "Sound", "Choose the library preset this sound is a copy of.")
            return
        self.line.update({"synth": synth, "origin": origin, "role": self.role.currentText().strip(),
                          "plays_in": [k for k, cb in self.secs.items() if cb.isChecked()]})
        if synth == "deluge":
            self.line["name"] = self.name.text().strip() or (self.studio.patch(origin) or {}).get("name", "")
        for k in ("slot", "hash", "written"):          # from 0.1–0.2; the slot now comes from the Patches library
            self.line.pop(k, None)
        p = self.studio.patch(self.line.get("origin", "")) if self.line.get("origin") else None
        if p and p.get("hash"):
            self.line["hash"] = p["hash"]                # 0.4: the card follows the patch if its ID changes
        self.accept()


class PatternPickDialog(QDialog):
    """Add pattern… on a card (spec 4.3): the pattern library, searchable by ID, name, part, genre and style, the
    song's genre first. result_value: the chosen pattern IDs."""

    def __init__(self, parent, studio, card):
        super().__init__(parent)
        self.setWindowTitle(f"Add patterns to {card.label}")
        self.resize(760, 520)
        self.result_value: list = []
        have = {x.get("id") for x in card.patterns()}
        code, _ = S.split_id(card.sid)
        genre = (genres.genre_for(code) or card.genre or "").lower()
        self.items = sorted([p for p in studio.patterns.values() if not p.song and p.pid not in have],
                            key=lambda p: (p.genre.lower() != genre, p.genre, p.part, p.pid))
        v = QVBoxLayout(self)
        self.flt = QLineEdit(); self.flt.setPlaceholderText("Find — ID, name, part, genre, style")
        self.flt.textChanged.connect(self._fill)
        v.addWidget(self.flt)
        self.t = QTableWidget(0, 6)
        self.t.setHorizontalHeaderLabels(["Pattern", "Genre", "Part", "Bars", "Key", "BPM"])
        self.t.verticalHeader().hide()
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.doubleClicked.connect(lambda *_: self._ok())
        v.addWidget(self.t, 1)
        note = QLabel("Fits the song: " + (card.key_text() or "no key yet") + (f" · {card.d.get('bpm')} BPM"
                                                                              if card.d.get("bpm") else ""))
        style.muted(note)
        v.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill()

    def _fill(self, *_):
        words = self.flt.text().lower().split()
        self.t.setRowCount(0)
        for p in self.items:
            hay = f"{p.pid} {p.name} {p.part} {p.genre}".lower()
            if any(w not in hay for w in words):
                continue
            r = self.t.rowCount()
            self.t.insertRow(r)
            bpm = "–".join(f"{b:g}" for b in sorted(set(p.bpm))) if p.bpm else ""
            for c, val in enumerate([p.label, p.genre.title(), p.part.title(), str(p.bars or ""), p.key_text, bpm]):
                it = QTableWidgetItem(val)
                if c == 0:
                    it.setData(Qt.UserRole, p.pid)
                self.t.setItem(r, c, it)
        self.t.resizeColumnsToContents()
        self.t.horizontalHeader().setStretchLastSection(True)

    def _ok(self):
        rows = sorted({i.row() for i in self.t.selectedIndexes()})
        self.result_value = [self.t.item(r, 0).data(Qt.UserRole) for r in rows]
        if self.result_value:
            self.accept()
