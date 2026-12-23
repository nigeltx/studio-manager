"""The song card view (spec 6.2): header, sounds, patterns, samples, mix and notes. Every edit is saved to
the song file at once. No file logic here beyond calling Song.save()."""
from __future__ import annotations

import os

import time

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSlider,
                               QDoubleSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from sm import instruments as _instruments
from sm import cliplist
from sm import genres
from sm import recordings as R
from sm import song as S
from sm.patterns.model import SCALES as _SCALES
from sm.ui import style
from sm.ui.grid_view import GridView

ROOTS = ["", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# 1.47: the scales the pattern checker knows (sm.patterns.model.SCALES), in its own order.
SCALES = [""] + list(_SCALES)


def _item(text, data=None, tip=None):
    it = QTableWidgetItem(str(text if text is not None else ""))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if data is not None:
        it.setData(Qt.UserRole, data)
    if tip:
        it.setToolTip(tip)
    return it


def _table(cols):
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    style.table(t)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return t


def _fit(t: QTableWidget, min_rows=1):
    t.resizeColumnsToContents()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    t.horizontalHeader().setStretchLastSection(True)
    h = t.horizontalHeader().height() + 4
    for r in range(max(t.rowCount(), min_rows)):
        h += t.rowHeight(r) if r < t.rowCount() else 26
    t.setFixedHeight(h)


def _heading(text):
    return style.heading(text)


class _Bpm(QDoubleSpinBox):
    """A tempo box that writes 143 rather than 143.00 (1.47).

    It takes two decimals because the Deluge's tempo is a tick length and can land on 143.75, but most songs
    are a whole number and a trailing .00 reads like a measurement rather than a tempo."""

    def textFromValue(self, v: float) -> str:
        return f"{v:g}"


class CardView(QWidget):
    changed = Signal()                  # the card was saved
    selected = Signal(object)           # ("sound", line) | ("sample", line) | None
    action = Signal(str)                # "sync", "sheet", "copy", "folder", "add", "edit", "remove", "addpattern",
                                        # "copypattern", "removepattern"
    request_pattern = Signal(dict)      # 1.70.1: ask Claude for a pattern for a clip (`cliplist.request`)
    open_pattern = Signal(str)          # 1.1: a pattern ID — a line of the card's Patterns list was double-clicked
    open_sample = Signal(str, str)      # 0.6: a sample's ID and card path — double-clicked in the card's Samples list

    def __init__(self, parent=None):
        super().__init__(parent)
        self.card = None
        self.studio = None
        self._loading = False
        # 1.2: the header stays put — the song, what to pick on each instrument, and the recording player — and the
        # rest of the card scrolls under it
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        head = QWidget()
        hv = QVBoxLayout(head)
        hv.setContentsMargins(12, 8, 12, 6)
        # 1.70 (Nigel, 19 Dec 2026: *the sync should be a prominent button on the song card*): the one big button
        # in the header, which never scrolls away
        top = QHBoxLayout()
        self.title = style.title(QLabel(), big=True)
        top.addWidget(self.title, 1)
        self.synced = style.muted(QLabel())
        top.addWidget(self.synced)
        self.b_undo = QPushButton("Undo")                   # 1.71: only after a Sync that wrote to the Deluge
        self.b_undo.setToolTip("Undo last Sync: put the song on the Deluge back as it was before names were "
                               "written into it")
        self.b_undo.clicked.connect(lambda: self.action.emit("undosync"))
        self.b_undo.hide()
        top.addWidget(self.b_undo)
        self.sync = QPushButton("⟳  Sync")
        f = self.sync.font()
        f.setBold(True)
        f.setPointSizeF(f.pointSizeF() + 2)
        self.sync.setFont(f)
        self.sync.setMinimumSize(124, 40)
        ink, paper = style.grey("on_select"), style.grey("select")
        self.sync.setStyleSheet(f"QPushButton {{ background:{paper}; color:{ink}; border:1px solid {paper}; "
                                "border-radius:6px; padding:4px 16px; }"
                                f"QPushButton:hover {{ background:{style.grey('ink_soft')}; }}"
                                f"QPushButton:disabled {{ background:{style.grey('select_q')}; }}")
        self.sync.setToolTip("Bring this card up to date with the song on the Deluge, then write the names you gave here into it.\n"
                             "If a name has changed on the Deluge, the Deluge wins.\n"
                             "Save the song on the Deluge first: the app sees only what is saved.")
        self.sync.clicked.connect(lambda: self.action.emit("sync"))
        top.addWidget(self.sync)
        hv.addLayout(top)
        self.facts = style.muted(QLabel())
        self.facts.setWordWrap(True)
        hv.addWidget(self.facts)
        self.setup = QLabel()
        self.setup.setWordWrap(True)
        hv.addWidget(self.setup)
        prow = QHBoxLayout()
        self.rec_play = QPushButton("▶ Play")
        self.rec_play.setToolTip("Play the selected recording, or the master (Space)")
        self.rec_play.clicked.connect(self._rec_toggle)
        self.rec_stop = QPushButton("■ Stop")
        self.rec_stop.clicked.connect(self._rec_stop)
        self.rec_pos = QSlider(Qt.Horizontal)
        self.rec_pos.setRange(0, 1000)
        self.rec_pos.sliderReleased.connect(self._rec_seek)
        self.rec_time = QLabel("0:00 / 0:00")
        self.rec_name = style.muted(QLabel(""))
        prow.addWidget(self.rec_play)
        prow.addWidget(self.rec_stop)
        prow.addWidget(self.rec_pos, 1)
        prow.addWidget(self.rec_time)
        prow.addWidget(self.rec_name)
        hv.addLayout(prow)
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        outer.addWidget(head)
        outer.addWidget(line)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(self.scroll, 1)
        w = QWidget()
        self.scroll.setWidget(w)
        v = QVBoxLayout(w)
        v.setContentsMargins(12, 8, 12, 12)

        grid = QGridLayout()
        # 1.54 (Nigel, 12 Dec 2026: *the song name in the app should be read only with an edit button. When
        # I change the name, a confirmation should be shown because it will rename all references to that
        # id/song in the app and on the deluge*). The folder a song's work lives in is "<ID> <name>" — on
        # Drive, in every library's Songs folder, and on the Deluge's card, where `send.target_path` names a
        # song's pattern folder after the whole label. So the name is not a field you can edit by typing into
        # it and tabbing away: the same shape as Genre, which has been read-only with a button since 1.16.
        self.name = QLabel("—")
        self.name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.name_btn = QPushButton("Edit…")
        self.name_btn.setToolTip("Renaming a song renames its folder here, in every library, and on the "
                                 "Deluge")
        self.name_btn.clicked.connect(lambda: self.action.emit("rename"))
        self.status = QComboBox()
        for k in S.STATUSES:
            self.status.addItem(S.STATUS_LABELS[k], k)
        self.status.activated.connect(lambda *_: self._save_fields())
        # 1.47: a QSpinBox until Read Deluge started filling this in. The Deluge keeps its tempo as a tick
        # length, not a whole number, so it can hold 143.75 as easily as 143 — an int box would have rounded
        # the instrument's own tempo on the way onto the sheet.
        self.bpm = _Bpm(); self.bpm.setRange(0, 300); self.bpm.setDecimals(2)
        self.bpm.setSpecialValueText("—"); self.bpm.setKeyboardTracking(False)
        self.bpm.editingFinished.connect(self._save_fields)
        self.root = QComboBox(); self.root.addItems(ROOTS); self.root.activated.connect(lambda *_: self._save_fields())
        # 1.47: a dropdown, not free text. `studio.misfits` compares this against each pattern's scale by
        # name, so a typo here quietly made every pattern read as a key misfit. The list is model.SCALES —
        # the scales the pattern checker itself understands — so the card and the checker cannot disagree.
        self.scale = QComboBox(); self.scale.addItems(SCALES)
        self.scale.activated.connect(lambda *_: self._save_fields())
        # 1.48 (Nigel, 12 Dec 2026: *The MPC kit should not be a drop-down but a read-only id and name from
        # the actual kit in the MPC project with the song name*). It was a genre-filtered dropdown for one
        # release; the MPC itself is the better answer, because a project embeds the kit it actually plays.
        # Read-only means there is no `_save_fields` for it either: `_save_fields` must leave `kit` alone, or
        # opening a card with the MPC unplugged would blank what the last read found.
        self.kit = QLabel("—")
        self.kit.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.rating = style.Stars()
        self.rating.changed.connect(lambda *_: self._save_fields())
        self.tags = QLineEdit(); self.tags.setPlaceholderText("dark, driving …")
        self.tags.editingFinished.connect(self._save_fields)
        # 1.16 (Nigel, 1 Dec 2026: "I also need to see the song genre … read only, with a button next to it that
        # says Change Genre"): the genre is in the song's ID, so it is shown rather than edited here — the button
        # opens the one place that changes it, because changing it renames the song.
        self.genre = QLabel("—")
        self.genre_btn = QPushButton("Change Genre")
        self.genre_btn.setToolTip("A song's ID says its genre, so changing it renames the song and everything "
                                  "named after it")
        self.genre_btn.clicked.connect(lambda: self.action.emit("genre"))
        for i, (lab, wid) in enumerate([("Name", self._with_button(self.name, self.name_btn)),
                                        ("Status", self.status), ("BPM", self.bpm),
                                        ("Key", self._pair(self.root, self.scale)),
                                        ("Genre", self._with_button(self.genre, self.genre_btn)),
                                        ("MPC kit", self.kit),
                                        ("Rating", self.rating), ("Tags", self.tags)]):
            grid.addWidget(QLabel(lab), i // 2, (i % 2) * 2)
            grid.addWidget(wid, i // 2, (i % 2) * 2 + 1)
        grid.setColumnStretch(1, 1); grid.setColumnStretch(3, 1)
        v.addLayout(grid)

        # 1.70 (spec 34): the arrangement as the Deluge has it. The line it was typed on is gone (*Remove the
        # arrangement line*): what is on the Deluge is the truth, and a second version of it could only be wrong.
        v.addWidget(_heading("Arrangement"))
        self.arrangement = GridView()
        self.arrangement.edited.connect(self._arrangement_edited)
        v.addWidget(self.arrangement)

        v.addWidget(_heading("Sounds"))
        self.sounds = _table(["Synth", "Name", "Preset", "Role", "Plays in", "Slot", "Program the Deluge sends", "State"])
        self.sounds.itemSelectionChanged.connect(self._sound_selected)
        self.sounds.doubleClicked.connect(lambda *_: self.action.emit("edit"))
        v.addWidget(self.sounds)
        row = QHBoxLayout()
        for text, act in (("Add sound…", "add"), ("Edit…", "edit"), ("Remove", "remove")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, a=act: self.action.emit(a))
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

        v.addWidget(_heading("Patterns"))
        self.pat_label = QLabel()
        self.pat_label.setWordWrap(True)
        v.addWidget(self.pat_label)
        self.patterns = _table(["Clip", "Plays in", "Bars", "Pattern", "Fits the song"])
        self._clips, self.pat_buttons = [], {}
        self.patterns.setContextMenuPolicy(Qt.CustomContextMenu)
        self.patterns.customContextMenuRequested.connect(self._pattern_menu)
        self.patterns.itemSelectionChanged.connect(self._pattern_picked)
        self.patterns.cellDoubleClicked.connect(self._pattern_clicked)
        v.addWidget(self.patterns)
        row = QHBoxLayout()
        for text, act, tip in (("Request a pattern…", "requestpattern", "Ask Claude for a pattern for the "
                                "selected clip's track and section"),
                               ("Add pattern…", "addpattern", "Pick a pattern from the library"),
                               ("Make a song copy", "copypattern", "Turn the selected library pattern into the song's "
                                                                   "own copy (PG04 DR)"),
                               ("Remove", "removepattern", "Take a pattern the song doesn't play off the card")):
            b = QPushButton(text); b.setToolTip(tip)
            self.pat_buttons[act] = b
            b.clicked.connect(self._request_clicked if act == "requestpattern" else
                              lambda _=False, a=act: self.action.emit(a))
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

        # 1.48: what the song's MPC project plays, read off the project itself and never typed here
        # (Nigel: *If the MPC uses an instrument, get that and the preset. If the MPC uses a sample, get
        # that as well*). The track name is his own word for the part, so it leads the row — "Lead" is what
        # he reads; the plugin and its preset are what he reloads.
        v.addWidget(_heading("On the MPC"))
        self.mpc_label = QLabel()
        self.mpc_label.setWordWrap(True)
        v.addWidget(self.mpc_label)
        self.mpc = _table(["Part", "Instrument", "Preset"])
        self.mpc.setToolTip("The plugin instruments the song's MPC project loads, and the preset each is on")
        v.addWidget(self.mpc)
        self.mpc_samples = style.muted(QLabel())
        self.mpc_samples.setWordWrap(True)
        v.addWidget(self.mpc_samples)

        v.addWidget(_heading("Samples"))
        self.smp_label = QLabel()
        v.addWidget(self.smp_label)
        self.samples = _table(["Sample", "On the Deluge card"])
        self.samples.itemSelectionChanged.connect(self._sample_selected)
        self.samples.setToolTip("Double-click a sample to open it in Samples")
        self.samples.cellDoubleClicked.connect(self._sample_open)
        v.addWidget(self.samples)

        # 1.62 (spec 30.6): one line per outboard device — the song's own copy, one of yours, or the studio
        # default. The old free-text "CQ-18T scene" field is the CQ line's Scene now.
        v.addWidget(_heading("Effects"))
        self.fx_label = style.muted(QLabel())
        self.fx_label.setWordWrap(True)
        v.addWidget(self.fx_label)
        self.fx = _table(["Device", "Setting", "Differs"])
        self.fx.setToolTip("Double-click to open the setting in Effects")
        self.fx.cellDoubleClicked.connect(lambda r, _c: self._fx_act("effects_open"))
        self.fx.itemSelectionChanged.connect(self._fx_buttons)
        v.addWidget(self.fx)
        row = QHBoxLayout()
        self.fx_copy = QPushButton("Make song copy")
        self.fx_copy.setToolTip("The song gets its own copy of this device's setting, to change in Effects")
        self.fx_copy.clicked.connect(lambda: self._fx_act("effects_copy"))
        self.fx_default = QPushButton("Use studio default")
        self.fx_default.setToolTip("Point this device back at the studio default. The song's copy is kept")
        self.fx_default.clicked.connect(lambda: self._fx_act("effects_default"))
        self.fx_open = QPushButton("Open in Effects")
        self.fx_open.clicked.connect(lambda: self._fx_act("effects_open"))
        for b in (self.fx_copy, self.fx_default, self.fx_open):
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.effects_fn = None                 # set by the window: -> the Effects library, or None
        self._fx_lines = []

        v.addWidget(_heading("Mix and notes"))
        form = QFormLayout()
        self.mix = QLineEdit(); self.mix.setPlaceholderText("anything else about the mix …")
        self.mix.editingFinished.connect(self._save_fields)
        self.notes = QPlainTextEdit(); self.notes.setFixedHeight(90)
        self.notes.focusOutEvent = self._notes_out
        form.addRow("Mix", self.mix)
        form.addRow("Notes", self.notes)
        v.addLayout(form)
        # 1.1.5 (Nigel, 29 Nov 2026): the song's recordings, one marked as the master, played here
        v.addWidget(_heading("Recordings"))
        self.rec_label = QLabel()
        self.rec_label.setWordWrap(True)
        v.addWidget(self.rec_label)
        self.recs = _table(["", "Recording", "Length", "Format", "Saved"])
        self.recs.setToolTip("Double-click to play · right-click to set the master or open it in your player")
        self.recs.cellDoubleClicked.connect(lambda r, _c: self._rec_play_row(r))
        self.recs.itemSelectionChanged.connect(
            lambda: self.rec_master.setText("Clear master" if (self._rec_selected() and self._rec_selected().master)
                                            else "Set as master"))
        self.recs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.recs.customContextMenuRequested.connect(self._rec_menu)
        v.addWidget(self.recs)
        row = QHBoxLayout()
        self.rec_master = QPushButton("Set as master")
        self.rec_master.clicked.connect(self._rec_set_master)
        self.rec_open = QPushButton("Open folder")
        self.rec_open.clicked.connect(self._rec_folder)
        row.addWidget(self.rec_master)
        row.addWidget(self.rec_open)
        row.addStretch(1)
        v.addLayout(row)
        self.player = R.RecPlayer()
        sc = QShortcut(QKeySequence("Space"), self, activated=self._rec_toggle)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        self._recs = []
        self._rec_timer = QTimer(self)
        self._rec_timer.setInterval(200)
        self._rec_timer.timeout.connect(self._rec_tick)

        row = QHBoxLayout()
        for text, act in (("Song sheet", "sheet"), ("Make a song copy…", "copy"), ("Open the song's folder", "folder")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, a=act: self.action.emit(a))
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)

    @staticmethod
    def _with_button(a, b):
        """A read-only value with a button beside it: the value takes the room, the button stays its own size."""
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(a, 1)
        h.addWidget(b)
        return w

    @staticmethod
    def _pair(a, b):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(a)
        h.addWidget(b, 1)
        return w

    # ---------------------------------------------------------------- show
    def show_card(self, card, studio):
        self.card, self.studio = card, studio
        self._loading = True
        d = card.d
        self.title.setText(card.label)
        # 1.16: a code the genre list doesn't know (EL01, from before genres) is not a genre — saying "Electro"
        # because the first letter happens to match would be a lie, so it says there isn't one.
        code = card.genre_code
        whole = genres.label(code) if code in genres.GENRES else ""
        self.genre.setText(whole or f"No genre yet  ({S.split_id(card.sid)[0]} isn't one of your genres)")
        bits = [whole]
        bits.append(cliplist.count(card))
        if d.get("from"):
            bits.append(f"from {d['from']}")
        dl = d.get("deluge") or {}
        bits.append(f"Deluge song {os.path.basename(dl['file'])} read {dl.get('read', '').replace('T', ' ')}"
                    if dl.get("file") else "Deluge song not read yet")
        self.facts.setText(" · ".join(bits))
        self.setup.setText("<b>To play:</b> " + card.setup_line())
        self.scroll.verticalScrollBar().setValue(0) if getattr(self, "_shown_sid", None) != card.sid else None
        self._shown_sid = card.sid
        self.name.setText(card.name or "—")
        self.status.setCurrentIndex(max(0, self.status.findData(card.status)))
        self.bpm.setValue(float(d.get("bpm") or 0))
        k = d.get("key") or {}
        self.root.setCurrentText(k.get("root", ""))
        self._set_scale(k.get("scale", ""))
        self._show_kit(card)
        self.arrangement.show_card(card)
        when = (dl.get("read") or "").replace("T", " ")
        if when[:10] == time.strftime("%Y-%m-%d"):
            when = when[11:]                        # today: the time is enough
        self.synced.setText(f"synced {when}" if when else "not synced yet")
        self.b_undo.setVisible(bool((d.get("grid") or {}).get("wrote")))
        self.rating.set(d.get("rating") or 0)
        self.tags.setText(", ".join(d.get("tags") or []))
        mix = d.get("mix") or {}
        self.mix.setText(mix.get("notes", ""))
        self.fill_effects()
        self.notes.setPlainText(d.get("notes", ""))
        self._fill_sounds()
        self._fill_mpc(card)
        self._fill_patterns()
        self._fill_samples()
        self._fill_recordings()
        self._loading = False

    def _set_scale(self, scale: str):
        """Pick a scale in the list, keeping one the list hasn't got rather than silently clearing it — a card
        written before 1.47 can hold anything that was typed."""
        scale = (scale or "").strip()
        i = self.scale.findText(scale)
        if scale and i < 0:
            self.scale.addItem(scale)
            i = self.scale.count() - 1
        self.scale.setCurrentIndex(max(0, i))

    def _fill_mpc(self, card):
        """The song's MPC project: its instruments, and a line saying what was read (1.48)."""
        mpc = (card.d.get("mpc") or {}) if card else {}
        insts = mpc.get("instruments") or []
        self.mpc.setRowCount(len(insts))
        for i, x in enumerate(insts):
            preset = x.get("preset") or ""
            # `edited` is carried because a preset name on a sheet is a wrong answer once the sound has been
            # moved off it, not a rounded one.
            if preset and x.get("edited"):
                preset += " (edited)"
            for j, val in enumerate((x.get("track") or "", x.get("instrument") or "", preset)):
                self.mpc.setItem(i, j, _item(val))
        _fit(self.mpc, 0)                   # or the table keeps its default height under two rows
        bits = []
        if mpc.get("project"):
            bits.append(f"Project <b>{mpc['project']}</b>")
        elif mpc.get("read"):
            bits.append(f"No MPC project found for {card.sid}")
        else:
            bits.append("The MPC hasn't been read here yet")
        if mpc.get("problem"):
            bits.append(mpc["problem"])
        smp = mpc.get("samples") or []
        if smp:
            bits.append(f"{len(smp)} sample{'' if len(smp) == 1 else 's'}")
        if mpc.get("midi"):
            bits.append("sequences " + ", ".join(mpc["midi"]))
        if mpc.get("passed_over"):
            # A second project for one song is not an error, but a card that silently showed the newest
            # would hide that a choice was made.
            bits.append("also for this song: " + ", ".join(mpc["passed_over"]))
        if mpc.get("read"):
            bits.append(f"read {mpc['read'].replace('T', ' ')}")
        self.mpc_label.setText(" · ".join(bits))
        # Named, not just counted (Nigel: *If the MPC uses a sample, get that as well*). On the card there
        # is room and it scrolls; the sheet prints the count, because sixteen drum one-shots at a music
        # stand are noise and the kit's name already says which they are.
        # Sorted for reading only. The stored order is the project's own sample-pool order, which carries no
        # meaning (it is not pad order), so sorting loses nothing and makes sixteen names scannable.
        self.mpc_samples.setText("Samples: " + ", ".join(sorted(os.path.splitext(x)[0] for x in smp))
                                 if smp else "")
        self.mpc_samples.setVisible(bool(smp))

    def _show_kit(self, card):
        """The MPC kit, read off the song's own MPC project (1.48).

        Three answers, and the third is why this is not simply blank-or-filled. The project says which kit
        it plays, so a project that was found gives the kit's ID and name. A look that found no project for
        this song says so — his choice, because a blank field cannot be told from one nobody has filled. And
        **no look at all is a fourth state that must not be reported as the second**: a card opened with the
        MPC unplugged has to keep what the last read found rather than claim the instrument has no project,
        so the absence of an `mpc` block reads as "not read yet".
        """
        mpc = (card.d.get("mpc") or {}) if card else {}
        kit = mpc.get("kit") or {}
        if kit.get("name") or kit.get("id"):
            self.kit.setText(kit.get("name") or kit.get("id"))
            return
        if mpc.get("problem"):
            self.kit.setText(f"— ({mpc['problem']})")
        elif mpc.get("read"):
            self.kit.setText(f"— (no MPC project named {card.sid}" + (" has a kit)" if mpc.get("project")
                                                                      else " was found)"))
        elif (card.d.get("kit") or {}).get("id"):
            self.kit.setText((card.d["kit"]["id"]) + " (from the card; the MPC hasn't been read here)")
        else:
            self.kit.setText("— (the MPC hasn't been read yet)")

    # ---------------------------------------------------------------- recordings (1.1.5)
    def _fill_recordings(self):
        c = self.card
        if self.player.path and os.path.dirname(self.player.path) != R.folder_of(c):
            self.stop_playback()                       # another song: stop what was playing
        self._recs = R.list_recordings(R.folder_of(c), c.d.get("master", ""))
        t = self.recs
        t.setRowCount(0)
        for i, r in enumerate(self._recs):
            t.insertRow(i)
            fmt = f"{r.rate / 1000:g} kHz · {'stereo' if r.channels == 2 else 'mono' if r.channels == 1 else r.channels}" \
                if r.rate else "can't be played here"
            for j, val in enumerate(["★ master" if r.master else "", r.name, R.time_text(r.seconds), fmt,
                                     time.strftime("%d %b %Y", time.localtime(r.mtime))]):
                t.setItem(i, j, _item(val, r.path if j == 1 else None))
        _fit(t)
        if self._recs:
            m = next((r for r in self._recs if r.master), None)
            self.rec_label.setText(f"Master: <b>{m.name}</b>" if m else
                                   "No master yet — select the finished mix and press <b>Set as master</b>.")
        else:
            self.rec_label.setText("None yet — put masters and stems in the song's Recordings folder "
                                   "(Open folder), then Rescan.")
        if not self.player.available:
            self.rec_label.setText(self.rec_label.text() + f"<br>{style.friendly(self.player.error)}")
        for w in (self.rec_play, self.rec_stop, self.rec_pos, self.rec_time, self.rec_name):
            w.setVisible(bool(self._recs))                   # the header's player shows when there is something to play
        self.rec_master.setEnabled(bool(self._recs))
        self._rec_tick()

    def _rec_selected(self):
        r = self.recs.currentRow()
        return self._recs[r] if 0 <= r < len(self._recs) else None

    def _rec_play_row(self, row):
        if 0 <= row < len(self._recs):
            self.recs.selectRow(row)
            self._rec_start(self._recs[row])

    def _rec_start(self, rec):
        if not self.player.available:
            QMessageBox.information(self, "Recordings", f"{self.player.error}\n\nRight-click › Open in your player.")
            return
        try:
            if self.player.path != rec.path:
                self.player.open(rec.path)
            self.player.play()
        except Exception as e:  # noqa: BLE001 — a file soundfile can't read
            QMessageBox.warning(self, "Recordings", f"Can't play {rec.name} here: {e}\n\n"
                                                    "Right-click › Open in your player.")
            return
        self._rec_timer.start()
        self._rec_tick()

    def _rec_toggle(self):
        if self.player.playing:
            self.player.pause()
            self._rec_tick()
            return
        rec = self._rec_selected() or (next((r for r in self._recs if r.path == self.player.path), None)) or \
            (self._recs[0] if self._recs else None)
        if rec:
            self._rec_start(rec)

    def _rec_stop(self):
        self.player.stop()
        self._rec_tick()

    def stop_playback(self):
        """Stop and let go of the file (another song shown, the window closing)."""
        self.player.close()
        self._rec_timer.stop()
        self._rec_tick()

    def _rec_seek(self):
        if self.player.path and self.player.duration:
            self.player.seek(self.rec_pos.value() / 1000 * self.player.duration)
            self._rec_tick()

    def _rec_tick(self):
        p = self.player
        self.rec_play.setText("❚❚ Pause" if p.playing else "▶ Play")
        if not self.rec_pos.isSliderDown():
            self.rec_pos.setValue(int(1000 * p.position / p.duration) if p.duration else 0)
        self.rec_time.setText(f"{R.time_text(p.position)} / {R.time_text(p.duration)}")
        self.rec_name.setText(os.path.basename(p.path))
        if not p.playing:
            self._rec_timer.stop()

    def _rec_set_master(self):
        rec = self._rec_selected()
        if not rec or not self.card:
            return
        d = self.card.d
        d["master"] = "" if rec.master else rec.name
        if d["master"] and self.card.status not in ("finished", "shelved") and QMessageBox.question(
                self, "Set as master", f"{rec.name} is the master. Mark {self.card.sid} as Finished too?") \
                == QMessageBox.Yes:
            d["status"] = "finished"
            self.status.setCurrentIndex(max(0, self.status.findData("finished")))
        self.card.save()
        if self.studio:
            self.studio.journal("master" if d["master"] else "master cleared", self.card.sid, rec.path)
        self._fill_recordings()
        self.changed.emit()

    def _rec_menu(self, pos):
        r = self.recs.rowAt(pos.y())
        if r < 0:
            return
        self.recs.selectRow(r)
        rec = self._recs[r]
        m = QMenu(self)
        m.addAction("Play", lambda: self._rec_start(rec))
        m.addAction("Clear the master" if rec.master else "Set as master", self._rec_set_master)
        m.addSeparator()
        m.addAction("Open in your player", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(rec.path)))
        m.addAction("Open folder", self._rec_folder)
        m.exec(self.recs.viewport().mapToGlobal(pos))

    def _rec_folder(self):
        if not self.card:
            return
        f = R.folder_of(self.card)
        os.makedirs(f, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(f))

    def _fill_sounds(self):
        c, t = self.card, self.sounds
        t.setRowCount(0)
        for i, s in enumerate(c.sounds()):
            synth = s.get("synth", "")
            name = self.studio.name_of(s)
            origin = self.studio.label_for(s["origin"]) if s.get("origin") else ("the song's own" if synth == "deluge" else "—")
            if (self.studio.patch(s.get("origin", "")) or {}).get("song_copy"):       # 1.1 (spec 15.3)
                origin += " · song copy" + (f", from {s['from']}" if s.get("from") else "")
            plays = ", ".join(c.section_label(x) for x in s.get("plays_in", []))
            copies = genres.SYNTHS.get(synth, {}).get("copies")
            sl = self.studio.slot_of(s) if copies else None
            slot = S.slot_text(synth, sl) if sl else ""
            prog = S.program_text(synth, sl) if sl else ""
            warn = ""
            if copies and not sl:
                state = "not seen on the synth"
                warn = _instruments.get(synth).unplaced
            elif copies:
                state = "● on the synth"
            else:
                state = "in the Deluge song" if (c.d.get("deluge") or {}).get("file") else ""
            t.insertRow(i)
            for j, v in enumerate([genres.synth_label(synth), name, origin, s.get("role", ""), plays, slot, prog, state]):
                t.setItem(i, j, _item(v, i if j == 0 else None, warn or None))
        _fit(t)

    def _fill_patterns(self):
        """1.70.1 (`sm/cliplist.py`): one line for each clip on the Deluge, named by the grid, then the patterns on
        the card that the song doesn't play."""
        t, c = self.patterns, self.card
        self._clips = cliplist.rows(c, self.studio)
        t.setRowCount(0)
        self.pat_label.setText("" if self._clips else "None yet — Sync fills these in from the song's own clips; "
                                                      "Add pattern… picks from the library.")
        self.pat_label.setVisible(not self._clips)
        for i, r in enumerate(self._clips):
            mis = self.studio.misfits(c, c.patterns()[r.at].get("id", ""))
            fits = "⚠ " + " and ".join(mis) + " differ" if mis else "yes" if c.patterns()[r.at].get("id") else ""
            t.insertRow(i)
            for j, v in enumerate((r.clip, r.plays, r.bars, r.pattern, fits)):
                t.setItem(i, j, _item(v, None, "The pattern's key or tempo isn't the song's" if mis and j == 4 else
                                      r.tip or None))
        _fit(t, 0)
        t.setVisible(bool(self._clips))
        self._pattern_picked()

    def current_clip(self):
        """The selected line of the Patterns list, or None."""
        rows = self.patterns.selectionModel().selectedRows() if self.patterns.selectionModel() else []
        return self._clips[rows[0].row()] if rows and self.card and rows[0].row() < len(self._clips) else None

    def current_pattern(self):
        r = self.current_clip()
        return self.card.patterns()[r.at] if r else None

    def _pattern_picked(self):
        """Request… needs a clip; Make a song copy and Remove need a pattern, and a clip is the Deluge's."""
        r, x = self.current_clip(), self.current_pattern() or {}
        self.pat_buttons["requestpattern"].setEnabled(bool(r and r.track and r.sections))
        self.pat_buttons["copypattern"].setEnabled(bool(x.get("id")))
        self.pat_buttons["removepattern"].setEnabled(bool(x.get("id")) and (not x.get("clip") or bool(x.get("not_in_song"))))

    def request_menu(self, r) -> QMenu:
        """One entry for each section the clip plays in."""
        m = QMenu(self)
        for sec in r.sections if r and r.track else []:
            m.addAction(f"Request a pattern for {sec}…",
                        lambda s=sec: self.request_pattern.emit(cliplist.request(self.card, r, s)))
        return m

    def _request_clicked(self):
        r = self.current_clip()
        m = self.request_menu(r) if r else None
        if m and len(m.actions()) == 1:
            m.actions()[0].trigger()
        elif m and m.actions():
            b = self.pat_buttons["requestpattern"]
            m.exec(b.mapToGlobal(b.rect().bottomLeft()))

    def _pattern_menu(self, pos):
        i = self.patterns.rowAt(pos.y())
        if not 0 <= i < len(self._clips):
            return
        self.patterns.selectRow(i)
        r = self._clips[i]
        m = self.request_menu(r)
        if r.pid:
            m.addAction("Open in Patterns", lambda: self.open_pattern.emit(r.pid))
        if m.actions():
            m.exec(self.patterns.viewport().mapToGlobal(pos))

    def _pattern_clicked(self, r, c):
        if r < len(self._clips) and self._clips[r].pid:
            self.open_pattern.emit(self._clips[r].pid)

    def _fill_samples(self):
        t = self.samples
        t.setRowCount(0)
        lines = self.card.samples()
        self.smp_label.setText(f"{len(lines)} sample{'s' if len(lines) != 1 else ''}, from the Deluge song" if lines else
                               "None yet — Read Deluge fills these in from the song file.")
        for i, s in enumerate(lines):
            t.insertRow(i)
            lab = self.studio.label_for(s["id"]) if s.get("id") else "not in the library"
            t.setItem(i, 0, _item(lab, i))
            t.setItem(i, 1, _item(s.get("path", "")))
        _fit(t, 0)
        t.setVisible(bool(lines))

    def _sample_open(self, r, c):
        it = self.samples.item(r, 0)
        i = it.data(Qt.UserRole) if it else None
        lines = self.card.samples() if self.card else []
        if i is not None and i < len(lines) and (lines[i].get("id") or lines[i].get("path")):
            self.open_sample.emit(lines[i].get("id") or "", lines[i].get("path") or "")

    # ---------------------------------------------------------------- edits
    def _save_fields(self):
        if self._loading or not self.card:
            return
        d = self.card.d
        # 1.54: the name is read-only here and changed only by Rename, which moves folders. Writing it
        # back from the label would be harmless today and a silent revert the first time the label were ever
        # set from anything but the card — the same trap `kit` is kept out of, two fields below.
        d["status"] = self.status.currentData()
        d["bpm"] = S.tidy_bpm(self.bpm.value())
        d["key"] = {"root": self.root.currentText(), "scale": self.scale.currentText().strip()} if self.root.currentText() else {}
        # 1.70: the arrangement is the Deluge's and is written by sm/grid.py, never from this form
        # 1.48: the kit comes off the MPC project and is written by `mpcsong.apply`, so the card view never
        # writes it. Touching it here would blank it whenever a card is opened with the MPC unplugged.
        d["rating"] = self.rating.value
        d["tags"] = [x.strip() for x in self.tags.text().split(",") if x.strip()]
        # 1.62: the CQ scene is the CQ line's now, so the old field is left exactly as it was
        d.setdefault("mix", {})["notes"] = self.mix.text().strip()
        d["notes"] = self.notes.toPlainText().strip()
        self.card.save()
        self.title.setText(self.card.label)
        self.setup.setText("<b>To play:</b> " + self.card.setup_line())
        self._fill_patterns()
        self.changed.emit()

    def _arrangement_edited(self):
        """A section or track was named, or a section split or joined."""
        if self.card:
            self.card.save()
            self._fill_sounds()                     # "plays in" says the section's name
            self._fill_patterns()
            self.changed.emit()

    # ---------------------------------------------------------------- effects (1.62)
    def fill_effects(self):
        lib = self.effects_fn() if callable(self.effects_fn) else None
        self._fx_lines = []
        if lib is None or self.card is None:
            self.fx.setRowCount(0)
            self.fx_label.setText("Choose the Studio folder in Settings to see the effects.")
            _fit(self.fx)
            self._fx_buttons()
            return
        from sm.effects import library as EL
        keep = self.fx.currentRow()
        self._fx_lines = EL.card_lines(lib, self.card)
        self.fx.setRowCount(len(self._fx_lines))
        for i, x in enumerate(self._fx_lines):
            st = x["setting"]
            what = ("Studio default" if st.kind == "default" else
                    "Song copy" if st.kind == "song" else
                    f"{st.label} · factory preset" if st.kind == "factory" else f"{st.label} · your own")
            if x.get("scene"):
                what += f" · Scene {x['scene']}"
            n = len(x["differs"])
            diff = "" if st.kind == "default" else (f"{n} from {EL.STUDIO}" if n else f"same as {EL.STUDIO}")
            if x["moved"]:
                diff = "⚠ " + diff + " — the default has changed since"
            if x["missing"]:
                diff = "⚠ the song's copy isn't there — showing the default"
            self.fx.setItem(i, 0, _item(x["device"], i))
            self.fx.setItem(i, 1, _item(what))
            self.fx.setItem(i, 2, _item(diff))
        _fit(self.fx)
        if 0 <= keep < len(self._fx_lines):
            self.fx.selectRow(keep)
        own = sum(1 for x in self._fx_lines if x["setting"].kind != "default")
        self.fx_label.setText(f"{own} of {len(self._fx_lines)} devices have a setting of their own for this song; "
                              "the rest are on the studio default. Every setting prints on the song sheet's "
                              "Effects page.")
        self._fx_buttons()

    def _fx_current(self):
        r = self.fx.currentRow()
        return self._fx_lines[r] if 0 <= r < len(self._fx_lines) else None

    def _fx_buttons(self):
        x = self._fx_current()
        self.fx_copy.setEnabled(x is not None and x["setting"].kind != "song")
        self.fx_default.setEnabled(x is not None and x["setting"].kind != "default")
        self.fx_open.setEnabled(x is not None)

    def _fx_act(self, what):
        x = self._fx_current()
        if x is not None:
            self.action.emit(f"{what}:{x['code']}")

    def _notes_out(self, ev):
        QPlainTextEdit.focusOutEvent(self.notes, ev)
        self._save_fields()

    def current_sound(self):
        rows = self.sounds.selectionModel().selectedRows() if self.sounds.selectionModel() else []
        if not rows or not self.card:
            return None
        it = self.sounds.item(rows[0].row(), 0)
        i = it.data(Qt.UserRole) if it else None
        return self.card.sounds()[i] if i is not None and i < len(self.card.sounds()) else None

    def _sound_selected(self):
        s = self.current_sound()
        self.selected.emit(("sound", s) if s else None)

    def _sample_selected(self):
        rows = self.samples.selectionModel().selectedRows()
        if rows:
            i = self.samples.item(rows[0].row(), 0).data(Qt.UserRole)
            self.selected.emit(("sample", self.card.samples()[i]))
