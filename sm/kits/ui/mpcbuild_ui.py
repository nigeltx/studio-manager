"""Build MPC kit (1.63, spec section 31): DRUMS-3's seventeen pads, filled from the Samples library and heard as
you go; New MPC kit…, Make a song copy… and Sync with MPC… around it.

The pads are laid out as they sit on the instrument - A13-A16 across the top, A01-A04 across the bottom - so
the grid on the screen and the one under your fingers agree. Clicking a pad chooses it AND plays it, the way
tapping one does on the MPC. The list on the right is the Samples library, already filtered to the pad's type:
Space plays the highlighted row, the arrow keys move and play, Enter puts it on the pad.

All the file work is `library/mpcbuild.py`; this is the window.
"""
from __future__ import annotations

import logging
import os
import tempfile

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMenu, QMessageBox, QProgressDialog, QPushButton, QRadioButton,
                               QSlider, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from sm import genres as _genres
from sm.ui import look, style

from ..library import mpcbuild as B

log = logging.getLogger("sm.kits.build")

TITLE = "Build MPC kit"
# Rows of the grid, top to bottom, as on the MPC: A13-A16, A09-A12, A05-A08, A01-A04
GRID = ((12, 13, 14, 15), (8, 9, 10, 11), (4, 5, 6, 7), (0, 1, 2, 3))
# The PC keyboard in the same shape, so a pad can be played without the mouse
KEYS = {Qt.Key_1: 12, Qt.Key_2: 13, Qt.Key_3: 14, Qt.Key_4: 15,
        Qt.Key_Q: 8, Qt.Key_W: 9, Qt.Key_E: 10, Qt.Key_R: 11,
        Qt.Key_A: 4, Qt.Key_S: 5, Qt.Key_D: 6, Qt.Key_F: 7,
        Qt.Key_Z: 0, Qt.Key_X: 1, Qt.Key_C: 2, Qt.Key_V: 3, Qt.Key_B: 16}
PITCH = {"toml": ("low", "lo", "floor"), "tomm": ("mid", "md", "medium"), "tomh": ("high", "hi")}


def types_for(voice: str) -> list[str]:
    """The sample types a pad offers first: the ones the registry ties to its voice (Nigel's list, so a type he
    adds reaches the builder without a release). Tom is one type for all three toms (1.27); Perc/FX 2-4 offer
    what Perc/FX 1 does plus FX; the second kick offers rumbles, then kicks."""
    from sm.samples.library import typereg
    base = {"perc2": "perc", "perc3": "perc", "perc4": "perc", "toml": "tomm", "tomh": "tomm"}.get(voice, voice)
    names = [t["name"] for t in typereg.TYPES if t.get("voice") == base]
    if base == "perc":
        names += [t["name"] for t in typereg.TYPES if t["name"] == "FX"]
    if voice == "kick2":
        names += [t["name"] for t in typereg.TYPES if t.get("voice") == "kick"]
    return names


def mpc_card() -> str:
    """The marked MPC card's root, or "". The same finder MPC kits… uses: our marker, never a drive letter."""
    from .mpcnorm_ui import places
    got = places()
    return got[0][1] if got else ""


class Sample:
    """One library row as the picker shows it."""
    __slots__ = ("rel", "label", "sid", "audio", "pack", "types")

    def __init__(self, row):
        from sm.samples.library import ids as sids
        self.rel = row["rel"]
        self.audio = row["audio"] or ""
        code, num = row["sid_code"], row["sid_num"]
        self.sid = f"{code}{int(num):04d}" if code and num is not None else ""
        name = row["sid_name"] or os.path.splitext(row["name"] or "")[0]
        self.label = sids.label(code, int(num), name) if self.sid else name
        self.pack = row["level2"] or row["level1"] or row["source"] or ""
        self.types = [t for t in str(row["types"] or "").split(",") if t]


class PadButton(QPushButton):
    def __init__(self, i: int):
        super().__init__()
        self.i = i
        self.setCheckable(True)
        self.setMinimumSize(132, 64)
        look.mark(self, pad=True)


class BuildDialog(QDialog):
    """The builder. Either `program` (edit a kit) or `new` = {kind, name, song, song_label, genre} for one
    that does not exist yet; `start` = {pad: WAV path} fills pads to begin with (a song copy, Fill from)."""

    def __init__(self, parent, kits_root: str, sample_db=None, samples_root: str = "", program: str = "",
                 new: dict | None = None, start: dict | None = None):
        super().__init__(parent)
        self.kits_root, self.db, self.samples_root = kits_root, sample_db, samples_root
        self.program, self.new = program, dict(new or {})
        self.setWindowTitle(TITLE)
        self.resize(1080, 700)
        self.dirty = False
        self.saved = False
        self._tmp = tempfile.TemporaryDirectory(prefix="sm-kit-")
        self._sequence: list = []
        try:
            from sm.samples.audio import playback
            self.player = playback.Player()
        except Exception as e:  # noqa: BLE001 - no audio libraries: the builder still builds
            log.warning("No audio for the builder: %s", e)
            self.player = None
        self.pads: dict[int, B.Pad] = {i: B.Pad() for i, _l, _v, _n in B.PADS}
        if program:
            try:
                self.pads.update(B.read_pads(program))
            except B.BuildError as e:
                QMessageBox.warning(self, TITLE, str(e))
        else:
            for i, c in B.CHOKE_DEFAULT.items():
                self.pads[i].choke = c
        for i, path in (start or {}).items():
            self.pads[i] = B.Pad(source=path, label=os.path.splitext(os.path.basename(path))[0],
                                 sid=B.sid_in(os.path.basename(path)),
                                 choke=B.CHOKE_DEFAULT.get(i, 0))
            self.dirty = True
        self.cur = 0
        self._build()
        self._fill_pads()
        self.choose(0, play=False)

    # ------------------------------------------------------------------ the window
    def _build(self):
        top = QVBoxLayout(self)
        self.head = style.title(QLabel(self._title()))
        top.addWidget(self.head)
        if not self.program:
            row = QHBoxLayout()
            row.addWidget(QLabel("Name"))
            self.name_edit = QLineEdit(self.new.get("name", ""))
            self.name_edit.setPlaceholderText("Night Drive")
            self.name_edit.textChanged.connect(lambda: self.head.setText(self._title()))
            row.addWidget(self.name_edit, 1)
            top.addLayout(row)
        else:
            self.name_edit = None
        top.setContentsMargins(20, 16, 20, 16); top.setSpacing(12)
        body = QHBoxLayout(); body.setSpacing(14); top.addLayout(body, 1)

        lbox = style.Panel("Bank A — the pads as they sit on the MPC"); left = lbox.body; body.addWidget(lbox, 3)
        grid = QGridLayout(); grid.setSpacing(8); left.addLayout(grid)
        self.group = QButtonGroup(self); self.group.setExclusive(True)
        self.buttons: dict[int, PadButton] = {}
        for r, row in enumerate(GRID):
            for c, i in enumerate(row):
                b = PadButton(i); self.buttons[i] = b; self.group.addButton(b)
                b.clicked.connect(lambda _=False, i=i: self.choose(i))
                grid.addWidget(b, r, c)
        bb = PadButton(16); self.buttons[16] = bb; self.group.addButton(bb)
        bb.clicked.connect(lambda _=False: self.choose(16))
        brow = QHBoxLayout(); brow.addWidget(bb)
        brow.addWidget(style.muted(QLabel("B01 is always the second kick, and is\nleft empty on a kit that has none.")))
        brow.addStretch(1)
        left.addLayout(brow)
        acts = QHBoxLayout()
        self.play_kit_btn = QPushButton("▶ Play the kit"); self.play_kit_btn.clicked.connect(self.play_kit)
        self.clear_btn = QPushButton("Clear pad"); self.clear_btn.clicked.connect(self.clear_pad)
        self.fill_btn = QPushButton("Fill from a kit…"); self.fill_btn.clicked.connect(self.fill_from)
        for w in (self.play_kit_btn, self.clear_btn, self.fill_btn):
            acts.addWidget(w)
        acts.addStretch(1)
        left.addLayout(acts)
        left.addWidget(style.muted(QLabel("Keys: 1–4 · Q–R · A–F · Z–V play the pads in the MPC's layout; "
                                          "B plays B01.")))
        left.addStretch(1)

        rbox = style.Panel(); right = rbox.body; body.addWidget(rbox, 2)
        self.pad_title = style.heading("")
        right.addWidget(self.pad_title)
        form = QFormLayout(); right.addLayout(form)
        self.level = QDoubleSpinBox(); self.level.setRange(-60.0, 6.0); self.level.setSingleStep(0.5)
        self.level.setSuffix(" dB"); self.level.setDecimals(1)
        self.tune = QSpinBox(); self.tune.setRange(-36, 36); self.tune.setSuffix(" st")
        self.fine = QSpinBox(); self.fine.setRange(-99, 99); self.fine.setSuffix(" ct")
        tunes = QHBoxLayout(); tunes.addWidget(self.tune); tunes.addWidget(self.fine)
        self.pan = QSlider(Qt.Horizontal); self.pan.setRange(-50, 50)
        self.pan_lbl = QLabel("C")
        pans = QHBoxLayout(); pans.addWidget(self.pan, 1); pans.addWidget(self.pan_lbl)
        self.choke = QSpinBox(); self.choke.setRange(0, 16); self.choke.setSpecialValueText("none")
        form.addRow("Level", self.level)
        form.addRow("Tune", tunes)
        form.addRow("Pan", pans)
        form.addRow("Choke group", self.choke)
        style.form(form)
        for w in (self.level, self.tune, self.fine, self.choke):
            w.valueChanged.connect(self._settings_changed)
        self.pan.valueChanged.connect(self._settings_changed)

        right.addWidget(style.heading("Pick a sample"))
        srow = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("Search the library")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda: self._fill_list())
        self.all_types = QCheckBox("Show all types"); self.all_types.toggled.connect(lambda: self._fill_list())
        srow.addWidget(self.search, 1); srow.addWidget(self.all_types)
        right.addLayout(srow)
        self.list = QTableWidget(0, 3)
        self.list.setHorizontalHeaderLabels(["ID", "Name", "Pack"])
        style.table(self.list, name=1)
        self.list.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.list.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.list.currentCellChanged.connect(lambda r, *_: self._row_moved(r))
        self.list.cellDoubleClicked.connect(lambda *_: self.use_row())
        self.list.installEventFilter(self)
        right.addWidget(self.list, 1)
        self.list_note = style.muted(QLabel(""))
        right.addWidget(self.list_note)
        urow = QHBoxLayout()
        self.use_btn = style.primary(QPushButton("Use on pad")); self.use_btn.clicked.connect(self.use_row)
        self.play_row_btn = QPushButton("▶ Play"); self.play_row_btn.clicked.connect(self.play_row)
        urow.addWidget(self.play_row_btn); urow.addStretch(1); urow.addWidget(self.use_btn)
        right.addLayout(urow)

        foot = QHBoxLayout(); top.addLayout(foot)
        self.status = style.muted(QLabel(""))
        foot.addWidget(self.status, 1)
        self.save_btn = QPushButton("Save"); self.save_btn.clicked.connect(self.save)
        self.send_btn = QPushButton("Send to MPC"); self.send_btn.clicked.connect(self.send)
        close = QPushButton("Close"); close.clicked.connect(self.close)
        for w in (self.save_btn, self.send_btn, close):
            foot.addWidget(w)
        self._rows: list[Sample] = []
        self._update_status()

    def _title(self) -> str:
        if self.program:
            return os.path.splitext(os.path.basename(self.program))[0]
        n = (self.name_edit.text().strip() if getattr(self, "name_edit", None) else self.new.get("name", "")) \
            or "New kit"
        if self.new.get("kind") == "songs":
            return f"Song kit for {self.new.get('song_label') or self.new.get('song')} — {n}"
        return f"Library kit · {_genres.label(self.new.get('genre', '')) or ''} — {n}"

    # ------------------------------------------------------------------ pads
    def _pad_text(self, i: int) -> str:
        p = self.pads[i]
        voice = B.VOICE_LABEL[B.PAD_VOICE[i]]
        name = p.label if p.source else os.path.splitext(p.file)[0]
        extra = []
        if p.choke:
            extra.append(f"choke {p.choke}")
        if p.tune or p.fine:
            extra.append(f"{p.tune:+d} st")
        return f"{B.PAD_LABEL[i]}  {voice}\n{name[:22] or '—'}" + (f"\n{' · '.join(extra)}" if extra else "")

    def _fill_pads(self):
        for i, b in self.buttons.items():
            b.setText(self._pad_text(i))

    def choose(self, i: int, play: bool = True):
        self.cur = i
        self.buttons[i].setChecked(True)
        p = self.pads[i]
        self.pad_title.setText(f"{B.PAD_LABEL[i]} · {B.VOICE_LABEL[B.PAD_VOICE[i]]}")
        for w, v in ((self.level, p.db), (self.tune, p.tune), (self.fine, p.fine), (self.choke, p.choke)):
            w.blockSignals(True); w.setValue(v); w.blockSignals(False)
        self.pan.blockSignals(True); self.pan.setValue(round((p.pan - 0.5) * 100)); self.pan.blockSignals(False)
        self.pan_lbl.setText(B.pan_label(p.pan))
        self.use_btn.setText(f"Use on {B.PAD_LABEL[i]}")
        self._fill_list()
        if play:
            self.play_pad(i)

    def _settings_changed(self, *_):
        p = self.pads[self.cur]
        p.db, p.tune, p.fine, p.choke = self.level.value(), self.tune.value(), self.fine.value(), self.choke.value()
        p.pan = (self.pan.value() + 50) / 100.0
        self.pan_lbl.setText(B.pan_label(p.pan))
        self.buttons[self.cur].setText(self._pad_text(self.cur))
        self._touched()

    def _touched(self):
        self.dirty = True
        self._update_status()

    def clear_pad(self):
        keep = self.pads[self.cur].choke
        self.pads[self.cur] = B.Pad(choke=keep)
        self.buttons[self.cur].setText(self._pad_text(self.cur))
        self._touched()

    def _update_status(self):
        filled = sum(1 for p in self.pads.values() if not p.empty)
        bits = [f"{filled} of {len(B.PADS)} pads"]
        if self.pads[0].empty:
            bits.append("no kick yet — it can be saved, not sent")
        bits.append("unsaved changes" if self.dirty else ("saved" if self.program else "not saved yet"))
        self.status.setText(" · ".join(bits))
        self.send_btn.setEnabled(not self.pads[0].empty)

    # ------------------------------------------------------------------ the picker
    def _fill_list(self):
        self.list.setRowCount(0)
        self._rows = []
        if self.db is None:
            self.list_note.setText("Open Samples once so its library is read, then come back here.")
            return
        voice = B.PAD_VOICE[self.cur]
        types = None if self.all_types.isChecked() else types_for(voice)
        try:
            rows = self.db.query(listed=True, stype=types, text=self.search.text().strip(), limit=600)
        except Exception as e:  # noqa: BLE001
            log.warning("Couldn't read the samples: %s", e)
            rows = []
        got = [Sample(r) for r in rows]
        order = types or []
        words = PITCH.get(voice, ())

        def rank(s):
            """The pad's own type first (B01: rumbles before kicks; Perc/FX: percussion before FX), then for
            the three tom pads the toms whose name says their pitch. sort() is stable, so name order stays."""
            t = min((order.index(x) for x in s.types if x in order), default=len(order))
            return (t, 0 if any(w in s.label.lower().split() for w in words) else 1)
        got.sort(key=rank)
        self._rows = got
        self.list.setRowCount(len(got))
        for r, s in enumerate(got):
            for c, text in enumerate((s.sid, s.label[len(s.sid):].strip() if s.sid else s.label, s.pack)):
                self.list.setItem(r, c, QTableWidgetItem(text))
        what = "every type" if types is None else ", ".join(types) or "this voice"
        self.list_note.setText(f"{len(got):,} samples · {what}. Space plays the row; Enter puts it on the pad.")

    def _sample_path(self, s: Sample) -> str:
        """A real file for the row: the library file itself, or a sample out of a zip written to a temp file."""
        from sm.samples.library import sources
        if sources.SEP not in s.rel:
            return os.path.join(self.samples_root, *s.rel.split("/"))
        data = sources.read_bytes(self.samples_root, s.rel)
        out = os.path.join(self._tmp.name, os.path.basename(s.rel.split(sources.SEP)[-1]))
        with open(out, "wb") as fh:
            fh.write(data)
        return out

    def _row_moved(self, r: int):
        if 0 <= r < len(self._rows) and getattr(self, "_auto", False):
            self.play_row()

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if obj is self.list and ev.type() == QEvent.KeyPress:
            if ev.key() == Qt.Key_Space:
                self.play_row()
                return True
            if ev.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.use_row()
                return True
            if ev.key() in (Qt.Key_Up, Qt.Key_Down):
                self._auto = True
                QTimer.singleShot(0, lambda: setattr(self, "_auto", False))
        return super().eventFilter(obj, ev)

    def keyPressEvent(self, ev):
        if ev.key() in KEYS and not (self.name_edit and self.name_edit.hasFocus()) and not self.search.hasFocus() \
                and not any(w.hasFocus() for w in (self.level, self.tune, self.fine, self.choke)):
            self.choose(KEYS[ev.key()])
            return
        super().keyPressEvent(ev)

    def selected_sample(self) -> Sample | None:
        r = self.list.currentRow()
        return self._rows[r] if 0 <= r < len(self._rows) else None

    def use_row(self):
        s = self.selected_sample()
        if s is None:
            return
        try:
            path = self._sample_path(s)
        except OSError as e:
            QMessageBox.warning(self, TITLE, f"Couldn't read {s.label}:\n\n{e}")
            return
        old = self.pads[self.cur]
        self.pads[self.cur] = B.Pad(source=path, sid=s.sid, label=s.label, audio=s.audio, db=old.db,
                                    tune=old.tune, fine=old.fine, pan=old.pan, choke=old.choke)
        self.buttons[self.cur].setText(self._pad_text(self.cur))
        self._touched()
        self.play_pad(self.cur)

    def set_pad(self, i: int, path: str, label: str = "", sid: str = "", audio: str = ""):
        """For a caller (and the tests): put a file on a pad as if it had been picked."""
        old = self.pads[i]
        self.pads[i] = B.Pad(source=path, sid=sid, label=label or os.path.splitext(os.path.basename(path))[0],
                             audio=audio, db=old.db, tune=old.tune, fine=old.fine, pan=old.pan, choke=old.choke)
        self.buttons[i].setText(self._pad_text(i))
        self._touched()

    # ------------------------------------------------------------------ hearing it
    def _play(self, data, rate):
        if self.player is None or not self.player.available:
            self.status.setText((self.player.error if self.player else "") or "No audio output.")
            return
        try:
            self.player.play(data, rate)
        except Exception as e:  # noqa: BLE001 - PortAudioError with no output device (CI found it): say so, go on
            self.status.setText(f"Couldn't play it: {e}")

    def play_row(self):
        s = self.selected_sample()
        if s is None:
            return
        try:
            data, rate = B.load_audio(self._sample_path(s))
        except Exception as e:  # noqa: BLE001
            self.status.setText(f"Couldn't play {s.label}: {e}")
            return
        self._play(data, rate)

    def _pad_file(self, i: int) -> str:
        p = self.pads[i]
        if p.source:
            return p.source
        if p.file and self.program:
            return os.path.join(B.data_dir(self.program), p.file)
        return ""

    def play_pad(self, i: int):
        f = self._pad_file(i)
        if not f:
            return
        try:
            data, rate = B.load_audio(f)
        except Exception as e:  # noqa: BLE001
            self.status.setText(f"Couldn't play {B.PAD_LABEL[i]}: {e}")
            return
        self._play(B.render(data, rate, self.pads[i]), rate)

    def play_kit(self):
        self._sequence = [i for i, _l, _v, _n in B.PADS if self._pad_file(i)]
        self._next_in_sequence()

    def _next_in_sequence(self):
        if not self._sequence or not self.isVisible():
            return
        i = self._sequence.pop(0)
        self.buttons[i].setChecked(True)
        self.play_pad(i)
        QTimer.singleShot(450, self._next_in_sequence)

    # ------------------------------------------------------------------ fill from another kit
    def fill_from(self):
        kits = [b for b in B.scan(self.kits_root) if b.program != self.program]
        if not kits:
            QMessageBox.information(self, TITLE, "There is no other built kit to start from yet.")
            return
        m = QMenu(self)
        for b in kits:
            m.addAction(b.name, lambda b=b: self._fill(b.program))
        m.exec(self.fill_btn.mapToGlobal(self.fill_btn.rect().bottomLeft()))

    def _fill(self, program: str):
        try:
            got = B.from_kit(program)
        except B.BuildError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return
        for i, path in got.items():
            self.set_pad(i, path, sid=B.sid_in(os.path.basename(path)))
        self._fill_pads()

    # ------------------------------------------------------------------ saving and sending
    def save(self) -> bool:
        try:
            if not self.program:
                n = self.name_edit.text().strip() if self.name_edit else self.new.get("name", "")
                self.program = B.program_for(self.kits_root, self.new.get("kind", "user"), n,
                                             song=self.new.get("song", ""),
                                             song_label=self.new.get("song_label", ""),
                                             genre_code=self.new.get("genre", ""))
                if self.name_edit:
                    self.name_edit.setEnabled(False)
            name = os.path.splitext(os.path.basename(self.program))[0]
            gone = B.save(self.program, name, self.pads)
            B.remember(self.kits_root, self.program, self.pads)
        except (B.BuildError, OSError, ValueError, KeyError) as e:
            QMessageBox.warning(self, TITLE, f"The kit couldn't be saved.\n\n{e}")
            return False
        self.dirty, self.saved = False, True
        self.head.setText(self._title())
        self._update_status()
        self.status.setText(self.status.text() + (f" · {len(gone)} replaced sample(s) moved to Archive"
                                                  if gone else ""))
        return True

    def send(self):
        if self.dirty or not self.program:
            if not self.save():
                return
        root = mpc_card()
        if not root:
            QMessageBox.information(self, TITLE, "The MPC's card isn't here. Put the MPC in controller mode (or "
                                    "the card in a reader) — it must be the card Samples has set up.")
            return
        built = next((b for b in B.scan(self.kits_root) if b.program == self.program), None)
        try:
            B.send(self.kits_root, built, root)
        except (B.BuildError, OSError) as e:
            QMessageBox.warning(self, TITLE, f"The kit couldn't be sent.\n\n{e}")
            return
        self.status.setText(f"Sent to the MPC's card, in {B.CARD_DIR}\\. Load it there and tap the pads. "
                            "A project keeps its own copy: load the kit into it again.")

    def closeEvent(self, ev):
        if self.player is not None:
            self.player.stop()
        if self.dirty:
            a = QMessageBox.question(self, TITLE, "Save the kit before closing?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if a == QMessageBox.Cancel or (a == QMessageBox.Save and not self.save()):
                ev.ignore()
                return
            self.dirty = False
        self._tmp.cleanup()
        super().closeEvent(ev)

    def reject(self):
        self.close()


# ----------------------------------------------------------------------------------------------- New MPC kit…
class NewKitDialog(QDialog):
    """Library kit or song kit, then its genre or its song, and a name."""

    def __init__(self, parent, songs: list, kind: str = "user", song: str = "", name: str = ""):
        super().__init__(parent)
        self.setWindowTitle("New MPC kit")
        lay = QVBoxLayout(self)
        self.lib = QRadioButton("Library kit — a genre ID, like PGMP012")
        self.song = QRadioButton("Song kit — named for the song, like PG04 Ember Kit")
        (self.song if kind == "songs" else self.lib).setChecked(True)
        lay.addWidget(self.lib); lay.addWidget(self.song)
        form = QFormLayout(); lay.addLayout(form)
        self.genre = QComboBox()
        for code in _genres.SUBS:
            if hasattr(_genres, "is_sketch") and _genres.is_sketch(code):
                continue                          # ZZ is a song that doesn't know its genre; a kit ID can't be
            self.genre.addItem(f"{code}  {_genres.label(code)}", code)
        self.songs = QComboBox()
        for sid, label in songs:
            self.songs.addItem(label or sid, (sid, label or sid))
        if song:
            ix = next((i for i in range(self.songs.count()) if self.songs.itemData(i)[0] == song), -1)
            if ix >= 0:
                self.songs.setCurrentIndex(ix)
        self.name = QLineEdit(name); self.name.setPlaceholderText("Night Drive")
        form.addRow("Genre", self.genre)
        form.addRow("Song", self.songs)
        form.addRow("Name", self.name)
        self.lib.toggled.connect(self._kind)
        self._kind()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _kind(self):
        self.genre.setEnabled(self.lib.isChecked())
        self.songs.setEnabled(not self.lib.isChecked())

    def _ok(self):
        if not self.name.text().strip():
            QMessageBox.information(self, "New MPC kit", "Give the kit a name.")
            return
        if self.song.isChecked() and self.songs.currentIndex() < 0:
            QMessageBox.information(self, "New MPC kit", "There are no songs to make a kit for.")
            return
        self.accept()

    def result_dict(self) -> dict:
        if self.lib.isChecked():
            return {"kind": "user", "genre": self.genre.currentData(), "name": self.name.text().strip()}
        sid, label = self.songs.currentData()
        return {"kind": "songs", "song": sid, "song_label": label, "name": self.name.text().strip()}


# ----------------------------------------------------------------------------------------------- Sync with MPC…
ACTIONS = {"send": "Send to MPC", "get": "Get from MPC", "leave": "Leave", "take": "Take in"}


class SyncDialog(QDialog):
    """Every built kit against what is on the MPC, with what to do about each. Nothing is written until Do it."""

    def __init__(self, parent, lines: list, card_root: str):
        super().__init__(parent)
        self.lines, self.card_root = lines, card_root
        self.setWindowTitle("Sync with MPC")
        self.resize(900, 460)
        lay = QVBoxLayout(self)
        lay.addWidget(style.muted(QLabel(
            "Which side changed is worked out from each kit's fingerprint at the last sync, never from dates. "
            "Changed on both: choose which wins — nothing is merged, and the other copy is archived or put in "
            "the card's SM_TRASH." + ("" if card_root else "\n\nThe MPC's card isn't here, so nothing can be "
                                      "sent; kits saved on the internal drive can still be taken in."))))
        self.table = QTableWidget(len(lines), 4)
        self.table.setHorizontalHeaderLabels(["Kit", "State", "On the MPC", "Do"])
        style.table(self.table)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.combos = []
        for r, ln in enumerate(lines):
            self.table.setItem(r, 0, QTableWidgetItem(ln.name))
            self.table.setItem(r, 1, QTableWidgetItem(ln.why))
            where = ", ".join(f"{'card' if c.where == 'card' else 'internal drive'}"
                              + (f" ({os.path.basename(c.path)})" if os.path.splitext(os.path.basename(c.path))[0]
                                 != ln.name else "") for c in ln.copies) or "—"
            self.table.setItem(r, 2, QTableWidgetItem(where))
            cb = QComboBox()
            opts = self._options(ln)
            for key in opts:
                cb.addItem(ACTIONS[key], key)
            cb.setCurrentIndex(0)
            self.table.setCellWidget(r, 3, cb)
            self.combos.append(cb)
        lay.addWidget(self.table, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Do it")
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _options(self, ln) -> list[str]:
        can_send = bool(self.card_root)
        if ln.state == "take-in":
            return ["take", "leave"]
        if ln.state == "get":
            return ["get", "leave"] + (["send"] if can_send else [])
        if ln.state == "choose":
            return ["leave", "get"] + (["send"] if can_send else [])
        if ln.state in ("send", "not-sent"):
            return (["send"] if can_send else []) + ["leave"]
        return ["leave"] + (["send"] if can_send else [])

    def chosen(self) -> list[tuple]:
        return [(ln, cb.currentData()) for ln, cb in zip(self.lines, self.combos) if cb.currentData() != "leave"]


def do_sync(kits_root: str, chosen: list, card_root: str, songs: dict) -> list[str]:
    """Carry out what Sync was told. -> one line per kit, for the summary."""
    done = []
    for ln, what in chosen:
        try:
            if what == "send":
                B.send(kits_root, ln.built, card_root)
                done.append(f"{ln.name}: sent")
            elif what == "get":
                B.take_in(kits_root, ln.built, ln.pick.path)
                done.append(f"{ln.name}: taken in from the {ln.pick.where if ln.pick.where == 'card' else 'internal drive'}")
            elif what == "take":
                m = B.SONG_ID.match(ln.name)
                label = songs.get(m.group(1), m.group(1)) if m else ""
                dest = os.path.join(B.folder_for(kits_root, "songs", label), ln.name + B.EXT)
                B.take_in(kits_root, None, ln.pick.path, dest_program=dest)
                done.append(f"{ln.name}: taken in as {label}'s kit")
        except (B.BuildError, OSError) as e:
            done.append(f"{ln.name}: couldn't — {e}")
    return done
