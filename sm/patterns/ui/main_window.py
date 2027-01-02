"""The Patterns window (spec 11.6, Studio Manager 1.1): the left pane (LIBRARY by genre and part, SOURCES, TARGETS,
SMART LISTS — no colour), a pattern list in the middle with the step view under it, and the inspector on the right.
Send to Deluge (send_ui.py, send.py): every write planned and shown first."""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractItemView, QFormLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QToolBar, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from sm import __version__ as APP_VERSION           # 1.19: the app's version, not the folded-in app's
from sm.patterns import APP_NAME
from sm.patterns import deluge as dl
from sm.patterns import library as L
from sm.patterns import model as m
from sm.patterns import search as srch
from sm.patterns import standards as S
from sm.patterns.db import DB
from sm.logs import open_folder
from sm.patterns.settings import Settings
from sm.patterns.ui.dialogs import AssignDialog, RequestDialog
from sm.patterns.ui.send_ui import SendMixin
from sm.patterns.ui.takeback_ui import TakeBackMixin
from sm.patterns.ui.tosongs_ui import ToSongsMixin
from sm.ui import look, style
from sm.ui.jobs import Job, run_job
from sm.patterns.ui.step_view import StepView

log = logging.getLogger("sm.patterns.ui")


def GREEN():
    """Up to date: plain ink. (Green until 1.9; the words say it.)"""
    return look.q("ink")


def AMBER():
    """Something to look at: an older revision, a voice that would be left out."""
    return look.q("warn")


def MUTED():
    return look.q("muted")


STATE_TEXT = {"current": "On the Deluge, up to date", "old": "On the Deluge, older revision", "yours": "Yours",
              "kept": "Yours, kept on the PC", "problem": "Won't read", "retired": "From a retired set"}
PART_NAMES = m.PART_TITLES
STARS = ["—", "★", "★★", "★★★", "★★★★", "★★★★★"]


def breakable(path: str) -> str:
    """Let a long Deluge path wrap after each slash in a label."""
    return path.replace("/", "/\u200b")


def stars(n: int) -> str:
    return STARS[max(0, min(5, int(n or 0)))]


class MainWindow(SendMixin, ToSongsMixin, TakeBackMixin, QMainWindow):
    def __init__(self, settings: Settings, db: DB | None = None, hooks=None):
        super().__init__()
        self.settings = settings
        self.db = db or DB()
        # Studio Manager 0.5 (spec 11.3, 11.4): songs for sets, one Read Deluge, the next free ID, the Deluge lent to
        # one section at a time. None when run on its own (the tests).
        self.hooks = hooks
        self._reading = False
        self.lib: L.Library | None = None
        self.dfiles: list[dict] = []
        self.dinfo: dict = {}
        self.dmatch: dict = {}
        self.dstates: dict = {}
        self.dstds: dict = {}
        self.current = None              # the Pattern shown
        self.current_file = None         # the Deluge file dict shown (TARGETS › DELUGE)
        self.view = None                 # what the middle shows: ("set", sid) | ("list", title, query) | ...
        self.sig = ()
        self.scanning = False
        self.deluge_seen = False
        self._pending = {}
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.flush_edits)
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(1400, 860)
        self._build_toolbar()
        self._build_body()
        self.statusBar().showMessage("Starting…")
        QTimer.singleShot(0, self._startup)

    # ------------------------------------------------------------------ Studio Manager (0.5)
    @property
    def reading(self) -> bool:
        """True while this section uses the Deluge — or another section does (spec 11.3)."""
        return self._reading or bool(self.hooks and self.hooks.deluge_busy("patterns"))

    @reading.setter
    def reading(self, on: bool):
        if self.hooks and on != self._reading:
            (self.hooks.take_deluge if on else self.hooks.give_deluge)("patterns")
        self._reading = on

    def shutdown(self):
        self.flush_edits()

    def _song_line(self, text: str):
        """The line under the heading that links a song's pattern to its song: no line, no gap."""
        self.song_lbl.setText(text)
        self.song_lbl.setVisible(bool(text))

    def _song_link(self, href):
        kind, _, sid = href.partition(":")
        if kind == "open" and self.hooks:
            self.hooks.open_song(sid)
        elif kind == "pattern":
            self.show_pattern_id(sid)

    def songs_of(self, pid: str) -> set:
        """The song IDs whose cards list a pattern (Studio Manager's song cards)."""
        if not self.hooks or not pid:
            return set()
        return {sid for sid, _label in self.hooks.songs_using(pid)}

    # ------------------------------------------------------------------ layout
    def _build_toolbar(self):
        """1.2: the order every section uses — actions, Rescan, search, Save as smart list, the Deluge's state.
        History and Help are on Studio Manager's rail."""
        tb = QToolBar("Main")
        tb.setMovable(False)
        self.addToolBar(tb)
        a = QAction("Request patterns…", self)
        a.setToolTip("Write a request for Claude and copy it, to paste into the Music Studio chat")
        a.triggered.connect(lambda: self._request())
        tb.addAction(a)
        self.read_act = QAction("Read Deluge", self)
        self.read_act.setToolTip("See which patterns are on the Deluge (over USB, or from the card in the reader). "
                                 "Nothing is written to it.")
        self.read_act.triggered.connect(lambda: self.hooks.read_all() if self.hooks else self.read_deluge())
        tb.addAction(self.read_act)
        self.send_act = QAction("Send to Deluge…", self)
        self.send_act.setToolTip("Copy the selected patterns to the Deluge. The changes are shown before anything is "
                                 "written.")
        self.send_act.triggered.connect(self._send_current)
        tb.addAction(self.send_act)
        a = QAction("Mappings…", self)
        a.setToolTip("The drum mapping standards: where each voice lands on each device, and what a translation "
                     "would leave out. Printable.")
        a.triggered.connect(self._mappings)
        tb.addAction(a)
        a = QAction("Reload library", self); a.setShortcuts(["F5", "Ctrl+R"])
        a.setToolTip("Read the library folder again (F5)")
        a.triggered.connect(lambda: self.scan())
        tb.addAction(a); self.addAction(a)
        if self.hooks is None:                     # on its own (tests): History is on the rail in Studio Manager
            a = QAction("History", self)
            a.triggered.connect(self.show_history)
            tb.addAction(a)
        tb.addSeparator()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search — e.g.  velvet   genre:psychill part:bass style:rolling bars:4 notondeluge")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(380)
        self.search.returnPressed.connect(self._do_search)
        tb.addWidget(self.search)
        tb.addWidget(style.help_button("The search filters", self._search_help))
        sv = QPushButton("Save as smart list…"); sv.clicked.connect(self._save_smart)
        sv.setToolTip("Keep this search under SMART LISTS")
        tb.addWidget(sv)
        tb.addWidget(style.spacer())
        self.pill = QLabel()
        tb.addWidget(self.pill)
        self._set_pill(None)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: (self.search.setFocus(), self.search.selectAll()))

    def _set_pill(self, text, ok=False):
        if not text:
            text, ok = "Deluge: not read yet", False
        style.pill(self.pill, text, ok)

    def _build_body(self):
        split = QSplitter()
        self.setCentralWidget(split)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(self._tree_select)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        split.addWidget(self.tree)
        # middle
        self.tree.setMinimumWidth(200)
        mid = style.pane(QWidget())
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        self.head = style.title(QLabel())
        self.sub = style.muted(QLabel())
        self.song_lbl = QLabel()                   # a song copy: its song, and the pattern it came from
        self.song_lbl.setTextFormat(Qt.RichText)
        self.song_lbl.linkActivated.connect(self._song_link)
        hv = QVBoxLayout(); hv.setContentsMargins(9, 14, 18, 8); hv.setSpacing(2); hv.addWidget(self.head); hv.addWidget(self.sub); hv.addWidget(self.song_lbl)
        ml.addLayout(hv)
        self.stack = QStackedWidget()
        self.table = QTableWidget(0, 0)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        style.table(self.table, name=0)
        self.table.setSortingEnabled(True)
        self.table.currentCellChanged.connect(lambda r, *_: self._row_select(r))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        self.stack.addWidget(self.table)
        self.welcome = QLabel()
        self.welcome.setWordWrap(True)
        self.welcome.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.welcome.setContentsMargins(18, 10, 18, 18)
        self.stack.addWidget(self.welcome)
        msplit = QSplitter(Qt.Vertical)
        msplit.addWidget(self.stack)
        self.steps = StepView()
        sc = QScrollArea(); sc.setWidget(self.steps); sc.setWidgetResizable(True); style.pane(sc.viewport())
        msplit.addWidget(sc)
        msplit.setSizes([200, 520])
        ml.addWidget(msplit, 1)
        split.addWidget(mid)
        # inspector
        insp = QWidget()
        il = QVBoxLayout(insp)
        style.pane(insp, il)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(insp)      # taller than a small window
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); scroll.setMinimumWidth(372)
        self.i_title = style.title(QLabel("Select a pattern"))
        self.i_title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.i_sub = style.muted(QLabel()); self.i_sub.setWordWrap(True)
        il.addWidget(self.i_title); il.addWidget(self.i_sub)
        form = QFormLayout()
        self.f = {}
        for k in ("Notes", "Accents", "Ghosts", "Iterance", "Fill", "Not fill", "Nudged", "Comment"):
            lb = QLabel(); lb.setWordWrap(True); lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.f[k] = lb
            form.addRow("Notes" if k == "Notes" else k, lb)
        self.rating = style.Stars()
        self.rating.changed.connect(self._rating_changed)
        form.addRow("Rating", self.rating)
        self.tags = QLineEdit(); self.tags.setPlaceholderText("rolling, dark, intro …")
        self.tags.textEdited.connect(lambda t: self._edited("tags", self._cur_key(), t, self._cur_set()))
        self.tags.editingFinished.connect(self._tags_done)
        form.addRow("Tags", self.tags)
        self.notes = QLineEdit(); self.notes.setPlaceholderText("e.g. hats too busy")
        self.notes.textEdited.connect(lambda t: self._edited("notes", self._cur_key(), t, self._cur_set()))
        self.notes.editingFinished.connect(self.flush_edits)
        form.addRow("Your notes", self.notes)
        self.used_in = QLabel(); self.used_in.setWordWrap(True); self.used_in.setTextFormat(Qt.RichText)
        self.used_in.linkActivated.connect(self._song_link)
        form.addRow("Used in", self.used_in)
        il.addSpacing(4); il.addLayout(style.form(form))
        # 1.53: the verdict on a song's pattern. Only a song pattern has one — the library's own patterns are
        # not auditioned and thrown away, they are the library.
        self.verdict_box = QWidget()
        vb = QVBoxLayout(self.verdict_box); vb.setContentsMargins(0, 6, 0, 0); vb.setSpacing(4)
        vb.addWidget(style.rule()); vb.addWidget(style.heading("Tried it on the Deluge?"))
        self.verdict_lbl = QLabel(); self.verdict_lbl.setWordWrap(True)
        vb.addWidget(self.verdict_lbl)
        vrow = QHBoxLayout(); vrow.setContentsMargins(0, 0, 0, 0)
        self.keep_this = style.primary(QPushButton("Keep it"))
        self.keep_this.setToolTip("It works: keep it for this song. Your notes go in the song's feedback.json, "
                                  "which the next request for this song reads.")
        self.keep_this.clicked.connect(self._keep_this)
        self.drop_this = QPushButton("Delete it…")
        self.drop_this.setToolTip("It doesn't work: say why, and it goes to the library's trash. Your reason "
                                  "stays in the song's feedback.json so the next request doesn't repeat it.")
        self.drop_this.clicked.connect(self._drop_this)
        self.undecide = QPushButton("Not yet")
        self.undecide.setToolTip("Take the verdict back: it is waiting to be judged again")
        self.undecide.clicked.connect(self._undecide)
        for b in (self.keep_this, self.drop_this, self.undecide):
            vrow.addWidget(b)
        vrow.addStretch()
        vb.addLayout(vrow)
        il.addWidget(self.verdict_box)
        self.copy_btn = QPushButton("Make a song copy…")
        self.copy_btn.setToolTip("A copy named after a song (PG01 DR) that you can change for that song alone")
        self.copy_btn.clicked.connect(lambda: self.make_song_copy())
        il.addWidget(self.copy_btn)
        self.assign_btn = QPushButton("Set genre and part…")
        self.assign_btn.setToolTip("Give this pattern a genre and part, and so an ID like PCBS015")
        self.assign_btn.clicked.connect(lambda: self.assign(self._selected_list_patterns() or [self.current]))
        il.addWidget(self.assign_btn)
        self.plays_on = QLabel(); self.plays_on.setWordWrap(True)
        il.addSpacing(6); il.addWidget(style.rule()); il.addWidget(style.heading("Plays on"))
        il.addWidget(self.plays_on)
        self.on_deluge = QLabel(); self.on_deluge.setWordWrap(True)
        self.on_deluge.setTextInteractionFlags(Qt.TextSelectableByMouse)
        il.addSpacing(6); il.addWidget(style.rule()); il.addWidget(style.heading("On the Deluge"))
        il.addWidget(self.on_deluge)
        self.keep_btn = QPushButton("Keep on PC")
        self.keep_btn.setToolTip("Copy this pattern from the Deluge into the library's User folder, with an ID from its "
                                 "genre and part")
        self.keep_btn.clicked.connect(self._keep)
        il.addWidget(self.keep_btn)
        self.open_btn = QPushButton("Show the file")
        self.open_btn.clicked.connect(self._show_file)
        il.addWidget(self.open_btn)
        il.addStretch()
        split.addWidget(scroll)
        split.setSizes([240, 800, 372])
        split.setStretchFactor(1, 1)
        for k in range(6):
            QShortcut(QKeySequence(str(k)), self, activated=lambda k=k: self._rate_key(k))
        self._clear_inspector()

    # ------------------------------------------------------------------ start-up
    def _startup(self):
        root = self.settings["library_root"]
        if os.path.isdir(os.path.dirname(root.rstrip("\\/")) or root) or os.path.isdir(root):
            # The one-time moves (Claude into AI, genre folders split, sets retired) are not here any more:
            # 1.19.1 put them in sm/migrations.py, run from Studio Manager before any section reads a folder.
            try:
                made = L.make_folders(root)
                if made:
                    log.info("Made library folders: %s", made)
            except OSError as e:
                QMessageBox.warning(self, APP_NAME, f"Couldn't make the library folders in {root}:\n{e}")
        self.dfiles, self.dinfo = self.db.load_deluge()
        self.scan(then=self._after_first_scan)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self._watch_tick)
        self.watch.start(10_000)

    def _after_first_scan(self):
        if self.lib and self.lib.unassigned() and not self.db.state("assign_asked"):
            self.db.set_state("assign_asked", "1")         # 1.1 (spec 17.1): asked once; the smart list keeps them
            QTimer.singleShot(0, lambda: self.assign(self.lib.unassigned(), "Give your patterns a genre and part"))
        if self.dinfo.get("when"):
            self._set_pill(f"Deluge read {dl.when_text(self.dinfo['when'])} ({self.dinfo.get('how', '')})", True)
        self._look_for_deluge()

    # ------------------------------------------------------------------ scanning and watching (spec 12.2)
    def scan(self, then=None, quiet=False):
        if self.scanning:
            return
        self.scanning = True
        root = self.settings["library_root"]
        if not quiet:
            self.statusBar().showMessage("Reading the library…")

        def work(progress):
            sig = L.signature(root) if os.path.isdir(root) else ()
            return L.scan(root, self.db, progress), sig

        def done(res):
            self.scanning = False
            self.lib, self.sig = res
            self._rematch()
            self._fill_tree()
            n = len(self.lib.patterns())
            self.statusBar().showMessage(f"{n} patterns"
                                         + (f" · {len(self.lib.problems)} problems" if self.lib.problems else ""))
            if then:
                then()

        def failed(msg):
            self.scanning = False
            QMessageBox.warning(self, APP_NAME, f"The library couldn't be read.\n\n{msg}")
        run_job(Job(work, wants_progress=True), done, failed,
                lambda i, n, s: self.statusBar().showMessage(f"Reading {s} ({i + 1} of {n})…"))

    def _watch_tick(self):
        if self.scanning or not self.lib:
            return
        root = self.settings["library_root"]

        def work():
            return L.signature(root) if os.path.isdir(root) else ()

        def done(sig):
            if sig != self.sig and not self.scanning:
                log.info("Library changed on disk: rescanning")
                self.scan(quiet=True)
            self._look_for_deluge()
        run_job(Job(work), done)

    # ------------------------------------------------------------------ the Deluge (spec 12.3)
    def _deluge_present(self) -> bool:
        src = self.settings.get("deluge", "usb")
        if src == "usb":
            try:
                from sm.usb.link import deluge_port_pairs
                return bool(deluge_port_pairs())
            except Exception:  # noqa: BLE001
                return False
        return os.path.isdir(os.path.join(src, dl.TOP))

    def _look_for_deluge(self):
        """Read the Deluge the first time it is seen this session; after that only when asked."""
        if self.deluge_seen or self.reading:
            return
        if self._deluge_present():
            self.deluge_seen = True
            self.read_deluge(quiet=True)

    def read_deluge(self, quiet=False):
        if self.reading:
            return
        self.reading = True
        src = self.settings.get("deluge", "usb")
        self.read_act.setEnabled(False)
        self.statusBar().showMessage("Reading the Deluge…")
        cache = {(f["path"], f["size"], f["mtime"]): f["data"] for f in self.dfiles if f.get("data")}

        def work(progress):
            return dl.read(src, progress, cache)

        def done(res):
            files, how = res
            self.reading = False
            self.read_act.setEnabled(True)
            self._deluge_read(files, how)
            self.statusBar().showMessage(f"Read {len(files)} pattern files from the Deluge ({how}).")

        def failed(msg):
            self.reading = False
            self.read_act.setEnabled(True)
            self.statusBar().showMessage("The Deluge couldn't be read.")
            if not quiet:
                QMessageBox.warning(self, APP_NAME, "The Deluge couldn't be read.\n\n" + msg.split(": ", 1)[-1]
                                    + "\n\nSettings › Read the Deluge from chooses USB or the card in the reader.")
        run_job(Job(work, wants_progress=True), done, failed,
                lambda i, n, s: self.statusBar().showMessage(f"Reading the Deluge: {s} ({i + 1} of {n})…"))

    def _rematch(self):
        if not self.lib:
            return
        self.dmatch = dl.match(self.dfiles, self.lib)
        self.dstates = dl.states_by_pattern(self.dfiles, self.lib)
        self.dstds = dl.standards_by_pattern(self.dfiles, self.lib)   # 1.22: which standards each one is there in

    def deluge_files_for(self, p) -> list[tuple]:
        """-> [(file, standard)] — every file on the Deluge holding this pattern, in each standard it has been
        sent in. 1.22: a pattern can be on the card more than once (in two standards, one per machine),
        and matching on p.hash alone found only the one written in the pattern's own rows — so the others were
        invisible here, and a pattern sent only in GM1 read as "Not on the Deluge"."""
        hashes = m.all_translated_hashes(p)
        out = [(f, hashes[f["hash"]]) for f in self.dfiles if f.get("hash") in hashes]
        return sorted(out, key=lambda fs: (bool(fs[1] and fs[1] != p.kit_layout), fs[0]["path"]))

    # ------------------------------------------------------------------ the left pane (spec 6.1)
    def _head(self, text):
        return style.tree_head(self.tree, text)

    def _fill_tree(self, keep=False):
        prev = self.tree.currentItem().data(0, Qt.UserRole) if keep and self.tree.currentItem() else None
        self.tree.blockSignals(True)
        self.tree.clear()
        lib = self.lib
        h = self._head("LIBRARY")
        h.setData(0, Qt.UserRole, ("libraryroot",))     # 1.55: so it can be right-clicked
        genres = lib.genres()
        for genre, parts in genres.items():
            n = sum(len(v) for v in parts.values())
            g = QTreeWidgetItem(h, [f"{genre}  ({n})"])
            g.setData(0, Qt.UserRole, ("genre", genre))
            for part, ps in parts.items():
                QTreeWidgetItem(g, [f"{PART_NAMES.get(part, part.title())}  ({len(ps)})"]).setData(
                    0, Qt.UserRole, ("gp", genre, part))
        if not genres:
            QTreeWidgetItem(h, ["No patterns yet"]).setFlags(Qt.NoItemFlags)
        h = self._head("SOURCES")
        ai = QTreeWidgetItem(h, [f"AI  ({len(lib.claude)})"])         # 1.10: one heading, a child per AI (spec 19.2)
        ai.setData(0, Qt.UserRole, ("source", "claude"))
        QTreeWidgetItem(ai, [f"Claude  ({len(lib.claude)})"]).setData(0, Qt.UserRole, ("source", "claude"))
        ai.setExpanded(True)
        for name, n in (("Imported", sum(p.source == "imported" for p in lib.imports)),
                        ("User", sum(p.source == "user" for p in lib.imports))):
            QTreeWidgetItem(h, [f"{name}  ({n})"]).setData(0, Qt.UserRole, ("source", name.lower()))
        sg = QTreeWidgetItem(h, [f"Songs  ({len(lib.copies)})"])
        sg.setData(0, Qt.UserRole, ("source", "song"))
        for sid in sorted({p.song for p in lib.copies}):
            folder = os.path.basename(lib.song_folders.get(sid, "")) or sid
            QTreeWidgetItem(sg, [f"{folder}  ({len(lib.copies_of(sid))})"]).setData(0, Qt.UserRole, ("song", sid))
        if lib.problems:
            QTreeWidgetItem(h, [f"Problems  ({len(lib.problems)})"]).setData(0, Qt.UserRole, ("problems",))
        h = self._head("TARGETS")
        d = QTreeWidgetItem(h, ["DELUGE"])
        d.setData(0, Qt.UserRole, ("deluge", ""))
        for label, sub in (("Kit patterns", "PATTERNS/RHYTHMIC/KIT/"),
                           ("Drum-row patterns", "PATTERNS/RHYTHMIC/DRUM/"),
                           ("Melodic patterns", "PATTERNS/MELODIC/")):
            n = sum(1 for f in self.dfiles if f["path"].upper().startswith(sub.upper()))
            if n:
                QTreeWidgetItem(d, [f"{label}  ({n})"]).setData(0, Qt.UserRole, ("deluge", sub))
        if not self.dinfo.get("when"):
            d.setText(0, "DELUGE  (not read yet)")
        h = self._head("SMART LISTS")
        counts = self._song_counts()
        for name, key in (("In a song", "insong"), ("In no song", "innosong"), ("Song copies", "songcopy")):
            QTreeWidgetItem(h, [f"{name}  ({counts[key]})"]).setData(0, Qt.UserRole, ("smart", name, key, True))
        if lib.unassigned():
            QTreeWidgetItem(h, [f"Needs genre and part  ({len(lib.unassigned())})"]).setData(
                0, Qt.UserRole, ("smart", "Needs genre and part", "needsid", True))
        def n_of(q):                               # 1.2: every smart list shows its count
            try:
                return len(srch.run(lib, self.db, self.dstates, q, self._mtimes(), self.songs_of, self.dstds, self._sending()))
            except Exception:  # noqa: BLE001
                return None
        for name, q in srch.BUILTIN:
            QTreeWidgetItem(h, [style.counted(name, n_of(q))]).setData(0, Qt.UserRole, ("smart", name, q, True))
        for name, q in self.db.smart_lists():
            QTreeWidgetItem(h, [style.counted(name, n_of(q))]).setData(0, Qt.UserRole, ("smart", name, q, False))
        self.tree.expandAll()
        self.tree.blockSignals(False)
        target = self._find_item(prev) if prev else None
        if target is None and not prev and genres:
            g = next(iter(genres))
            target = self._find_item(("gp", g, next(iter(genres[g]))))
        if target is not None:
            self.tree.setCurrentItem(target)
        elif not lib.patterns():
            self._show_welcome()

    def _song_counts(self) -> dict:
        lib = self.lib
        used = set()
        if self.hooks:
            for p in lib.claude + lib.imports:
                if p.pid and self.hooks.songs_using(p.pid):
                    used.add(p.pid)
        own = [p for p in lib.claude + lib.imports if p.pid]
        return {"insong": len(used), "innosong": len(own) - len(used), "songcopy": len(lib.copies)}

    def _find_item(self, data):
        def walk(it):
            if it.data(0, Qt.UserRole) == data:
                return it
            for i in range(it.childCount()):
                r = walk(it.child(i))
                if r:
                    return r
            return None
        for i in range(self.tree.topLevelItemCount()):
            r = walk(self.tree.topLevelItem(i))
            if r:
                return r
        return None

    def _tree_select(self, item, _prev=None):
        self.flush_edits()
        if item is None:
            return
        d = item.data(0, Qt.UserRole)
        if not d:
            return
        self.view = d
        self._refresh_view()

    def _refresh_view(self):
        d = self.view
        if not d or not self.lib:
            return
        kind = d[0]
        lib = self.lib
        if kind == "gp":
            ps = lib.genres().get(d[1], {}).get(d[2], [])
            self._list_patterns(ps, f"{d[1]} › {PART_NAMES.get(d[2], d[2].title())}", "")
        elif kind == "genre":
            ps = [p for v in lib.genres().get(d[1], {}).values() for p in v]
            self._list_patterns(ps, d[1], "Every part")
        elif kind == "source":
            ps = [p for p in lib.patterns() if p.source == d[1]]
            hint = {"claude": "Every pattern Claude wrote",
                    "imported": "Deluge pattern files and MIDI files in Studio › Patterns › Imported",
                    "user": "Your own patterns, kept on the PC from the Deluge",
                    "song": "Song copies, in Studio › Patterns › Songs"}[d[1]]
            self._list_patterns(ps, "Songs" if d[1] == "song" else d[1].title(), hint)
        elif kind == "song":
            ps = lib.copies_of(d[1])
            label = self.hooks.song_label(d[1]) if self.hooks else d[1]
            self._list_patterns(ps, label or d[1], "The song's own copies")
            if self.hooks:
                self._song_line(f'Song: <a href="open:{d[1]}">{label or d[1]}</a>')
        elif kind == "problems":
            self._list_problems()
        elif kind == "deluge":
            self._list_deluge(d[1])
        elif kind == "smart":
            self._list_patterns(srch.run(lib, self.db, self.dstates, d[2], self._mtimes(), self.songs_of, self.dstds,
                                          self._sending()), d[1],
                                f"Smart list: {d[2]}")

    def _mtimes(self):
        out = {}
        for p in self.lib.imports:
            try:
                out[p.path] = os.path.getmtime(p.path)
            except OSError:
                pass
        return out

    def _show_welcome(self):
        self.head.setText("No patterns yet")
        self._song_line("")
        self.sub.setText(self.settings["library_root"])
        self.welcome.setText(
            "<b>The library has no patterns yet.</b><br><br>Ask Claude for some in the Music Studio chat — "
            "<b>Request patterns…</b> on the toolbar writes the request for you. Claude saves each pattern into "
            f"<code>{os.path.join(self.settings['library_root'], L.CLAUDE)}</code> › genre › part, and it appears "
            "here within seconds.")
        self.stack.setCurrentWidget(self.welcome)
        self.steps.set_pattern(None)
        self._clear_inspector()

    def show_pattern_id(self, pid: str) -> bool:
        """Open one pattern by ID (a song card's link, a 'from' link). -> False when the library hasn't it."""
        p = self.lib.find(pid) if self.lib else None
        if p is None:
            return False
        self.view = ("one", pid)
        self.tree.blockSignals(True); self.tree.setCurrentItem(None); self.tree.blockSignals(False)
        same = [x for x in self.lib.patterns() if x.pid and x.genre == p.genre and x.part == p.part
                and x.source == p.source] if p.source != "song" else self.lib.copies_of(p.song)
        title = (f"{p.genre_title} › {PART_NAMES.get(p.part, p.part.title())}" if p.source == "claude"
                 else (self.hooks.song_label(p.song) if self.hooks and p.source == "song" else p.source.title()))
        self._list_patterns(same or [p], title, "")
        for r in range(self.table.rowCount()):
            dd = self._row_data(r)
            if dd and dd[0] == "pattern" and dd[1] is p:
                self.table.setCurrentCell(r, 0)
                self._row_select(r)
                break
        return True

    # ------------------------------------------------------------------ list views
    def _list_patterns(self, ps, title, hint):
        self.head.setText(title)
        self._song_line("")
        n = style.plural(len(ps), "pattern")
        self.sub.setText(f"{hint} · {n}" if hint else n)
        meta = self.db.all_meta()
        cols = ["Pattern", "Part", "Genre", "Bars", "Key", "BPM", "Style", "Deluge", "Rating", "Tags"]
        self._table(cols)
        for p in ps:
            mt = meta.get(p.pid, {})
            st = self.dstates.get(p.pid)
            vals = [p.label if p.pid else f"{p.name}  (needs genre and part)",
                    PART_NAMES.get(p.part, p.kind.title()), p.genre_title, str(p.bars), p.key_text, p.bpm_text,
                    ", ".join(p.style), self._deluge_cell(p, st),
                    stars(mt.get("rating", 0)) if mt.get("rating") else "", ", ".join(mt.get("tags", []))]
            r = self._add_row(vals, ("pattern", p))
            if st:
                self.table.item(r, 7).setForeground(GREEN() if st == "current" else AMBER())
        self._end_table()

    def _show_plays_on(self, p):
        """1.23: which standards this pattern's voices all place in, worked out from the registry as it stands —
        so it is current even after you edit a standard on the card. The `standards` field in the file is
        Claude's claim, checked when the pattern was saved; this is the answer."""
        if p.kind not in ("kit", "drum"):
            self.plays_on.setText("Melodic — a standard maps drums, so this plays anywhere.")
            return
        good, lost = m.fits(p)
        own = p.kit_layout
        parts = [f"<b>{own}</b>, its own"] + [f"<b>{n}</b>" for n in good]
        out = "Every voice places in " + ", ".join(parts) + "."
        for name, gone in lost.items():
            words = ", ".join(S.VOICE_LABELS.get(v, v).lower() for v in gone)
            out += f"<br><span style='color:{AMBER().name()}'>{name}</span> would leave out {words}."
        self.plays_on.setText(out)

    def _sending(self) -> list:
        """1.23: the standards a send would write, as ticked on the mapping card. Search uses it to tell a
        pattern that is fully on the card from one that is missing the file another machine plays."""
        from sm.patterns.ui import mapping
        return mapping.chosen_standards()

    def _deluge_cell(self, p, st) -> str:
        """1.22: "● up to date" for one file, "● up to date · DRUMS-3, MPC" when the pattern is on the card in
        more than one standard — otherwise two files look exactly like one."""
        text = {"current": "● up to date", "old": "● older"}.get(st, "")
        names = self.dstds.get(p.pid, [])
        return f"{text} · {', '.join(names)}" if text and len(names) > 1 else text

    def _list_deluge(self, sub):
        self.head.setText("DELUGE" + (f" › {sub.rstrip('/')}" if sub else ""))
        self._song_line("")
        when = self.dinfo.get("when")
        self.sub.setText(f"As read {dl.when_text(when)} ({self.dinfo.get('how', '')})"
                         if when else "Not read yet — press Read Deluge")
        self._table(["File", "Kind", "Pattern", "State"])
        for f in self.dfiles:
            if sub and not f["path"].upper().startswith(sub.upper()):
                continue
            st, obj = self.dmatch.get(f["path"], ("problem", None))
            # 1.22: name the standard when the file isn't in the pattern's own, so the MPC's copy is obvious here
            std = (self.lib.translated_index().get(f.get("hash")) or (None, ""))[1] if obj is not None else ""
            inz = f" in {std}" if obj is not None and std and std != obj.kit_layout else ""
            if st == "current":
                what = obj.label + inz
            elif st == "old" and obj is not None:
                what = f"{obj.label}{inz} (older revision)"
            elif st == "kept":
                what = obj.label + inz
            else:
                what = f.get("problem") or "—"
            r = self._add_row([f["path"].split("PATTERNS/", 1)[-1], f.get("kind", "").title(), what,
                               STATE_TEXT.get(st, st)], ("dfile", f))
            if st in ("current", "old"):
                self.table.item(r, 3).setForeground(GREEN() if st == "current" else AMBER())
        self._end_table()

    def _list_problems(self):
        self.head.setText("Problems")
        self._song_line("")
        self.sub.setText("Files in the library that couldn't be used, and why")
        self._table(["File", "Source", "Reason"])
        for pr in self.lib.problems:
            self._add_row([pr.path, pr.source, pr.reason], ("problem", pr))
        self._end_table()

    def _table(self, cols):
        self.table.setSortingEnabled(False)
        self.table.blockSignals(True)
        self.table.clear()
        self.table.setRowCount(0)
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.itemDelegate().stars = cols.index("Rating") if "Rating" in cols else None
        self.stack.setCurrentWidget(self.table)

    def _add_row(self, vals, data) -> int:
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c, v in enumerate(vals):
            it = QTableWidgetItem(v)
            if c == 0:
                it.setData(Qt.UserRole, data)
            self.table.setItem(r, c, it)
        return r

    def _end_table(self):
        hh = self.table.horizontalHeader()
        self.table.resizeColumnsToContents()            # sized to what they hold, then yours to drag
        hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setStretchLastSection(True)
        self.table.blockSignals(False)
        self.table.setSortingEnabled(True)
        if self.table.rowCount():
            self.table.setCurrentCell(0, 0)
            self._row_select(0)
        else:
            self.steps.set_pattern(None)
            self._clear_inspector()

    def _row_data(self, r):
        it = self.table.item(r, 0)
        return it.data(Qt.UserRole) if it else None

    def _row_select(self, r):
        d = self._row_data(r)
        if not d:
            return
        if d[0] == "pattern":
            self._show_pattern(d[1])
        elif d[0] == "dfile":
            self._show_dfile(d[1])
        elif d[0] == "problem":
            self.steps.set_pattern(None)
            self._clear_inspector()
            self.i_title.setText(os.path.basename(d[1].path))
            self.i_sub.setText(d[1].reason)

    # ------------------------------------------------------------------ inspector
    def _clear_inspector(self):
        self.current = None
        self.current_file = None
        self.i_title.setText("Select a pattern")
        self.i_sub.setText("")
        for lb in self.f.values():
            lb.setText("")
        self.rating.setEnabled(False); self.tags.setEnabled(False); self.notes.setEnabled(False)
        self.tags.setText(""); self.notes.setText(""); self.rating.set(0)
        self.verdict_box.setVisible(False)
        self.on_deluge.setText("")
        self.plays_on.setText("")
        self.used_in.setText("")
        self.keep_btn.hide()
        self.open_btn.hide()
        self.copy_btn.hide()
        self.assign_btn.hide()

    def _show_counts(self, p):
        dp = p.depth()
        for k, key in (("Notes", "notes"), ("Accents", "accents"), ("Ghosts", "ghosts"), ("Iterance", "iterance"),
                       ("Fill", "fill"), ("Not fill", "notfill"), ("Nudged", "nudged")):
            self.f[k].setText(str(dp[key]))
        self.f["Comment"].setText(p.comment)

    def _show_pattern(self, p):
        self.flush_edits()
        if p is None:
            self.steps.set_pattern(None)
            self._clear_inspector()
            return
        self.current, self.current_file = p, None
        self.steps.set_pattern(p)
        self.i_title.setText(p.label if p.pid else p.name)
        bits = [PART_NAMES.get(p.part, p.source.title()), f"{p.bars}-bar pattern"]
        if p.genre:
            bits.insert(0, p.genre_title)
        if p.kind == "kit":
            bits.append(p.kit_layout)
        elif p.kind == "melodic":
            bits.append(p.key_text or "any key")
            bits.append(f"bottom row {m.note_name(p.root)}")
        if p.bpm:
            bits.append(f"{p.bpm_text} BPM")
        if p.style:
            bits.append(", ".join(p.style))
        self.i_sub.setText(" · ".join(bits))
        self._show_plays_on(p)
        self._show_counts(p)
        mt = self.db.meta(p.pid) if p.pid else {"rating": 0, "tags": [], "notes": ""}
        on = bool(p.pid)
        self.rating.setEnabled(on); self.tags.setEnabled(on); self.notes.setEnabled(on)
        self.rating.set(mt["rating"])
        self.tags.setText(", ".join(mt["tags"]))
        self.notes.setText(mt["notes"])
        self._show_verdict(p)
        links = []
        if p.source == "song":
            label = self.hooks.song_label(p.song) if self.hooks else p.song
            links.append(f'Song copy for <a href="open:{p.song}">{label or p.song}</a>')
            if p.origin:
                links.append(f'from <a href="pattern:{p.origin}">{p.origin}</a>')
            self._song_line(" · ".join(links))
        if self.hooks and p.pid:
            used = self.hooks.songs_using(p.pid)
            self.used_in.setText(", ".join(f'<a href="open:{sid}">{label}</a>' for sid, label in used) or "no song")
        else:
            self.used_in.setText("")
        files = self.deluge_files_for(p)
        st = self.dstates.get(p.pid)
        if files:
            # 1.22: one line per file, each saying which standard it is written in, because the same pattern can
            # be on the card for more than one machine.
            rows = []
            for f, std in files:
                where = std if std and std != p.kit_layout else f"{p.kit_layout}, its own"
                rows.append(f"<span style='color:{GREEN().name()}'>{breakable(f['path'])}</span>"
                            f"<br><span style='color:{MUTED().name()}'>in {where}</span>")
            self.on_deluge.setText("<br>".join(rows) + "<br>matches"
                                   + (f" revision {p.revision}" if p.revision else " this pattern")
                                   + f"<br>read {dl.when_text(self.dinfo.get('when', 0))} over {self.dinfo.get('how', '')}")
        elif st == "old":
            self.on_deluge.setText(f"<span style='color:{AMBER().name()}'>An older revision is on the Deluge.</span> "
                                   "<b>Send to Deluge</b> replaces it.")
        elif self.dinfo.get("when"):
            self.on_deluge.setText("Not on the Deluge. <b>Send to Deluge</b> copies it.")
        else:
            self.on_deluge.setText("The Deluge hasn't been read yet.")
        if p.kind == "melodic":
            self.statusBar().showMessage(f"{p.label}: load on the Deluge with LOAD + SCALE + press ◄►, with "
                                         f"{m.note_name(p.root)} on the bottom row.")
        else:
            self.statusBar().showMessage(f"{p.label}: load into a {p.kit_layout} kit with AFFECT ENTIRE on, "
                                         "LOAD + SCALE + press ◄►.")
        self.keep_btn.hide()
        self.copy_btn.setVisible(bool(p.pid) and self.hooks is not None)
        self.assign_btn.setVisible(p.source in ("imported", "user"))
        self.open_btn.setVisible(bool(p.path))

    def _show_dfile(self, f):
        self.current_file = f
        self.current = None
        st, obj = self.dmatch.get(f["path"], ("problem", None))
        if obj is not None and st in ("current", "kept"):
            self._show_pattern(obj)
            self.current_file = f
            return
        try:
            p = m.read_deluge(f["data"], os.path.splitext(os.path.basename(f["path"]))[0], f.get("kind", ""))
        except m.PatternFileError as e:
            self.steps.set_pattern(None)
            self._clear_inspector()
            self.i_title.setText(os.path.basename(f["path"]))
            self.i_sub.setText(f"Won't read: {e}")
            return
        self.steps.set_pattern(p)
        self._clear_inspector()
        self.current_file = f
        self.i_title.setText(p.name)
        self.i_sub.setText(f"{f.get('kind', '').title()} · {p.bars} bar{'s' if p.bars != 1 else ''}"
                           + (f" · bottom row {m.note_name(p.root)}" if p.kind == "melodic" else ""))
        self._show_counts(p)
        if st == "old" and obj is not None:
            self.on_deluge.setText(f"{breakable(f['path'])}<br><span style='color:{AMBER().name()}'>An older revision of "
                                   f"{obj.label}.</span>")
        else:
            self.on_deluge.setText(f"{breakable(f['path'])}<br>Matches nothing in the library: one of your own.")
            self.keep_btn.show()

    def _show_file(self):
        p = self.current
        if p and p.path:
            open_folder(os.path.dirname(p.path))

    # ------------------------------------------------------------------ ratings, tags, notes (spec 6.4)
    def _rating_changed(self, i):
        if self.current is not None:
            if not self.current.pid:
                return
            self.db.set_meta(self.current.pid, rating=i)
            self._write_feedback(self.current)
            self.statusBar().showMessage(f"{self.current.label}: {stars(i) if i else 'not rated'}")

    def _rate_key(self, k):
        if self.current is None or self.tags.hasFocus() or self.notes.hasFocus() or self.search.hasFocus():
            return
        self.rating.set(k)
        self._rating_changed(k)

    # Tags and notes are saved as you type (0.2.1): each edit is remembered against the pattern or set it was made
    # on, and written a moment later, when another pattern is chosen, or when the window closes. 0.2.0 saved only on
    # Enter or leaving the box, so a note typed just before closing the app was lost.
    def _cur_key(self):
        return self.current.pid if self.current is not None and self.current.pid else None

    def _cur_set(self):
        return self.current

    def _edited(self, field, key, text, pattern):
        if not key:
            return
        self._pending[(field, key)] = (text, pattern)
        self._save_timer.start(800)

    def flush_edits(self):
        pending, self._pending = self._pending, {}
        touched = {}
        for (field, key), (text, pattern) in pending.items():
            if field == "tags":
                self.db.set_meta(key, tags=text.split(","))
            else:
                self.db.set_meta(key, notes=text)
            if pattern is not None:
                # 1.53: the song is part of the key — a song pattern has no genre or part, so two songs'
                # patterns edited together would collapse onto one entry and only one file would be written.
                touched[(pattern.source, pattern.song, pattern.genre, pattern.part)] = pattern
        for p in touched.values():
            self._write_feedback(p)

    def _tags_done(self):
        self.flush_edits()
        if self.current is not None:
            self.tags.setText(", ".join(self.db.meta(self.current.pid)["tags"]))

    def _write_feedback(self, p):
        """feedback.json for Claude: a song pattern's goes in its song's folder (1.53), a library pattern's in
        its genre-and-part folder (spec 11.4)."""
        if not self.lib or p is None:
            return
        if p.source == "song":
            self._write_song_feedback(p.song)
            return
        if p.source != "claude" or not p.genre or not p.part:
            return
        try:
            L.write_feedback(self.lib, self.db, p.genre, p.part)
        except OSError as e:
            self.statusBar().showMessage(f"Couldn't write feedback.json: {e}")

    # ------------------------------------------------------------------ the keep-or-delete cycle (1.53)
    # Nigel, 12 Dec 2026: *request a pattern for a song, save it to the deluge, try it out, then either keep it
    # or delete it*, and *give feedback such as: too busy, not enough percussion*. He judges it on the
    # instrument, not here (*No not listen in the app, i would first copy it to the deluge to audition*), so
    # the app's part is to take the verdict and his words and put them where the next request will read them.
    def _show_verdict(self, p):
        on = p.source == "song" and bool(p.pid)
        self.verdict_box.setVisible(on)
        if not on:
            return
        vd = self.db.verdict(p.pid)
        st = self.dstates.get(p.pid)
        if vd["verdict"] == "kept":
            txt = f"<b>Kept</b>{' — ' + vd['why'] if vd['why'] else ''}"
            if vd["decided"]:
                txt += f" <span style='color:{MUTED().name()}'>({vd['decided']})</span>"
        elif vd["verdict"] == "gone":
            txt = f"<b>Deleted</b>{' — ' + vd['why'] if vd['why'] else ''}"
        elif st == "current":
            txt = "On the Deluge and not judged yet."
        elif st == "old":
            txt = "An older revision is on the Deluge. Send this one, then judge it."
        else:
            txt = "Send it to the Deluge first, then say whether it stays."
        self.verdict_lbl.setText(txt)
        self.keep_this.setEnabled(vd["verdict"] != "kept")
        self.drop_this.setEnabled(True)
        self.undecide.setVisible(bool(vd["verdict"]))

    def _keep_this(self):
        """Keeping is one click: the reason is whatever is already in Your notes, because a pattern that works
        rarely needs explaining and asking for a sentence would make the quick half of the cycle the slow one."""
        p = self.current
        if p is None or p.source != "song" or not p.pid:
            return
        self.flush_edits()
        why = self.notes.text().strip()
        self.db.set_verdict(p.pid, p.song, "kept", why)
        self._write_song_feedback(p.song)
        self._show_verdict(p)
        self.statusBar().showMessage(f"{p.label}: kept." + (f" {why}" if why else ""))
        self._refresh_view()

    def _drop_this(self):
        """Deleting asks for the reason, because that reason is the whole point of the cycle — and it is
        recorded BEFORE the file moves. Once the delete has run the pattern is out of lib.copies and a
        feedback write built from the live patterns would have nothing to write it against."""
        p = self.current
        if p is None or p.source != "song" or not p.pid:
            return
        self.flush_edits()
        why, ok = QInputDialog.getText(self, "Delete it", f"Why is {p.label} no good?\n"
                                       "This stays in the song's feedback.json, so the next request knows.",
                                       text=self.notes.text().strip())
        if not ok:
            return
        # The verdict goes down before anything moves — `_delete_patterns` then writes the record with
        # `going`, because the file is still on the disk at that point and the entry has to land under
        # "gone" straight away: that is the line the next request reads.
        self.db.set_verdict(p.pid, p.song, "gone", why)
        if not self._delete_patterns([p]):
            self._show_verdict(p)

    def _undecide(self):
        p = self.current
        if p is None or not p.pid:
            return
        self.db.set_verdict(p.pid, p.song, "")
        self._write_song_feedback(p.song)
        self._show_verdict(p)
        self._refresh_view()

    def _song_feedback(self, song: str) -> dict:
        """1.53: the song's feedback.json for the request to read out."""
        if not self.lib or not song:
            return {}
        label = (self.hooks.song_label(song) if self.hooks else "") or song
        return L.read_song_feedback(L.song_feedback_path(self.lib.root, song, label))

    def _write_song_feedback(self, song: str, going=()):
        """The song's own feedback.json (1.53). 1.51 asked Claude to read this file and nothing wrote one."""
        if not self.lib or not song:
            return
        label = self.hooks.song_label(song) if self.hooks else ""
        try:
            L.write_song_feedback(self.lib, self.db, song, label or song, going=going)
        except OSError as e:
            self.statusBar().showMessage(f"Couldn't write the song's feedback.json: {e}")

    def closeEvent(self, ev):
        self.shutdown()
        super().closeEvent(ev)

    # ------------------------------------------------------------------ Keep on PC (spec 6.5)
    def _keep(self):
        f = self.current_file
        if not f:
            return
        try:
            p = m.read_deluge(f["data"], L._name(os.path.basename(f["path"])), f.get("kind", ""))
        except m.PatternFileError as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't read it: {e}")
            return
        p.source = "user"
        folder = os.path.basename(os.path.dirname(f["path"]))
        p.part = m.guess_part(p.name, folder, p.kind)
        p.genre = (m.GENRE_OF_CODE.get(folder[:2], "") if folder[:2].isupper() else "") or \
            next((g for g in m.CODE_OF_GENRE if g in folder.lower()), "")
        d = AssignDialog(self, [p], "Keep on PC")
        if not d.exec() or not d.result_value:
            return
        _p, genre, part = d.result_value[0]
        try:
            path = L.keep_on_pc(self.settings["library_root"], self.db, f["data"],
                                os.path.basename(f["path"]), f.get("kind", ""), genre, part)
        except (OSError, m.PatternFileError) as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't keep it on the PC: {e}")
            return
        self.statusBar().showMessage(f"Kept as {os.path.basename(path)} in User.")
        self.scan(quiet=True, then=lambda: self._refresh_view())

    # ------------------------------------------------------------------ genre and part, song copies (spec 11.3, 11.5)
    def assign(self, patterns, title="Genre and part") -> bool:
        ps = [p for p in patterns if p is not None and p.source in ("imported", "user")]
        if not ps:
            return False
        d = AssignDialog(self, ps, title)
        if not d.exec() or not d.result_value:
            return False
        n = L.give_ids(self.lib, self.db, d.result_value)
        self.statusBar().showMessage(f"{n} pattern{'s' if n != 1 else ''} given an ID.")
        self.scan(quiet=True, then=lambda: self._refresh_view())
        return True

    def make_song_copy(self, p=None, song: str = "") -> str:
        """Make a song copy… (spec 11.5): pick the song, write the copy, put it on the song's card. -> its ID."""
        p = p or self.current
        if p is None or not p.pid or not self.hooks:
            return ""
        if not song:
            from sm.ui.song_copy import pick_song
            song = pick_song(self, self.hooks.songs(), self.hooks.current_song(), p.label)
        if not song:
            return ""
        try:
            path = L.make_song_copy(self.settings["library_root"], p, song, self.hooks.song_label(song))
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't make the song copy: {e}")
            return ""
        pid = os.path.splitext(os.path.basename(path))[0]
        self.hooks.add_to_song(song, pid, p.pid)
        self.statusBar().showMessage(f"Made {pid}, from {p.pid}, for {self.hooks.song_label(song)}.")
        self.scan(quiet=True, then=lambda: self.show_pattern_id(pid))
        return pid

    def retire_copy(self, p):
        if p is None or p.source != "song":
            return
        if QMessageBox.question(self, APP_NAME, f"Retire {p.label}? It moves to the song folder's Archive and leaves "
                                                "the song's card.") != QMessageBox.Yes:
            return
        try:
            L.retire_copy(p)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't move it: {e}")
            return
        if self.hooks:
            self.hooks.remove_from_song(p.song, p.pid)
        self.scan(quiet=True, then=lambda: self._refresh_view())

    # ------------------------------------------------------------------ search and smart lists (spec 6.6)
    def _do_search(self):
        q = self.search.text().strip()
        if not q or not self.lib:
            return
        self.view = ("search", q)
        self.tree.blockSignals(True); self.tree.setCurrentItem(None); self.tree.blockSignals(False)
        self._list_patterns(srch.run(self.lib, self.db, self.dstates, q, self._mtimes(), self.songs_of, self.dstds,
                                      self._sending()), "Search", q)

    def _save_smart(self):
        q = self.search.text().strip()
        if not q:
            QMessageBox.information(self, APP_NAME, "Type a search first, then save it as a smart list.")
            return
        name, ok = QInputDialog.getText(self, "Save as smart list", "Name:", text=q)
        if ok and name.strip():
            self.db.save_smart(name.strip(), q)
            self._fill_tree(keep=True)
            it = self._find_item(("smart", name.strip(), q, False))
            if it:
                self.tree.setCurrentItem(it)

    def _search_help(self):
        QMessageBox.information(self, "Search filters", srch.__doc__.split("\n", 2)[2])

    # ------------------------------------------------------------------ menus
    def _tree_menu(self, pos):
        it = self.tree.itemAt(pos)
        d = it.data(0, Qt.UserRole) if it else None
        menu = QMenu(self)
        root = self.settings["library_root"]
        if d and d[0] == "smart" and not d[3]:
            menu.addAction("Delete this smart list", lambda: (self.db.delete_smart(d[1]), self._fill_tree()))
        if d and d[0] == "gp":
            ps = self.lib.genres().get(d[1], {}).get(d[2], [])
            folder = os.path.join(root, L.CLAUDE, d[1], PART_NAMES.get(d[2], d[2].title()))
            menu.addAction("Request more like these…", lambda: self._request(genre=d[1], part=PART_NAMES.get(d[2])))
            menu.addAction(f"Send these {len(ps)} to the Deluge…", lambda: self.send_patterns(ps, f"{d[1]} {d[2]}"))
            menu.addAction("Open the folder", lambda: open_folder(folder))
        if d and d[0] == "libraryroot" and self.lib and self.lib.claude:
            n = len(self.lib.claude)
            menu.addAction(f"Move these {n} into songs…", self.move_library_into_songs)   # 1.55
        if d and d[0] == "source":
            sub = "Songs" if d[1] == "song" else d[1].title()
            menu.addAction("Open the folder", lambda: open_folder(os.path.join(root, sub)))
        if d and d[0] == "song":
            ps = self.lib.copies_of(d[1])
            menu.addAction("Send the song's copies to the Deluge…", lambda: self.send_patterns(ps, d[1]))
            secs = self._sections_of(d[1])
            if secs:                                              # 1.61
                sub = menu.addMenu("Remove a section")
                for sec in secs:
                    sub.addAction(f"{sec}…", lambda sec=sec: self.remove_section(d[1], sec))
            if self.hooks:
                menu.addAction("Open the song card", lambda: self.hooks.open_song(d[1]))
        if d and d[0] == "deluge":
            menu.addAction("Read the Deluge again", lambda: self.hooks.read_all() if self.hooks else self.read_deluge())
            menu.addAction("Changed on the Deluge…", lambda: self.offer_takeback(quiet=False))   # 1.56
        if not menu.isEmpty():
            menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _table_menu(self, pos):
        r = self.table.rowAt(pos.y())
        d = self._row_data(r) if r >= 0 else None
        menu = QMenu(self)
        if d and d[0] == "dfile" and self.dmatch.get(d[1]["path"], ("",))[0] == "yours":
            menu.addAction("Keep on PC…", self._keep)
        if d and d[0] == "pattern":
            p = d[1]
            sel = self._selected_list_patterns()
            menu.addAction(f"Send {len(sel)} pattern{'s' if len(sel) != 1 else ''} to the Deluge…",
                           lambda: self.send_patterns(sel, f"{len(sel)} patterns"))
            if p.pid and self.hooks:
                menu.addAction("Make a song copy…", lambda: self.make_song_copy(p))
            if p.source in ("imported", "user"):
                menu.addAction("Set genre and part…", lambda: self.assign(sel))
            if p.source == "claude":
                menu.addAction("Replace with Claude…", lambda: self._request(revise=p.pid))
            if p.source == "song":
                if p.origin:
                    menu.addAction(f"Show {p.origin}, the pattern it came from", lambda: self.show_pattern_id(p.origin))
                menu.addAction("Replace with Claude…", lambda: self._request(revise=p.pid))
                menu.addSeparator()
                menu.addAction("Keep it", lambda: (self._show_pattern(p), self._keep_this()))
                menu.addAction("Delete it…", lambda: (self._show_pattern(p), self._drop_this()))
                menu.addSeparator()
                menu.addAction("Retire", lambda: self.retire_copy(p))
                sec = L.plain_section(L.section_of(p.pid, p.song) or p.section or "")
                if sec and sec[:1].isupper():                     # 1.61
                    menu.addAction(f"Remove the {sec} section…", lambda: self.remove_section(p.song, sec))
            keep = [x for x in sel if x.path]              # 1.30: your own patterns, whatever the source
            if keep:
                menu.addSeparator()
                menu.addAction(f"Delete {len(keep)} from the library…" if len(keep) > 1
                               else "Delete from the library…", lambda: self._delete_patterns(keep))
        if not menu.isEmpty():
            menu.exec(self.table.viewport().mapToGlobal(pos))

    def _delete_patterns(self, patterns):
        """Delete patterns from the library (1.30). The ratings, tags and notes stay in the database, keyed by
        pattern ID and content hash, so an Undo — or reading the same pattern in again later — gets them back.

        1.53: a song pattern leaves a "gone" record behind whichever way it is deleted. `_drop_this` asks for
        the reason; this path is the right-click one, so it files whatever is already in Your notes rather
        than nothing — the record is what the next request for that song reads."""
        from sm.ui import delete_dialog as DD
        sroot = DD.studio_root(self)
        if not sroot:
            return False
        songs = {}
        for p in patterns:
            if p.source == "song" and p.pid and p.song:
                if not self.db.verdict(p.pid)["verdict"]:
                    self.db.set_verdict(p.pid, p.song, "gone", self.db.meta(p.pid)["notes"])
                songs.setdefault(p.song, []).append(p.pid)
        for song, pids in songs.items():
            self._write_song_feedback(song, going=pids)
        plan = DD.D.plan_files(sroot, "Patterns", [p.path for p in patterns], what="Patterns")
        plan.title = patterns[0].label if len(patterns) == 1 else f"{len(patterns):,} patterns"
        if DD.do_delete(self, plan):
            self.scan()
            return True
        for song, pids in songs.items():          # called off: the patterns are still there
            for pid in pids:
                self.db.set_verdict(pid, song, "")
            self._write_song_feedback(song)
        return False

    def _selected_list_patterns(self) -> list:
        out = []
        for r in sorted({i.row() for i in self.table.selectedIndexes()}):
            d = self._row_data(r)
            if d and d[0] == "pattern" and d[1] not in out:
                out.append(d[1])
        return out

    def _send_current(self):
        if not self.lib:
            return
        sel = self._selected_list_patterns() if self.stack.currentWidget() is self.table else []
        if sel:
            self.send_patterns(sel, f"{len(sel)} patterns" if len(sel) > 1 else sel[0].label)
        else:
            QMessageBox.information(self, APP_NAME, "Select the patterns to send.")

    # ------------------------------------------------------------------ dialogs
    def _mappings(self):
        """1.20: the mapping card, with the selected pattern's voices marked."""
        from sm.patterns.ui.mapping import MappingCard
        root = os.path.dirname(self.lib.root) if getattr(self.lib, "root", "") else ""
        sel = self._selected_list_patterns()
        MappingCard(self, root, sel[0] if sel else None, self.lib.patterns() if self.lib else []).exec()

    def request_for(self, want: dict, over=None):
        """Request a pattern for a clip on a song card (1.70.1): the dialog, with what the card knows filled in."""
        if self.lib is None:                    # the first use since the app started: the read is a background job, and
            if not self.scanning:               # without it the request would be for the library, not the song
                self.scan(quiet=True)
            QTimer.singleShot(100, lambda: self.request_for(want, over) if self.lib or self.scanning else None)
            return
        self._request(part=PART_NAMES.get(want["part"], ""), want=want, over=over)

    def _request(self, revise=None, genre="", part="", want=None, over=None):
        pats = sorted([p for p in (self.lib.claude + self.lib.copies if self.lib else [])], key=lambda p: p.pid)
        cur = self.current
        if not genre and not want and cur is not None and cur.genre:
            genre, part = cur.genre_title, PART_NAMES.get(cur.part, "")
        h, root = self.hooks, (os.path.dirname(self.lib.root) if getattr(self.lib, "root", "") else "")
        songs = h.songs() if h and hasattr(h, "songs") else []
        facts = h.song_facts if h and hasattr(h, "song_facts") else None
        here = h.current_song() if h and hasattr(h, "current_song") else ""
        here = (want or {}).get("song") or here
        d = RequestDialog(over or self, pats, next_ids=self.db.next_ids, genre=genre or "Psychill", part=part or "Drums",
                          revise=revise or "", songs=songs, song_facts=facts, song=here,
                          song_ids=(lambda sid, label, code, n, sec="":
                                    L.next_song_ids(self.lib.root, sid, label, code, n, sec))
                          if self.lib else None,
                          song_feedback=self._song_feedback if self.lib else None,
                          exists=(lambda sid, label, pid: L.section_exists(self.lib.root, sid, label, pid))
                          if self.lib else None,
                          deluge_edits=self._deluge_edits)
        if want:
            d.fill(want)
        d.exec()

    def _deluge_edits(self, pid: str) -> str:
        """What a Replace would write over that he did on the Deluge (1.61, Nigel: *the app should warn me*).
        Two things count: a pattern that has been TAKEN IN from the Deluge (`from_deluge`, written by the
        take-back), and a clip on the song's card that is a changed version of it not taken in yet (the
        card's "closest to" line). "" when neither."""
        p = next((x for x in (self.lib.copies if self.lib else []) if x.pid == pid), None)
        said = []
        when = (p.data or {}).get("from_deluge") if p is not None else ""
        if when:
            said.append(f"{pid} holds changes you made on the Deluge, taken in {when}")
        song = (p.song if p is not None else "") or (pid.split()[0] if pid else "")
        h = self.hooks
        cards = h.song_cards() if h and hasattr(h, "song_cards") else []
        for card in cards:
            if card.sid.upper() != song.upper():
                continue
            for x in card.patterns():
                near = x.get("near") if isinstance(x, dict) else None
                if isinstance(near, dict) and near.get("id") == pid:
                    said.append(f"the Deluge has a changed {pid} that hasn't been taken in yet")
                    break
        return "; and ".join(said)

    def remove_section(self, song: str, section: str) -> bool:
        """Take a whole section out of a song (1.61, Nigel: *I also want the ability to remove a section
        entirely*): every part's pattern for it goes to the library's trash, through the one delete path so
        History › Undo can put it back, and the song card loses its lines and the section's place in the
        arrangement. **The Deluge's clips stay** (his choice), and nothing is filed as a verdict: taking a
        section out says nothing about whether its patterns were any good."""
        from sm.ui import delete_dialog as DD
        if not self.lib:
            return False
        ps = [p for p in self.lib.copies_of(song)
              if L.plain_section(L.section_of(p.pid, song) or p.section or "") == section and p.path]
        if not ps:
            QMessageBox.information(self, APP_NAME, f"{song} has no {section} patterns.")
            return False
        sroot = DD.studio_root(self)
        if not sroot:
            return False
        plan = DD.D.plan_files(sroot, "Patterns", [p.path for p in ps], what="Patterns")
        plan.title = (f"the {section} section of {song} ({len(ps)} pattern{'' if len(ps) == 1 else 's'}; "
                      "its clips stay on the Deluge)")
        if not DD.do_delete(self, plan):
            return False
        if self.hooks and hasattr(self.hooks, "remove_section"):
            self.hooks.remove_section(song, section, [p.pid for p in ps])
        self._write_song_feedback(song)
        self.scan()
        return True

    def _sections_of(self, song: str) -> list:
        """The sections a song has patterns for, in the song's order (1.61)."""
        have = {L.plain_section(L.section_of(p.pid, song) or p.section or "") for p in self.lib.copies_of(song)}
        have.discard("")
        return [x for x in m.SECTIONS if x in have] + sorted(x for x in have if x not in m.SECTIONS)
