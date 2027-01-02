"""The Studio Manager window (spec 2.2, section 6): section rail, left pane, the card or a list in the middle, the
inspector on the right. No file logic here: it calls sm.studio, sm.deluge, sm.sheet."""
from __future__ import annotations

import json
import logging
import os
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu,
                               QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton, QSplitter, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget, QDialog, QDialogButtonBox)

from sm import instruments as _instruments
from sm import APP_NAME, REPO, SETUP_PREFIX, __version__, deluge, freshness, genres, migrations, mpcsong, search, sheet
from sm import song as S
from sm.logs import log_dir, open_folder
from sm.studio import is_studio, open_studio
from sm.ui.card import CardView
from sm.ui.dialogs import GenresDialog, NewSongDialog, SettingsDialog, SoundDialog
from sm.ui import look, style
from sm.ui.jobs import Job, run_job
from sm.updater import UpdateManager

log = logging.getLogger("sm.ui")
ROLE = Qt.UserRole


def _ro(text, data=None):
    it = QTableWidgetItem(str(text if text is not None else ""))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if data is not None:
        it.setData(ROLE, data)
    return it


class MainWindow(QMainWindow):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.studio = None
        self.dl_files: list = []          # the Deluge's songs as last read
        self.dl_cache: dict = {}
        self.dl_how = ""
        self.current = None               # what the middle shows: ("song", sid) | ("folder", sid) | ("list", query) …
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1480, 920)
        # 1.2: Songs is a window of its own inside the stack, like the other three sections, so the rail never moves
        # and each section has its toolbar and status bar in the same place
        self.songs_win = QMainWindow()
        self.songs_win.setWindowFlags(Qt.Widget)
        self.statusBar = self.songs_win.statusBar
        self._back = []                   # where Back returns to: (section, Songs' current)
        self._toolbar()
        self._body()
        size = style.ui_get("window")
        if size and len(size) == 2:
            self.resize(max(900, int(size[0])), max(600, int(size[1])))
        self.statusBar().showMessage("Starting…")
        if not settings.get("first_run_done") or not is_studio(settings["studio_root"]):
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self._first_run)
        else:
            self.rescan()
            from PySide6.QtCore import QTimer
            QTimer.singleShot(800, self.retire_old_apps)        # 1.0, once
            QTimer.singleShot(0, self._restore_place)           # 1.2: the song and section last open

    # ------------------------------------------------------------------ layout
    def _toolbar(self):
        """1.2: the same order in every section — the section's actions, Rescan, search, Save as smart list, and the
        device's state at the right. History and Help are on the rail only."""
        tb = QToolBar("Main")
        self.tb = tb
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.songs_win.addToolBar(tb)
        for text, fn, tip, key in (
                ("New song…", self.new_song, "A new song: the next free ID in its genre", "Ctrl+N"),
                ("Read Deluge", self.read_deluge, "Read the songs on the Deluge and fill in their cards", ""),
                ("Read MPC", self.read_mpc, "Read the MPC's projects and fill in each song's kit, "
                                            "instruments and samples", ""),
                ("Song sheet", self.song_sheet, "The selected card as a PDF for the music stand", ""),
                ("Reload library", self.rescan, "Read Studio › Songs and the libraries again (F5)", "F5")):
            a = QAction(text, self)
            a.setToolTip(tip)
            a.triggered.connect(fn)
            if key:
                a.setShortcut(key)
                a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
                self.songs_win.addAction(a)
            tb.addAction(a)

        def _save(k, v):
            self.settings[k] = v
            self.settings.save()
        self.updates = UpdateManager(self, APP_NAME, REPO, SETUP_PREFIX, __version__, self.settings.get, _save)
        tb.addSeparator()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search — e.g.  ember   genre:psygoa uses:BS014 status:playable")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(lambda: self.show_list(self.search.text(), "Search"))
        self.search.setMinimumWidth(380)
        tb.addWidget(self.search)
        tb.addWidget(style.help_button("The search filters",
                                       lambda: QMessageBox.information(self, "Search", search.HELP)))
        self.save_list_btn = QPushButton("Save as smart list…")
        self.save_list_btn.setToolTip("Keep this search under SMART LISTS")
        self.save_list_btn.clicked.connect(self._save_smart)
        tb.addWidget(self.save_list_btn)
        tb.addWidget(style.spacer())
        self.pill = QLabel()
        tb.addWidget(self.pill)
        sc = QShortcut(QKeySequence("Ctrl+F"), self.songs_win,
                       activated=lambda: (self.search.setFocus(), self.search.selectAll()))
        sc.setContext(Qt.WidgetWithChildrenShortcut)

    @staticmethod
    def _rail_button(b, name):
        """A line of the rail: an icon and a word, the rail's full width."""
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        b.setFixedSize(128, 38)
        look.set_icon(b, name)

    def _body(self):
        split = QSplitter()
        self.patches = None               # the Patches section's window, made the first time it's opened
        self.patterns = None              # the Patterns section's window (0.5), the same
        self.samples = None               # the Samples section's window (0.6), the same
        self.sample_db = None
        self.kits = None                  # the Kits section's window (1.14)
        self.effects = None               # the Effects section's window (1.62)
        self.holders = {"deluge": None}      # the section using each now (spec 11.3, 12.3). 1.46: the Syntakt
        #                                      was the second entry; take_device/give_device still take a dev,
        #                                      because the Deluge is not the last MIDI instrument the app will
        #                                      share — the Take 5 and the Sub 37 are on the same Windows stack
        #                                      (see sm/usb/driver.py).
        # 1.13.1: what each section's folder looked like when that section last read it, so opening a section
        # picks up what another one wrote (sm/freshness.py)
        self.watch = {k: freshness.Watch() for k in ("patches", "patterns", "kits", "samples")}
        self._freshness_busy = False
        self.patch_db = None
        self.links = None
        rail = QWidget()
        rail.setObjectName("rail")
        rail.setFixedWidth(148)
        rv = QVBoxLayout(rail)
        rv.setContentsMargins(10, 14, 10, 10)
        rv.setSpacing(3)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        brand.setContentsMargins(4, 0, 0, 8)
        rv.addWidget(brand)
        self.back_btn = QToolButton()
        self.back_btn.setText("Back")
        self.back_btn.setToolTip("Back to where you came from (Alt+Left)")
        self._rail_button(self.back_btn, "back")
        self.back_btn.setEnabled(False)
        self.back_btn.clicked.connect(self.go_back)
        rv.addWidget(self.back_btn)
        QShortcut(QKeySequence("Alt+Left"), self, activated=self.go_back)
        for key, text in (("songs", "Songs"), ("patterns", "Patterns"), ("patches", "Presets"),
                          ("kits", "Kits"), ("samples", "Samples"), ("effects", "Effects")):
            b = QToolButton()
            b.setText(text)
            b.setCheckable(True)
            b.setChecked(key == "songs")
            self._rail_button(b, key)
            b.setToolTip({"songs": "Song cards",
                          "kits": "The kit library: the Deluge's and the MPC's kits, and a song's own",
                          "samples": "The sample library, the Deluge's card and the MPC's samples",
                          "patches": "The preset library, audition, Get from synth and the synths' slots",
                          "patterns": "The pattern library, Request patterns, Read and Send to the Deluge",
                          "effects": "Every pedal's and the mixer's settings: a studio default, and a song's own "
                                     "copy when it needs one"}[key])
            b.clicked.connect(lambda _=False, k=key: self.show_section(k))
            rv.addWidget(b)
            setattr(self, f"rail_{key}", b)
        rv.addStretch(1)
        # 1.0 (spec 13.3): what every section shares, at the foot of the rail
        for key, text, tip, fn in (("settings", "Settings", "Studio folder, the Deluge, updates, the synths — and "
                                    "each section's own settings", self.open_settings),
                                   ("history", "History", "What each section changed, with Undo", self.show_history),
                                   ("help", "Help", "Check for updates, the spec, the log folder, About", None)):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            self._rail_button(b, key)
            if fn:
                b.clicked.connect(fn)
            else:
                m = QMenu(self)
                m.addAction("Check for updates…", lambda: self.updates.check(asked=True))
                m.addAction("Update settings…", self.updates.settings_dialog)
                m.addAction("Open the spec (Drive)", self._open_spec)
                m.addAction("Open the log folder", lambda: open_folder(log_dir()))
                m.addAction(f"About {APP_NAME} {__version__}", self._about)
                b.setMenu(m)
                b.setPopupMode(QToolButton.InstantPopup)
            rv.addWidget(b)
            setattr(self, f"rail_{key}", b)
        ver = QLabel(__version__)
        ver.setAlignment(Qt.AlignCenter)
        rv.addWidget(ver)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumWidth(200)
        self.tree.itemSelectionChanged.connect(self._tree_clicked)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        split.addWidget(self.tree)

        self.stack = QStackedWidget()
        # page 0: a list of songs (search, status, smart list)
        lp = look.mark(QWidget(), pane=True); lv = QVBoxLayout(lp); lv.setContentsMargins(18, 16, 18, 0)
        self.list_title = style.title(QLabel())
        lv.addWidget(self.list_title)
        self.list = QTableWidget(0, 7)
        self.list.setHorizontalHeaderLabels(["ID", "Name", "Genre", "Status", "BPM", "Key", "Sounds"])
        style.table(self.list, name=1)
        self.list.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.list.setSortingEnabled(True)
        for c, wd in enumerate([60, 200, 120, 100, 50, 80]):
            self.list.setColumnWidth(c, wd)
        style.remember_columns(self.list, "songs.list")
        self.list.doubleClicked.connect(self._list_open)
        lv.addWidget(self.list)
        self.stack.addWidget(lp)
        # page 1: a song folder with no card
        sp = QWidget(); sv = QVBoxLayout(sp); sv.setContentsMargins(24, 20, 24, 20); sv.setSpacing(12)
        self.sketch_title = style.title(QLabel(), big=True)
        sv.addWidget(self.sketch_title)
        self.sketch_text = QLabel()
        self.sketch_text.setWordWrap(True)
        sv.addWidget(self.sketch_text)
        self.make_btn = QPushButton("Make card")
        self.make_btn.clicked.connect(self._make_current)
        style.primary(self.make_btn)
        sv.addWidget(self.make_btn, 0, Qt.AlignLeft)
        sv.addStretch(1)
        self.stack.addWidget(sp)
        # page 2: a card
        self.card = CardView()
        self.card.changed.connect(self._card_changed)
        self.card.selected.connect(self._inspect)
        self.card.action.connect(self._card_action)
        self.card.open_pattern.connect(self.open_pattern)
        self.card.request_pattern.connect(self.request_pattern_for)
        self.card.open_sample.connect(self.open_sample)
        self.card.effects_fn = self.effects_lib            # 1.62: the card's Effects lines
        self.stack.addWidget(self.card)
        # page 3: TARGETS › DELUGE › SONGS
        dp = look.mark(QWidget(), pane=True); dv = QVBoxLayout(dp); dv.setContentsMargins(18, 16, 18, 14)
        self.dl_title = style.title(QLabel())
        dv.addWidget(self.dl_title)
        self.dl_table = QTableWidget(0, 5)
        self.dl_table.setHorizontalHeaderLabels(["Song on the Deluge", "Card", "Changed", "Samples", "Programs sent"])
        style.table(self.dl_table, name=0)
        self.dl_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.dl_table.doubleClicked.connect(self._dl_open)
        dv.addWidget(self.dl_table)
        row = QHBoxLayout()
        b = QPushButton("Make card…")
        b.setToolTip("Give a Deluge song with no card the next free ID and a card filled from it")
        b.clicked.connect(self._dl_make_card)
        row.addWidget(b)
        row.addStretch(1)
        dv.addLayout(row)
        self.stack.addWidget(dp)
        split.addWidget(self.stack)

        insp = self.insp_pane = look.mark(QWidget(), pane=True)
        iv = QVBoxLayout(insp)
        iv.setContentsMargins(18, 16, 18, 16)
        iv.setSpacing(8)
        self.insp_title = style.title(QLabel(""))
        iv.addWidget(self.insp_title)
        self.insp = QLabel("")
        self.insp.setWordWrap(True)
        self.insp.setTextFormat(Qt.RichText)
        self.insp.setAlignment(Qt.AlignTop)
        iv.addWidget(self.insp)
        self.insp_open = QPushButton("Open in Presets")
        self.insp_open.clicked.connect(self._insp_open_app)
        iv.addWidget(self.insp_open)
        self.insp_using = QPushButton("Find songs using it")
        self.insp_using.clicked.connect(self._insp_using)
        iv.addWidget(self.insp_using)
        iv.addStretch(1)
        self.insp_open.hide(); self.insp_using.hide()
        self._insp_item = None
        split.addWidget(insp)
        insp.hide()                                    # 1.2: the inspector shows with a card, not beside a list
        # and only with something picked on it: an empty pane was a fifth of the window with nothing in it
        self.stack.currentChanged.connect(lambda i: insp.setVisible(i == 2 and bool(self._insp_item)))
        split.setSizes([250, 860, 280])
        split.setStretchFactor(1, 1)
        self.songs_win.setCentralWidget(split)
        self.sections = QStackedWidget()
        self.sections.addWidget(self.songs_win)        # 0: Songs; the others are added when first opened
        central = QWidget(); ch = QHBoxLayout(central); ch.setContentsMargins(0, 0, 0, 0); ch.setSpacing(0)
        ch.addWidget(rail); ch.addWidget(self.sections, 1)
        self.setCentralWidget(central)

    # ------------------------------------------------------------------ studio
    def _first_run(self):
        d = SettingsDialog(self, self.settings, first_run=True)
        if d.exec() != QDialog.Accepted:
            self.statusBar().showMessage("Choose the Studio folder in Settings to start.")
            return
        root = self.settings["studio_root"]
        if not os.path.isdir(root):
            QMessageBox.warning(self, APP_NAME, f"{root} doesn't exist. Choose the Studio folder in Settings.")
            return
        self.rescan()
        if self.studio:
            self.studio.sync_registry()
        self.build_sections()

    def build_sections(self):
        """1.0 (spec 13.2): on a new PC, open Patches, Patterns and Samples once so each builds its library from
        Drive (the old apps' data, if this PC has it, is copied first), then come back to Songs."""
        from PySide6.QtCore import QTimer
        QMessageBox.information(self, APP_NAME, "Studio Manager will now read the preset, pattern and sample libraries "
                                "on Drive, once. The samples take longest. You can carry on while it works.")
        for key in ("patches", "patterns", "samples"):
            self.show_section(key)
            w = getattr(self, key)
            if key == "patches" and w is not None and not self.patch_db.q("SELECT 1 FROM patch LIMIT 1"):
                QTimer.singleShot(0, w.scan)
        self.show_section("songs")
        self.settings["one_oh_done"] = True     # a new PC has nothing to retire
        self.settings.save()

    def retire_old_apps(self, ask=True):
        """1.0 (spec 13.1, 13.4), once: offer to uninstall the old apps; move the old index files to Archive."""
        from sm import retire

        def question(names, n):
            return QMessageBox.question(self, APP_NAME, f"{names} {'is' if n == 1 else 'are'} still installed. "
                                        "Everything they did is in Studio Manager now.\n\nUninstall "
                                        f"{'it' if n == 1 else 'them'}? Their data stays on this PC, and their "
                                        "installers stay in Drive.", QMessageBox.Yes | QMessageBox.No) \
                == QMessageBox.Yes
        bad = retire.run_once(self.settings, question if ask else (lambda *a: False),
                              self.studio.journal if self.studio else (lambda *a: None))
        if bad:
            QMessageBox.warning(self, APP_NAME, "Couldn't uninstall:\n" + "\n".join(bad))

    def rescan(self):
        root = self.settings.get("studio_root")
        if not root or not os.path.isdir(root):
            self.statusBar().showMessage("The Studio folder isn't there — check Settings.")
            return
        self._migrate(root)
        self._fx_lib = None                        # 1.62: the Effects library is read again too
        try:
            self._open_patch_db()
            self._open_sample_db()
            self.studio = open_studio(root, self.patch_db, self.sample_db)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Can't read {root}: {e}")
            return
        self.studio.deluge_names = {os.path.basename(f.path) for f in self.dl_files}
        self._shown_again()
        note, self.studio_note = getattr(self, "studio_note", None), None
        if note:
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, lambda: QMessageBox.information(self, APP_NAME, note))

    def refresh_libraries(self):
        """1.0.1: back in Songs from another section. The patch and sample lists are read again from the two
        databases, and (1.13.1) the patterns from their files — a song copy or a new pattern made in Patterns
        was invisible here until the next Rescan. Nothing else on Drive is read; a full read is Rescan,
        start-up and Read Deluge."""
        if self.studio is None:
            return self.rescan()
        self.studio.patch_db, self.studio.sample_db = self._open_patch_db(), self._open_sample_db()
        self.studio.problems = [p for p in self.studio.problems if p[0] not in ("Patches", "Samples")]
        self.studio.read_libraries()
        try:
            self.studio.read_patterns()             # 1.13.1: patterns are small JSON files, so this is cheap
        except OSError as e:
            log.warning("Couldn't read the patterns again: %s", e)
        self._shown_again()

    def _shown_again(self):
        self._fill_tree()
        self._show_current()
        pl = style.plural
        msg = (f"{pl(len(self.studio.songs), 'song')} · {pl(len(self.studio.patterns), 'pattern')} · "
               f"{pl(len(self.studio.patches), 'patch', 'patches')} · {pl(len(self.studio.samples), 'sample')}")
        extra = self.studio.notes + [f"Problem: {os.path.basename(p)} — {r}" for p, r in self.studio.problems]
        self.statusBar().showMessage(msg + ("  ·  " + "  ·  ".join(extra) if extra else ""))
        self._pill()

    def _pill(self):
        src = self.settings.get("deluge", "usb")
        how = "Deluge USB" if src == "usb" else f"Deluge card {src}"
        read = f" · read {self.dl_read_at}" if self.dl_how else " · not read yet"
        style.pill(self.pill, f"{how}{read}", ok=bool(self.dl_how))

    def _fill_tree(self):
        st = self.studio
        self.tree.blockSignals(True)
        self.tree.clear()

        def head(text):
            return style.tree_head(self.tree, text)

        def count(q):
            return sum(1 for x in st.songs if search.matches(x, q, st))

        lib = head("LIBRARY")
        for g, items in st.genre_groups().items():
            gi = QTreeWidgetItem([style.counted(g, len(items))])
            gi.setData(0, ROLE, ("list", f"genre:{g}", g))
            lib.addChild(gi)
            gi.setExpanded(True)
            for x in items:
                ci = QTreeWidgetItem([x.label])
                ci.setData(0, ROLE, ("song", x.sid))
                gi.addChild(ci)
        stat = head("STATUS")
        counts = {k: 0 for k in S.STATUSES}
        for s in st.songs:
            counts[s.status] = counts.get(s.status, 0) + 1
        for k in S.STATUSES:
            it = QTreeWidgetItem([f"{S.STATUS_LABELS[k]}  ({counts.get(k, 0)})"])
            it.setData(0, ROLE, ("list", f"status:{k}", S.STATUS_LABELS[k]))
            stat.addChild(it)
        tg = head("TARGETS")
        dl = QTreeWidgetItem(["DELUGE"])
        dl.setFlags(Qt.ItemIsEnabled)
        tg.addChild(dl)
        dl.setExpanded(True)
        it = QTreeWidgetItem([f"SONGS  ({len(self.dl_files)})" if self.dl_files else "SONGS  (not read yet)"])
        it.setData(0, ROLE, ("deluge",))
        dl.addChild(it)
        sm = head("SMART LISTS")
        # 1.1.4 (Nigel, 29 Nov 2026): every song with no card in one place — song folders on Drive and songs on the
        # Deluge, as last read; one line per song ID
        nc = self.no_card_items()
        gi = QTreeWidgetItem([f"No card  ({len(nc)})"])
        gi.setData(0, ROLE, ("nocard",))
        sm.addChild(gi)
        gi.setExpanded(True)
        for kind, key, text, tip in nc:
            ci = QTreeWidgetItem([text])
            ci.setData(0, ROLE, (kind, key))
            ci.setToolTip(0, tip)
            ci.setForeground(0, self.palette().placeholderText())
            gi.addChild(ci)
        for name, q in search.BUILT_IN.items():
            it = QTreeWidgetItem([style.counted(name, count(q))])
            it.setData(0, ROLE, ("list", q, name))
            sm.addChild(it)
        for name, q in search.load_lists(st).items():
            it = QTreeWidgetItem([style.counted(name, count(q))])
            it.setData(0, ROLE, ("list", q, name, "mine"))
            sm.addChild(it)
        self.tree.blockSignals(False)
        self._select_current_in_tree()

    def no_card_items(self) -> list:
        """[(kind, key, text, tooltip)] for SMART LISTS › No card: Drive song folders with no card ("folder", ID) and
        Deluge songs with no card ("dlsong", path). A Deluge song whose ID has a folder is listed once, as the folder."""
        st = self.studio
        out = []
        for sid, path in sorted(st.folders.items()):
            on = " · also on the Deluge" if any(f.sid == sid for f in self.dl_files) else ""
            out.append(("folder", sid, os.path.basename(path), "A song folder on Drive with no card" + on))
        for f in sorted(self.dl_files, key=lambda f: f.path):
            if f.sid and (st.song(f.sid) or f.sid in st.folders):
                continue
            out.append(("dlsong", f.path, f"{f.base}  (Deluge)", f"{f.path} on the Deluge, read {self.dl_read_at}"))
        return out

    def _select_current_in_tree(self):
        if not self.current:
            return
        want = self.current[:2]

        def walk(it):
            d = it.data(0, ROLE)
            if d and tuple(d[:2]) == tuple(want):
                self.tree.blockSignals(True)
                self.tree.setCurrentItem(it)
                self.tree.blockSignals(False)
                return True
            return any(walk(it.child(i)) for i in range(it.childCount()))
        for i in range(self.tree.topLevelItemCount()):
            if walk(self.tree.topLevelItem(i)):
                return

    def _tree_clicked(self):
        it = self.tree.currentItem()
        d = it.data(0, ROLE) if it else None
        if not d:
            return
        self.current = tuple(d)
        self._show_current()

    def _show_current(self):
        c = self.current
        st = self.studio
        if not st:
            return
        if not c:
            self.show_list("", "All songs", remember=False)
            return
        if c[0] == "song" and st.song(c[1]):
            self.card.show_card(st.song(c[1]), st)
            self.stack.setCurrentIndex(2)
            self.statusBar().showMessage("To play: " + st.song(c[1]).setup_line())
        elif c[0] == "folder" and c[1] in st.folders:
            self.sketch_title.setText(os.path.basename(st.folders[c[1]]))
            self.sketch_text.setText(f"A song folder from before Studio Manager, with no card.<br>"
                                     f"<span style='color:{look.c('muted')}'>{st.folders[c[1]]}</span><br><br>"
                                     f"<b>Make card</b> puts {c[1]}.song in this folder and moves nothing.")
            self.make_btn.setText("Make card")
            self.make_btn.setVisible(True)
            self.stack.setCurrentIndex(1)
        elif c[0] == "dlsong" and self._dl_file(c[1]):
            f = self._dl_file(c[1])
            self.sketch_title.setText(f.base)
            what = (f"Named with the song ID {f.sid}: <b>Make card</b> makes the {f.sid} card and fills it in from the "
                    "song." if f.sid else "Not named with a song ID: <b>Make card</b> asks for a genre and gives it "
                    "the next free ID; then save the song on the Deluge under that ID.")
            self.sketch_text.setText(f"A song on the Deluge with no card.<br><span style='color:{look.c('muted')}'>{f.path} · "
                                     f"{len(f.samples)} samples · read {self.dl_read_at}</span><br><br>{what}")
            self.make_btn.setText("Make card")
            self.make_btn.setVisible(True)
            self.stack.setCurrentIndex(1)
        elif c[0] == "nocard":
            n = len(self.no_card_items())
            self.sketch_title.setText(f"No card — {n} song{'s' if n != 1 else ''}")
            self.sketch_text.setText("Songs with no card yet: song folders on Drive, and songs on the Deluge as last "
                                     "read (press <b>Read Deluge</b> to bring the list up to date). Pick one and press "
                                     "<b>Make card</b>." if n else "Every song has a card.")
            self.make_btn.setText("Make card")
            self.make_btn.setVisible(False)
            self.stack.setCurrentIndex(1)
            return
        elif c[0] == "list":
            self.show_list(c[1], c[2], remember=False)
        elif c[0] == "deluge":
            self._show_deluge()
        else:
            self.show_list("", "All songs", remember=False)

    # ------------------------------------------------------------------ lists
    def show_list(self, q, title, remember=True):
        if remember:
            self.current = ("list", q, title)
        st = self.studio
        if not st:
            return
        songs = [s for s in sorted(st.songs, key=lambda s: s.sid) if search.matches(s, q, st)]
        if not (q or "").strip():
            songs = [s for s in songs if s.status != "shelved"]
        self.list_title.setText(f"{title} — {style.plural(len(songs), 'song')}")
        self.list.setSortingEnabled(False)
        self.list.setRowCount(0)
        for i, s in enumerate(songs):
            self.list.insertRow(i)
            vals = [s.sid, s.name, genres.genre_for(S.split_id(s.sid)[0]) or s.genre, S.STATUS_LABELS.get(s.status, ""),
                    s.d.get("bpm") or "", s.key_text(), len(s.sounds())]
            for j, v in enumerate(vals):
                self.list.setItem(i, j, _ro(v, ("song", s.sid) if j == 0 else None))
        self.list.setSortingEnabled(True)
        self.save_list_btn.setEnabled(bool(q))
        self._list_query = q
        self.stack.setCurrentIndex(0)

    def _list_open(self, idx):
        it = self.list.item(idx.row(), 0)
        d = it.data(ROLE) if it else None
        if d:
            self.current = tuple(d)
            self._select_current_in_tree()
            self._show_current()

    def _save_smart(self):
        q = getattr(self, "_list_query", "")
        if not q:
            return
        name, ok = QInputDialog.getText(self, "Save as smart list", "Name:", text=q)
        if ok and name.strip():
            lists = search.load_lists(self.studio)
            lists[name.strip()] = q
            search.save_lists(self.studio, lists)
            self._fill_tree()

    # ------------------------------------------------------------------ making songs
    def add_pattern_to_song(self, sid, pid, origin=""):
        """1.1: a pattern (or a new song copy) put on a song's card — from Patterns' Make a song copy."""
        st = self.studio
        s = st.song(sid) if st else None
        if s is None:
            return
        if s.add_pattern(pid, origin):
            s.save()
            st.journal("pattern added", sid, pid)
        st.read_patterns()
        if self.current == ("song", sid) and self.card.card is s:
            self.card.show_card(s, st)

    def rematch_songs(self, sids) -> list:
        """Work out the pattern lines again for these songs, from the song files already kept (1.56.1).

        Called when something has changed a pattern on disk that a card's lines were matched against -
        today that is Patterns' take-back, which rewrites a pattern to be what the Deluge plays. Without
        this the card still says what the last read worked out, which after a take-back is a drift that is
        no longer there (Nigel: *when i take them in, nothing changes on the song card*).

        The patterns are re-read ONCE, before any card is looked at, because `Studio.pattern_hashes` is
        cached and every card would otherwise be matched against the library as it was before the change.
        -> the song IDs whose lines actually moved."""
        st = self.studio
        if st is None:
            return []
        st.read_patterns()                       # drops the cached hashes, and the patterns really did change
        moved = []
        for sid in sids:
            s = st.song(sid)
            if s is None:
                continue
            before = json.dumps(s.patterns(), sort_keys=True)
            if not deluge.rematch(s, st):
                continue
            if json.dumps(s.patterns(), sort_keys=True) != before:
                s.save()
                moved.append(sid)
        if moved:
            st.journal("rematched", ",".join(moved), "")
            self._fill_tree()
            self._show_current()
        return moved

    def link_patch_copies(self, only=None, origin=None) -> list:
        """1.1 (spec 15.3): every patch song copy (in <Synth>\\Songs\\<song>) on its song's card, as a sound line.
        origin: {file path: the patch ID it was made from}. -> [(song ID, patch ID)] added."""
        st = self.studio
        if st is None or self._open_patch_db() is None:
            return []
        from sm.patches.library import index as patch_index
        st.patches = patch_index.build(self.patch_db)
        root = self.patch_db.setting("library_root") or ""
        origin = {os.path.normcase(os.path.abspath(k)): v for k, v in (origin or {}).items()}
        rows = self.patch_db.q(
            "SELECT DISTINCT p.hash, p.synth, p.name, sf.rel FROM patch p JOIN live_origin po ON po.patch_id=p.id "
            "JOIN source_file sf ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id WHERE s.type='songs'")
        added = []
        for r in rows:
            parts = r["rel"].replace("\\", "/").split("/")
            sid = S.id_in(parts[2]) if len(parts) > 3 else S.id_in(r["name"])
            if only and sid != only:
                continue
            card = st.song(sid)
            p = st.patch_by_hash(r["hash"])
            if card is None or p is None:
                continue
            if any(x.get("hash") == r["hash"] or x.get("origin") == p["id"] for x in card.sounds()):
                continue
            line = {"synth": r["synth"], "origin": p["id"], "hash": r["hash"], "role": "", "plays_in": []}
            src = origin.get(os.path.normcase(os.path.abspath(os.path.join(root, r["rel"]))))
            if src:
                line["from"] = src
            card.sounds().insert(sum(1 for x in card.sounds() if (st.patch(x.get("origin", "")) or {}).get("song_copy")),
                                 line)
            card.save()
            st.journal("preset copy added", sid, p["id"])
            added.append((sid, p["id"]))
        if added and self.current and self.current[0] == "song":
            self._show_current()
        return added

    def add_sample_to_song(self, sid, cid, path, origin=""):
        """1.1: a sample song copy on its card (spec 15.4), first in Samples."""
        st = self.studio
        s = st.song(sid) if st else None
        if s is None or any(x.get("id") == cid for x in s.samples()):
            return
        line = {"id": cid, "path": path}
        if origin:
            line["from"] = origin
        k = sum(1 for x in s.samples() if (x.get("path") or "").upper().startswith("SAMPLES/SONGS/"))
        s.samples().insert(k, line)
        s.save()
        st.journal("sample copy added", sid, cid)
        if self.current == ("song", sid) and self.card.card is s:
            self.card.show_card(s, st)

    def remove_sample_from_song(self, sid, cid):
        st = self.studio
        s = st.song(sid) if st else None
        if s is None:
            return
        before = len(s.samples())
        s.d["samples"] = [x for x in s.samples() if x.get("id") != cid]
        if len(s.samples()) != before:
            s.save()
            st.journal("sample copy removed", sid, cid)
            if self.current == ("song", sid) and self.card.card is s:
                self.card.show_card(s, st)

    def remove_pattern_from_song(self, sid, pid):
        st = self.studio
        s = st.song(sid) if st else None
        if s is not None and s.remove_pattern(pid):
            s.save()
            st.journal("pattern removed", sid, pid)
            st.read_patterns()
            if self.current == ("song", sid) and self.card.card is s:
                self.card.show_card(s, st)

    def remove_section_from_song(self, sid, section, pids):
        """Patterns' Remove a section (1.61): the card loses the section's pattern lines and the section's
        entries in its arrangement, in one save. The Deluge's song is not touched — Songs never writes it."""
        st = self.studio
        s = st.song(sid) if st else None
        if s is None:
            return
        if S.remove_section(s, section, pids):
            s.save()
            st.journal("section removed", sid, section)
        st.read_patterns()
        if self.current == ("song", sid) and self.card.card is s:
            self.card.show_card(s, st)

    def _make_current(self):
        c = self.current
        if not c or not self.studio:
            return
        if c[0] == "dlsong":
            f = self._dl_file(c[1])
            if f:
                self._make_card_from(f)
            return
        try:
            s = self.studio.card_for_folder(c[1])
        except (S.SongError, OSError) as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        mine = deluge.songs_for(self.dl_files, s.sid)          # the folder's song is on the Deluge too: fill it in
        if mine and not mine[0].problem:
            deluge.apply(s, mine[0], self.studio)
            s.save()
        self._go_song(s.sid)

    def new_song(self):
        if not self.studio:
            return
        d = NewSongDialog(self, self.studio)
        if d.exec() != QDialog.Accepted:
            return
        if not d.name.text().strip():
            QMessageBox.warning(self, "New song", "Give the song a name.")
            return
        s = self.studio.new_song(d.code, d.name.text().strip())
        self._go_song(s.sid)

    def _go_song(self, sid):
        self.current = ("song", sid)
        self._fill_tree()
        self._show_current()

    def _card_changed(self):
        it = self.tree.currentItem()
        s = self.card.card
        if it and s and it.data(0, ROLE) and it.data(0, ROLE)[0] == "song":
            it.setText(0, s.label)
        self.statusBar().showMessage("Saved · To play: " + s.setup_line())

    # ------------------------------------------------------------------ the card's actions
    def _card_action(self, act):
        s = self.card.card
        st = self.studio
        if not s:
            return
        if act in ("addpattern", "copypattern", "removepattern"):
            self._pattern_action(act, s)
            return
        if act.startswith("effects_"):                    # 1.62
            self._effects_action(act, s)
            return
        if act == "genre":                                # 1.16: the card's Change Genre button
            self.change_genre(s.sid)
            return
        if act == "rename":                               # 1.54: the card's Name › Edit… button
            self.rename_song(s.sid)
            return
        if act == "add":
            d = SoundDialog(self, st, s, **self._picker_hooks())
            if d.exec() == QDialog.Accepted:
                s.sounds().append(d.line)
                self._after_sounds(s)
        elif act == "edit":
            line = self.card.current_sound()
            if line is None:
                return
            d = SoundDialog(self, st, s, line, **self._picker_hooks())
            if d.exec() == QDialog.Accepted:
                line.clear()
                line.update(d.line)
                self._after_sounds(s)
        elif act == "remove":
            line = self.card.current_sound()
            if line is not None and QMessageBox.question(
                    self, "Remove sound", f"Remove {st.name_of(line)} "
                    f"({st.label_for(line.get('origin', '')) or 'the song’s own'}) from the card?") == QMessageBox.Yes:
                s.sounds().remove(line)
                self._after_sounds(s, plan=False)
        elif act == "sheet":
            self.song_sheet()
        elif act == "copy":
            self.copy_song()
        elif act == "folder":
            open_folder(s.folder)
        elif act == "undosync":                           # 1.71
            self.undo_sync(s.sid)
        elif act == "sync":                               # 1.70
            self.sync_song(s.sid)

    def _after_sounds(self, s, plan=True):
        s.save()
        self.card.show_card(s, self.studio)
        self._card_changed()

    def request_pattern_for(self, want: dict):
        """1.70.1: Request a pattern for a clip on the card, without leaving Songs."""
        w = self._patterns_window()
        if w is not None:
            w.request_for(want, over=self)

    def _pattern_action(self, act, s):
        """The card's Patterns list (spec 4.3): Add pattern…, Make a song copy, Remove."""
        st = self.studio
        if act == "addpattern":
            from sm.ui.dialogs import PatternPickDialog
            d = PatternPickDialog(self, st, s)
            if d.exec() == QDialog.Accepted and d.result_value:
                for pid in d.result_value:
                    s.add_pattern(pid)
                s.save()
                self.card.show_card(s, st)
                self._card_changed()
            return
        line = self.card.current_pattern()
        if line is None:
            QMessageBox.information(self, "Patterns", "Select a pattern on the card first.")
            return
        pid = line.get("id", "")
        if act == "copypattern":
            if S.is_copy_id(pid):
                QMessageBox.information(self, "Make a song copy", f"{pid} is already this song's own copy.")
                return
            w = self._patterns_window()
            if w is None:
                return
            if w.lib is None:
                w.scan()
            p = w.lib.find(pid) if w.lib else None
            if p is None:
                QMessageBox.information(self, "Make a song copy", f"{pid} isn't in the pattern library.")
                return
            new = w.make_song_copy(p, s.sid)
            if new:
                self.mark_stale("patterns", why=f"pattern song copy for {s.sid}")
                s.remove_pattern(pid)
                s.save()
                st.read_patterns()
                self.card.show_card(s, st)
        elif act == "removepattern":
            extra = " The song copy stays in Patterns until you retire it there." if S.is_copy_id(pid) else ""
            if QMessageBox.question(self, "Remove pattern", f"Take {pid} off the card?{extra}") == QMessageBox.Yes:
                s.remove_pattern(pid)
                s.save()
                self.card.show_card(s, st)
                self._card_changed()

    def rename_song(self, sid=None):
        """Songs › right-click › Rename… and the card's Name › Edit… (1.54, Nigel 12 Dec 2026: *the song name
        in the app should be read only with an edit button. When I change the name, a confirmation should be
        shown because it will rename all references to that id/song in the app and on the deluge*).

        A song's folder is "<ID> <name>" in four places at once — Studio\\Songs, each library's Songs folder,
        and the Deluge's card, where `send.target_path` names a song's pattern folder after the whole label.
        So this is never a field you type into: it is a planned move with one confirmation that says what
        goes where.

        **The Deluge goes first**, and its read is what makes this refuse when the instrument isn't there:
        nothing on Drive is touched until the card has been read and moved. Done the other way round, a
        failure to reach the Deluge would leave the app's own record changed and the instrument showing the
        song under a name nothing in the library has — and the next send would fill a second folder beside
        it. If the card moves and Drive then fails, both names are known, the message says so, and History
        can undo the card's half.
        """
        from sm import songrename
        st = self.studio
        s = st.song(sid) if sid else self.card.card
        if s is None:
            return
        name, ok = QInputDialog.getText(self, "Rename song", f"What is {s.sid} called?", text=s.name)
        if not ok:
            return
        plan = songrename.plan(st, s, name)
        if not plan.ok:
            QMessageBox.information(self, APP_NAME, f"{s.sid} was not renamed.\n\n"
                                    + "\n".join(f"• {x}" for x in plan.problems))
            return
        old_folder = os.path.basename(plan.folder_from)
        new_folder = os.path.basename(plan.folder_to)
        w = self._patterns_window()
        on_card = w.card_has_song(old_folder) if w is not None else 0
        bits = [f"The song's folder becomes “{new_folder}”."]
        for what, _frm, to in plan.copies:
            bits.append(f"{what}: its folder becomes “{os.path.basename(to)}”.")
        bits.append("On the Deluge: the song's pattern folder is renamed"
                    + (f" ({on_card} file{'s' if on_card != 1 else ''} at the last read)," if on_card
                       else ", if anything of it is there,")
                    + f" and its song file in SONGS becomes “{s.sid} {plan.new_name}”.")
        if QMessageBox.question(self, "Rename song",
                                f"Rename {s.sid} “{s.name}” to “{plan.new_name}”?\n\n"
                                + "\n".join(f"• {b}" for b in bits)
                                + "\n\nThe Deluge has to be connected: it is read and moved first, and "
                                  "nothing here changes if it can't be reached.") != QMessageBox.Yes:
            return
        if w is None:
            QMessageBox.warning(self, APP_NAME, "Patterns couldn't be opened, so the Deluge can't be "
                                                "changed and nothing was renamed.")
            return

        def card_done(card_ok, msg):
            if not card_ok:
                QMessageBox.warning(self, APP_NAME, f"{s.sid} was not renamed: the Deluge couldn't be "
                                                    f"changed.\n\n{msg}")
                return
            try:
                songrename.run(st, plan)
            except (S.SongError, OSError) as e:
                QMessageBox.warning(self, APP_NAME,
                                    f"The Deluge was renamed ({msg}) but Drive was not: {e}\n\n"
                                    f"The card now calls it “{new_folder}”. Fix what is in the way and "
                                    f"rename it again, or undo the card's half in Patterns › History.")
                self.rescan()
                return
            self.mark_stale("patches", "patterns", "kits", "samples",
                            why=f"{s.sid} renamed to “{plan.new_name}”")
            self.rescan()
            self._go_song(s.sid)
            self.statusBar().showMessage(f"{s.sid} is now “{plan.new_name}” — {msg}.")

        w.rename_song_on_card(old_folder, new_folder, then=card_done, old_name=plan.old_name,
                              new_name=plan.new_name, sid=s.sid)

    def change_genre(self, sid=None):
        """Songs › right-click › Change genre… (1.15). A song's ID says its genre, so this renames the song:
        the ID, its folder, its card, the files named after it and the song copies the other libraries keep."""
        s = self.studio.song(sid) if sid else self.card.card
        if s is None:
            return
        from sm.ui.dialogs import ChangeGenreDialog
        d = ChangeGenreDialog(self, self.studio, s)
        if d.exec() != QDialog.Accepted:
            return
        plan = d.chosen()
        if plan is None or not plan.ok:
            return
        # 1.54: the Deluge too. The ID is in the card's file NAMES and the song's label is its folder, so a
        # genre change leaves both wrong on the instrument — the same gap Rename closes, and the same order:
        # the card is read and moved first, so nothing on Drive changes if the Deluge can't be reached.
        w = self._patterns_window()
        if w is None:
            QMessageBox.warning(self, APP_NAME, "Patterns couldn't be opened, so the Deluge can't be "
                                                "changed and nothing was renamed.")
            return

        def card_done(card_ok, msg):
            if not card_ok:
                QMessageBox.warning(self, APP_NAME, f"{plan.old_id} was not changed: the Deluge couldn't be "
                                                    f"changed.\n\n{msg}")
                return
            try:
                from sm import regenre
                regenre.run(self.studio, plan)
            except (S.SongError, OSError) as e:
                QMessageBox.warning(self, APP_NAME,
                                    f"The Deluge was changed ({msg}) but Drive was not: {e}\n\n"
                                    f"Undo the card's half in Patterns › History, or fix what is in the "
                                    f"way and change the genre again.")
                self.rescan()
                return
            # the other three libraries keep this song's copies, so each must read its folder again
            self.mark_stale("patches", "patterns", "kits", "samples",
                            why=f"{plan.old_id} became {plan.new_id}")
            self.rescan()
            self._go_song(plan.new_id)
            self.statusBar().showMessage(f"{plan.old_id} is now {plan.new_id} — {plan.genre}; {msg}")

        w.rename_song_on_card(os.path.basename(plan.folder_from), os.path.basename(plan.folder_to),
                              plan.old_id, plan.new_id, then=card_done, sid=plan.old_id, song_name=s.name)

    def delete_song(self, sid=None):
        """Songs › right-click › Delete the song… (1.30). The song's own folder, and the copies the other
        libraries keep for it — each of those tickable, so a pattern or a kit worth reusing can stay.

        The number is never freed. ids.json is left exactly as it is, the same way Change genre keeps the old
        number used, so PG04 can never come to mean a second song."""
        s = self.studio.song(sid) if sid else self.card.card
        if s is None or not s.folder:
            return
        from sm.ui import delete_dialog as DD
        plan = DD.D.plan_song(self.settings["studio_root"], s.sid, s.label, s.folder)
        rec = DD.do_delete(self, plan)
        if rec is None or not rec.moves:
            return
        self.studio.journal("delete song", s.sid, s.folder)
        self.current = None
        self.rescan()
        self.statusBar().showMessage(f"{s.sid} deleted — Undo is on History")

    def copy_song(self):
        """Make a song copy of a song (spec 15.2): the card, and the song's own patterns, patches and samples."""
        s = self.card.card
        if not s:
            return
        code, _ = S.split_id(s.sid)
        nid = self.studio.next_id(code)
        name, ok = QInputDialog.getText(self, "Make a song copy",
                                        f"{s.sid} becomes {nid}, “from {s.sid}”. Its own patterns, presets and samples "
                                        f"are copied as {nid}'s; everything else still points at the same items.\n\n"
                                        "Name:", text=s.name)
        if not ok:
            return
        try:
            n = self.studio.make_song_copy(s, name.strip())
        except (S.SongError, OSError) as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        notes = self._copy_song_items(s, n)
        # 1.13.1: a song copy writes into all three libraries, so each reads its folder again when next opened
        self.mark_stale("patches", "patterns", "samples", why=f"song copy {n.sid}")
        self._go_song(n.sid)
        if notes:
            self.statusBar().showMessage(" · ".join(notes))

    def _copy_song_items(self, old, new) -> list:
        """The patch and sample song copies of a song, copied for its new copy (spec 15.2). -> what was done."""
        out = []
        try:
            from sm import songcopies
            made = songcopies.copy_patch_copies(self, old, new)
            if made:
                out.append(f"{len(made)} preset cop{'ies' if len(made) != 1 else 'y'}")
            made = songcopies.copy_sample_copies(self, old, new)
            if made:
                out.append(f"{len(made)} sample cop{'ies' if len(made) != 1 else 'y'}")
            made = songcopies.copy_effect_copies(self.settings.get("studio_root", ""), old, new)    # 1.62
            if made:
                out.append(f"{len(made)} effects cop{'ies' if len(made) != 1 else 'y'}")
        except Exception as e:  # noqa: BLE001
            log.exception("copying the song's preset and sample copies")
            QMessageBox.warning(self, APP_NAME, f"The song was copied, but not all its preset and sample copies: {e}")
        return out

    def song_sheet(self):
        s = self.card.card if self.stack.currentIndex() == 2 else None
        if not s:
            QMessageBox.information(self, "Song sheet", "Open a song card first.")
            return
        try:
            path = sheet.write_pdf(s, self.studio, effects=self.effects_lib())   # 1.62: and its Effects page
        except Exception as e:  # noqa: BLE001
            log.exception("Song sheet failed")
            QMessageBox.warning(self, "Song sheet", f"Couldn't write the song sheet: {e}")
            return
        self.studio.journal("song sheet", s.sid, path)
        self.statusBar().showMessage(f"Song sheet written: {path}")
        open_folder(path)

    # ------------------------------------------------------------------ the Deluge
    def _deluge_source(self) -> str:
        """'usb', or the card's drive when Settings points at one."""
        return self.settings.get("deluge", "usb")

    def read_deluge(self):
        if not self.studio:
            return
        src = self._deluge_source()
        prog = QProgressDialog("Reading the Deluge's songs…", None, 0, 0, self)
        prog.setWindowTitle("Read Deluge")
        prog.setMinimumDuration(300)
        prog.setWindowModality(Qt.WindowModal)

        def progress(i, n, s):
            prog.setMaximum(n)
            prog.setValue(i)
            prog.setLabelText(f"Reading {s}…")

        def done(res):
            prog.close()
            self.give_deluge("songs")
            files, how = res
            self._deluge_read(files, how)
            if self.patterns is not None:          # one Read Deluge: the patterns too (spec 11.4)
                self.patterns.read_deluge()
            # 1.56: the read has just worked out that a clip is a changed version of its own pattern, which
            # is the one moment worth asking about it. Quiet when there is nothing to take, or it would be
            # a dialog after every read that he learned to dismiss without looking.
            w = self._patterns_window()
            if w is not None and w.lib is not None:
                w.offer_takeback()
            self._offer_song_file_fixes(files)

        def failed(msg):
            prog.close()
            self.give_deluge("songs")
            QMessageBox.warning(self, "Read Deluge", f"Couldn't read the Deluge.\n\n{msg}")
        if not self.take_deluge("songs"):
            QMessageBox.information(self, "Read Deluge", "Another section is using the Deluge. Try again in a moment.")
            prog.close()
            return
        run_job(Job(deluge.read, src, cache=dict(self.dl_cache), wants_progress=True), done, failed, progress)

    def sync_song(self, sid: str, again: bool = False):
        """The card's Sync button (spec 34.6): this one song, read off the Deluge there and then, and from 1.71
        the names it hasn't got written back.

        **The Deluge always wins** (Nigel, 19 Dec 2026: *what is on the deluge is the truth and should always
        win*), so it is read first, every time, and there is never a question to answer. Only then are names
        written, and only where the Deluge had nothing new to say."""
        s = self.studio.song(sid) if self.studio else None
        if s is None:
            return
        if not self.take_deluge("songs"):
            QMessageBox.information(self, "Sync", "Another section is using the Deluge. Try again in a moment.")
            return
        src = self._deluge_source()
        prog = self._sync_progress(f"Reading {s.label} from the Deluge…")

        def over():
            prog.close()
            self.give_deluge("songs")
            self.card.sync.setEnabled(True)

        def read_failed(msg):
            over()
            QMessageBox.warning(self, "Sync", f"Couldn't read the Deluge, so the card is as it was.\n\n{msg}")

        def read_done(res):
            got = None
            try:
                got = self._synced(sid, *res, last=False)
                new, did = self._names_for(sid, got[0]) if got else (b"", {})
            except Exception:
                over()
                raise
            if not got or not new:
                over()
                if got:
                    self._sync_over(sid, got[1])
                return
            prog.setLabelText(f"Writing names into {s.label} on the Deluge…")

            def write_failed(msg):
                over()
                if "SongMoved" in msg and not again:
                    self.sync_song(sid, again=True)             # saved in the meantime: start from the new one
                    return
                QMessageBox.warning(self, "Sync", "The card is up to date, but its names weren't written to the "
                                                  f"Deluge. The song there is as it was.\n\n{msg.split(': ', 1)[-1]}")
                self._sync_over(sid, got[1])

            def write_done(plan):
                over()
                self._names_written(sid, got, new, did, plan)
            run_job(Job(deluge.write_song, src, got[0], new, f"song {got[0].base}"), write_done, write_failed)
        run_job(Job(deluge.read_song, src, sid), read_done, read_failed)

    def _sync_progress(self, text):
        prog = QProgressDialog(text, None, 0, 0, self)
        prog.setWindowTitle("Sync")
        prog.setMinimumDuration(300)
        prog.setWindowModality(Qt.WindowModal)
        self.card.sync.setEnabled(False)
        return prog

    def _synced(self, sid: str, files, how, last: bool = True):
        """What a Sync read, put on the card. -> (the song file, what changed in words), or None when there was
        nothing to read. Apart from `sync_song` so it can be tested without a thread."""
        s = self.studio.song(sid)
        mine = deluge.songs_for(files, sid)
        if s is None:
            return None
        if not mine:
            QMessageBox.information(self, "Sync", f"{s.sid} isn't on the Deluge yet.\n\nSave the song there as "
                                    f"“{s.label}”, then press Sync again.")
            return None
        f = mine[0]
        if f.problem:
            QMessageBox.warning(self, "Sync", f"{f.base} can't be read, so the card is as it was.\n\n{f.problem}")
            return None
        self._notice_undo(s)
        said = deluge.apply(s, f, self.studio)
        s.save()
        # the list under TARGETS holds what the last whole read found: bring this song's line up to date in it
        if self.dl_files:
            paths = {x.path for x in files}
            self.dl_files = [x for x in self.dl_files if x.path not in paths] + files
            self.dl_cache.update({(x.path, x.size, x.mtime): x.data for x in files if x.data})
        self.studio.journal("sync", sid, how)
        if len(mine) > 1:
            said = said + [f"also on the Deluge: {', '.join(x.base for x in mine[1:])}"]
        if last:
            self._sync_over(sid, said)
        return f, said

    def _sync_over(self, sid, said, wrote: str = ""):
        """The end of a Sync: the card, the line at the foot of the window, and any pattern changes to take in."""
        s = self.studio.song(sid)
        if self.current == ("song", sid):
            self.card.show_card(s, self.studio)
        self.statusBar().showMessage(f"{s.label} is in step with the Deluge · "
                                     + (" · ".join(([wrote] if wrote else []) + said) or "nothing had changed"))
        w = self._patterns_window()
        if w is not None and w.lib is not None:
            w.offer_takeback(song=sid)

    def _names_for(self, sid, f):
        """-> (the song file with the card's names in it, what changed), or (b"", {}) when there is nothing to
        write."""
        from sm import grid
        from sm.instruments.deluge import names
        s = self.studio.song(sid)
        clips, tracks = grid.to_write(s)
        try:
            new, did = names.build(f.data, clips, tracks)
        except names.NamesError as e:
            log.warning("Names not written to %s: %s", f.base, e)
            QMessageBox.warning(self, "Sync", "The card is up to date, but its names weren't written to the Deluge: "
                                              f"{e}.\n\nNothing on the Deluge was changed.")
            return b"", {}
        return (new, did) if new != f.data else (b"", {})

    def _names_written(self, sid, got, new, did, plan):
        """After the write: keep the record, bring the card up to date from what was written, and say what to do
        next - the Deluge is still playing the song it had loaded."""
        from sm import grid
        from sm.patterns import send
        f, said = got
        s = self.studio.song(sid)
        rec = send.record(plan)
        rec["sync"] = sid
        w = self._patterns_window()
        if w is not None:
            w._save_history(rec)
        ln = plan.lines[0]
        if ln.result != "done":
            QMessageBox.warning(self, "Sync", "The card is up to date, but its names weren't written to the Deluge."
                                              f"\n\n{ln.result.split(': ', 1)[-1]}\n\nPatterns › History has the record.")
            self._sync_over(sid, said)
            return
        after = deluge.parse(new, f.path, len(new), time.time())
        grid.written(s, did, after.hash, rec["when"])
        deluge.apply(s, after, self.studio)
        s.save()
        if self.dl_files:
            self.dl_files = [x for x in self.dl_files if x.path != f.path] + [after]
        n = len(did["clips"]) + len(did["tracks"])
        what = f"{n} name{'' if n == 1 else 's'} written"
        self.studio.journal("names to the Deluge", sid, what)
        self._sync_over(sid, said, what)
        stay = grid.only_here(s)
        QMessageBox.information(
            self, "Sync", f"{what} to {f.base}.\n\nNow load {f.base} on the Deluge to see "
            f"{'it' if n == 1 else 'them'}. It is still playing the copy it had loaded, so any change you haven't "
            "saved there is lost when you load."
            + (f"\n\nOn the card only: {', '.join(stay)}. Its clips play in an earlier section too, and a clip "
               "holds one name." if stay else ""))

    def _last_write(self, s) -> dict | None:
        """The record of the last Sync that wrote to this song, while it can still be undone."""
        when = ((s.d.get("grid") or {}).get("wrote") or {}).get("when") if s else None
        w = self._patterns_window() if when else None
        return next((r for r in w._history() if r.get("when") == when), None) if w is not None else None

    def _notice_undo(self, s):
        """A Sync's write may have been undone from Patterns › History rather than from the card."""
        from sm import grid
        rec = self._last_write(s)
        if rec and rec.get("undone"):
            grid.undone(s)

    def undo_sync(self, sid: str):
        """Undo last Sync (spec 34.6): the song file as it was before its names were written."""
        s = self.studio.song(sid) if self.studio else None
        rec = self._last_write(s)
        if rec is None or rec.get("undone"):
            QMessageBox.information(self, "Undo last Sync", "The last Sync has already been undone.")
            return
        if QMessageBox.question(self, "Undo last Sync", f"Put {s.label} on the Deluge back as it was before the last "
                                "Sync wrote names into it?\n\nIf you have saved the song there since, it is left "
                                "alone.") != QMessageBox.Yes:
            return
        if not self.take_deluge("songs"):
            QMessageBox.information(self, "Undo last Sync", "Another section is using the Deluge. Try again in a moment.")
            return
        prog = self._sync_progress(f"Putting {s.label} back…")

        def over():
            prog.close()
            self.give_deluge("songs")
            self.card.sync.setEnabled(True)

        def done(steps):
            over()
            bad = [x["result"] for x in steps if x.get("result") != "done"]
            if bad or not steps:
                QMessageBox.information(self, "Undo last Sync", "The song on the Deluge was left as it is: "
                                        + (bad[0].split(": ", 1)[-1] if bad else "there was nothing to undo") + ".")
                return
            self._patterns_window()._mark_undone(rec["when"])
            self.studio.journal("sync undone", sid, "")
            self.sync_song(sid)                                 # and the card follows the song that came back

        def failed(msg):
            over()
            QMessageBox.warning(self, "Undo last Sync", f"The Deluge couldn't be reached.\n\n{msg}")
        run_job(Job(deluge.undo_song, self._deluge_source(), rec), done, failed)

    def _offer_song_file_fixes(self, files):
        """1.65: song files on the Deluge still named under an ID or a name the app has since changed.

        Before 1.65 Change genre and Rename moved a song's patterns on the card and left its SONG file alone,
        so a sketch that became ER01 was still ZZ03.XML and Read Deluge matched it to nothing. The history
        records every change, so the read can see which files are behind and offer to rename them. It says
        nothing when nothing is behind, which is what makes it safe to run after every read."""
        from sm.patterns import songmove
        names = [os.path.basename(f.path) for f in files]
        cards = {s.sid: s.name for s in self.studio.songs}
        moves = songmove.catch_up(names, self.studio.history(100000), cards)
        if not moves:
            return
        listed = "\n".join(f"• {frm} → {to}  ({why})" for frm, to, why in moves[:15])
        more = f"\n…and {len(moves) - 15} more" if len(moves) > 15 else ""
        if QMessageBox.question(self, "Song files on the Deluge",
                                f"{len(moves)} song file{'s' if len(moves) != 1 else ''} on the Deluge "
                                f"{'is' if len(moves) == 1 else 'are'} not yet named with the song's ID and "
                                f"name:\n\n"
                                f"{listed}{more}\n\nRename {'it' if len(moves) == 1 else 'them'} on the Deluge? "
                                "Undo is in Patterns › History.") != QMessageBox.Yes:
            return
        w = self._patterns_window()
        if w is None:
            QMessageBox.warning(self, APP_NAME, "Patterns couldn't be opened, so the Deluge can't be changed.")
            return

        def fixed(ok, msg):
            if not ok:
                QMessageBox.warning(self, APP_NAME, f"Not everything was renamed: {msg}")
            self.statusBar().showMessage(f"{msg}. Press Read Deluge to match them to their cards.")
        # Patterns reads PATTERNS straight after Songs reads SONGS (one Read Deluge, spec 11.4), so it may
        # still hold the Deluge when this answer comes back. Wait for it rather than report "busy".
        from PySide6.QtCore import QTimer
        tries = {"n": 0}

        def go():
            if w.reading and tries["n"] < 240:
                tries["n"] += 1
                QTimer.singleShot(250, go)
                return
            w.fix_song_files(moves, then=fixed)
        go()

    def read_mpc(self):
        """Read the MPC's projects and fill in each song's kit, instruments and samples (1.48).

        On a job, not inline. Twelve projects is twelve gzip files opened and parsed, and this section has
        twice shipped a read on the UI thread that Windows painted as "Not Responding" (Kits in 1.28.1, the
        MPC survey in 1.40). A read that finds no drive at all is quiet rather than an error: the MPC not
        being plugged in is the ordinary state, and nothing is written to a card unless a drive was found.
        """
        if not self.studio:
            return
        prog = QProgressDialog("Reading the MPC's projects…", None, 0, 0, self)
        prog.setWindowTitle("Read MPC")
        prog.setMinimumDuration(300)
        prog.setWindowModality(Qt.WindowModal)

        def progress(i, n, s):
            prog.setMaximum(n)
            prog.setValue(i)
            prog.setLabelText(f"Reading {s}…")

        def done(res):
            prog.close()
            self._mpc_read(*res)

        def failed(msg):
            prog.close()
            QMessageBox.warning(self, "Read MPC", f"Couldn't read the MPC.\n\n{msg}")
        run_job(Job(self._mpc_projects, wants_progress=True), done, failed, progress)

    def _mpc_projects(self, progress=None):
        """(places, projects) off the MPC. Runs on a job; opens the record once for every project."""
        from sm.kits.library import layout as KL
        from sm.kits.library import mpcprojects as MP
        from sm.kits.library import mpcrecord as MR
        places = MP.places()
        if not places:
            return [], []
        rec = MR.Record(KL.kits_root(self.studio.root)).load()
        return places, mpcsong.read_all(places, rec, progress)

    def _mpc_read(self, places, projects):
        """Put each song's own project on its card. Nothing is written when no drive was found."""
        if not places:
            self.statusBar().showMessage("No MPC found - plug the card in, or put the MPC in controller mode")
            return
        if not projects:
            # 1.48.1: this used to read "Read 0 projects", which is what "Read MPC is not working" looked
            # like. Where it looked is the whole of what the next step needs.
            where = ", ".join(folder for _label, folder in places)
            self.statusBar().showMessage(f"No MPC projects found. Looked in: {where}")
            return
        filled, said = [], 0
        for song in self.studio.songs:
            pr = mpcsong.for_song(song.sid, projects)
            words = mpcsong.apply(song, pr)
            song.save()
            if pr:
                filled.append(song.sid)
            said += len(words)
        self.studio.journal("read mpc", ",".join(filled), f"{len(projects)} projects")
        spare = [p.name for p in projects if not p.sid or not self.studio.song(p.sid)]
        self._fill_tree()
        self._show_current()
        pl = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
        self.statusBar().showMessage(f"Read {pl(len(projects), 'project')} from the MPC · "
                                     f"{pl(len(filled), 'card')} filled in · {len(spare)} with no card")

    def _deluge_read(self, files, how):
        self.dl_files = files
        self.dl_how = f"{how} {deluge.when_text(time.time())}"
        self.dl_read_at = deluge.when_text(time.time())
        self.dl_cache = {(f.path, f.size, f.mtime): f.data for f in files if f.data}
        self.studio.deluge_names = {os.path.basename(f.path) for f in files}
        filled = []
        for s in self.studio.songs:
            mine = deluge.songs_for(files, s.sid)
            if mine and not mine[0].problem:
                deluge.apply(s, mine[0], self.studio)
                s.save()
                filled.append(s.sid)
        self.studio.journal("read deluge", ",".join(filled), how)
        no_card = [f for f in files if not f.sid or not self.studio.song(f.sid)]
        self._fill_tree()
        self._show_current()
        self._pill()
        pl = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
        self.statusBar().showMessage(f"Read {pl(len(files), 'song')} from the Deluge ({how}) · "
                                     f"{pl(len(filled), 'card')} filled in · {len(no_card)} with no card")

    def _show_deluge(self):
        t = self.dl_table
        t.setRowCount(0)
        self.dl_title.setText(f"DELUGE › SONGS — {len(self.dl_files)} songs, read {self.dl_how}" if self.dl_files else
                              "DELUGE › SONGS — not read yet. Press Read Deluge.")
        for i, f in enumerate(sorted(self.dl_files, key=lambda f: f.path)):
            card = self.studio.song(f.sid) if f.sid else None
            prog = "; ".join(
                f"ch {m['channel']}: " + ("no program" if m["bank"] is m["sub"] is m["pgm"] is None else
                                          f"Bank {m['bank'] if m['bank'] is not None else 'NONE'} · "
                                          f"Sub {m['sub'] if m['sub'] is not None else 'NONE'} · "
                                          f"Pgm {m['pgm'] if m['pgm'] is not None else 'NONE'}") for m in f.midi)
            t.insertRow(i)
            for j, v in enumerate([f.base, card.label if card else ("problem: " + f.problem if f.problem else "no card"),
                                   deluge.when_text(f.mtime), len(f.samples), prog]):
                t.setItem(i, j, _ro(v, f.path if j == 0 else None))
        t.resizeColumnsToContents()
        self.stack.setCurrentIndex(3)

    def _dl_selected(self):
        rows = self.dl_table.selectionModel().selectedRows()
        if not rows:
            return None
        path = self.dl_table.item(rows[0].row(), 0).data(ROLE)
        return next((f for f in self.dl_files if f.path == path), None)

    def _dl_open(self, *_):
        f = self._dl_selected()
        if f and f.sid and self.studio.song(f.sid):
            self._go_song(f.sid)

    def _dl_file(self, path):
        return next((f for f in self.dl_files if f.path == path), None)

    def _dl_make_card(self):
        f = self._dl_selected()
        if not f:
            QMessageBox.information(self, "Make card", "Select a song on the Deluge first.")
            return
        self._make_card_from(f)

    def _make_card_from(self, f):
        if f.sid and self.studio.song(f.sid):
            self._go_song(f.sid)
            return
        if f.sid:                                          # named with an ID nobody has a card for
            code, _ = S.split_id(f.sid)
            s = self.studio._add(S.new(f.sid, f.base[len(f.sid):].strip(), genres.genre_for(code)))
        else:
            d = NewSongDialog(self, self.studio, name=f.base.title(), title=f"Make card for {f.base}")
            if d.exec() != QDialog.Accepted:
                return
            s = self.studio.new_song(d.code, d.name.text().strip() or f.base.title())
            QMessageBox.information(self, "Make card", f"{f.base} is now {s.sid}. On the Deluge, save the song again "
                                    f"as “{s.sid} {s.name}” so it stays tied to this card.")
        deluge.apply(s, f, self.studio)
        s.save()
        self._go_song(s.sid)

    # ------------------------------------------------------------------ inspector
    def _inspect(self, what):
        self._insp_item = what
        self.insp_pane.setVisible(bool(what) and self.stack.currentIndex() == 2)
        st = self.studio
        self.insp_open.hide(); self.insp_using.hide()
        if not what:
            self.insp_title.setText(""); self.insp.setText("")
            return
        kind, line = what
        s = self.card.card
        if kind == "sound":
            synth = line.get("synth")
            p = st.patch(line.get("origin", "")) if line.get("origin") else None
            name = st.name_of(line)
            self.insp_title.setText(f"{genres.synth_label(synth)} · {name}")
            rows = [("Preset", f"{p['id']} {p.get('name', '')}" if p else ("the song's own" if synth == "deluge" else "—")),
                    ("Type", p.get("type", "") if p else ""), ("Role", line.get("role", "")),
                    ("Plays in", ", ".join(s.section_label(x) for x in line.get("plays_in", [])))]
            if genres.SYNTHS.get(synth, {}).get("copies"):
                sl = st.slot_of(line)
                rows += [("Slot", S.slot_text(synth, sl) if sl else _instruments.get(synth).unplaced),
                         ("Program", S.program_text(synth, sl) if sl else "")]
            if p:
                others = [x.sid for x in st.songs_using(p["id"]) if x.sid != s.sid]
                rows.append(("Also in", ", ".join(others) or "no other song"))
                where = ", ".join(x.get("place", "") for x in p.get("slots") or [])
                if where:
                    rows.append(("Seen in", where + " (when Presets last read the synth)"))
                self.insp_open.setText("Open in Presets")
                self.insp_open.show(); self.insp_using.show()
            self.insp.setText("".join(f"<p><span style='color:{look.c('muted')}'>{k}</span><br>{v}</p>" for k, v in rows if v))
        else:
            smp = st.sample(line.get("id", "")) if line.get("id") else None
            self.insp_title.setText(smp.get("label") if smp else os.path.basename(line.get("path", "")))
            rows = [("On the Deluge card", line.get("path", ""))]
            if smp:
                rows += [("Type", smp.get("type", "")), ("Library file", smp.get("file", "")),
                         ("Also in", ", ".join(x.sid for x in st.songs_using(smp["id"]) if x.sid != s.sid) or "no other song")]
                self.insp_open.setText("Open in Samples")
                self.insp_open.show(); self.insp_using.show()
            else:
                rows.append(("", "Not in the sample library: keep it with Get from Deluge in Samples before the card is wiped."))
            self.insp.setText("".join(f"<p><span style='color:{look.c('muted')}'>{k}</span><br>{v}</p>" for k, v in rows if v))

    def _insp_open_app(self):
        if not self._insp_item:
            return
        kind, line = self._insp_item
        if kind == "sound" and line.get("origin"):
            self.open_patch(line["origin"])
        elif kind != "sound" and (line.get("id") or line.get("path")):
            self.open_sample(line.get("id") or "", line.get("path") or "")

    def _insp_using(self):
        if not self._insp_item:
            return
        kind, line = self._insp_item
        ident = line.get("origin") if kind == "sound" else line.get("id")
        if ident:
            self.search.setText(f"uses:{ident}")
            self.show_list(f"uses:{ident}", f"Songs using {self.studio.label_for(ident)}")

    # ------------------------------------------------------------------ the Patches section (spec 10)
    def _open_patch_db(self):
        """The Patches database: copied from the Patch Manager on the first start (spec 10.2), then opened once."""
        if self.patch_db is not None:
            return self.patch_db
        from sm import patchlinks
        from sm.patches.library.db import DB
        if patchlinks.needs_copy():
            while patchlinks.patch_manager_running():
                if QMessageBox.question(self, APP_NAME, "Presets is now part of Studio Manager. Close the Preset "
                                        "Manager, then press Retry to copy its library.\n\nCancel opens Presets "
                                        "later, without the copy.", QMessageBox.Retry | QMessageBox.Cancel) \
                        != QMessageBox.Retry:
                    return None
            try:
                n = patchlinks.copy_db()
                self._copied = n
                self.studio_note = (f"Presets: the Patch Manager's library was copied in ({n:,} presets). From now on "
                                    "use Presets here; the Patch Manager is kept only as a fallback.")
            except Exception as e:  # noqa: BLE001
                log.exception("copying the Patch Manager's database")
                QMessageBox.warning(self, APP_NAME, f"Couldn't copy the Patch Manager's library: {e}")
                return None
        try:
            self.patch_db = DB()
        except Exception as e:  # noqa: BLE001
            log.exception("opening the Presets database")
            QMessageBox.warning(self, APP_NAME, f"Couldn't open the preset library: {e}")
            self.patch_db = None
        if self.patch_db is not None and not self.patch_db.setting("library_root") and self.settings.get("studio_root"):
            lib = os.path.join(self.settings["studio_root"], "Patches")
            if os.path.isdir(lib):
                self.patch_db.set_setting("library_root", lib)
        return self.patch_db

    def _patches_window(self):
        if self.patches is not None:
            return self.patches
        if self._open_patch_db() is None:
            return None
        from sm import patchlinks
        from sm.patches.ui.main_window import MainWindow as PatchesWindow
        self.links = patchlinks.SongLinks(lambda: self.studio, self.open_song, self)
        self.links.db = self.patch_db
        w = PatchesWindow(self.patch_db, songs=self.links,
                          read_on_connect=lambda: bool(self.settings.get("read_synths_on_connect")),
                          open_kits=lambda: self.show_section("kits"))
        w.setWindowFlags(Qt.Widget)
        self.sections.addWidget(w)
        self.patches = w
        if getattr(self, "_copied", None) is not None:
            self._copied = None
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, w.scan)               # anything new on Drive since the Patch Manager last scanned
        return w

    def refresh_patterns_if_changed(self):
        """1.19 (Nigel, 2 Dec 2026: "Patterns that I just added are not appearing in the kit sheet"): a kit's
        page lists its genre's drum patterns out of studio.patterns, which is filled when Songs last read the
        folder. Patterns written while the app was running — by Claude into AI\\Claude, or by the Patterns
        section — were missing from the kit page until the next Rescan, because only Songs re-reads them.

        So the kit page asks for them, and they are read again only when the folder has actually changed:
        freshness.signature opens no files, and the .pmpat files are small."""
        st = self.studio
        if st is None:
            return
        try:
            sig = freshness.signature(st.patterns_dir)
        except OSError:
            return
        if sig == getattr(self, "_patterns_sig", None):
            return
        self._patterns_sig = sig
        try:
            st.read_patterns()
        except OSError as e:
            log.warning("Couldn't read the patterns again: %s", e)
            return
        log.info("Read the patterns again: %d", len(getattr(st, "patterns", {})))

    def _migrate(self, root: str):
        """Every one-time move on Drive, once (1.19.1, sm/migrations.py). Before anything reads a library, and
        free after the first time: the five moves used to walk Drive on every launch, and three of them only
        ran when the Patterns section was first opened even though Songs reads that folder at start-up."""
        if getattr(self, "_migrated", False) or migrations.done(self.settings):
            return
        self._migrated = True
        changed = migrations.run(self.settings, root)
        if changed:
            self.settings.save() if hasattr(self.settings, "save") else None
            for who in ("patterns", "patches", "samples", "kits"):
                self.mark_stale(who, why="a one-time move")

    def _effects_window(self):
        """The Effects section (1.62, spec 30): every outboard device's settings. Records only."""
        if self.effects is not None:
            return self.effects
        root = self.settings.get("studio_root")
        if not root:
            return None
        from sm.effects.ui import EffectsWindow
        w = EffectsWindow(root, hooks=self._effect_hooks())
        self.sections.addWidget(w)
        self.effects = w
        return w

    def _effect_hooks(self):
        class Hooks:
            def __init__(self, win):
                self.win = win

            def songs(self):
                st = self.win.studio
                return [(x.sid, x.label) for x in sorted(st.songs, key=lambda x: x.sid)] if st else []

            def song_of(self, sid):
                return self.win.studio.song(sid) if self.win.studio else None

            def card_changed(self, sid):
                if self.win.card.card is not None and self.win.card.card.sid == sid:
                    self.win.card.fill_effects()

            def delete(self, paths, labels):
                from sm.ui import delete_dialog as DD
                plan = DD.D.plan_files(self.win.settings["studio_root"], "Effects", paths, "Effects", labels)
                rec = DD.do_delete(self.win.effects, plan)
                return bool(rec and rec.moves)
        return Hooks(self)

    def effects_lib(self):
        """The Effects library for the card and the sheet — the section's own when it is open, so both agree."""
        if self.effects is not None:
            return self.effects.lib
        root = self.settings.get("studio_root")
        if not root:
            return None
        cached = getattr(self, "_fx_lib", None)
        if cached is None or cached.studio_root != root:
            from sm.effects import library as EL
            cached = self._fx_lib = EL.Library(root)
        return cached

    def _effects_action(self, act, s):
        """The card's Effects lines (1.62): open a device's setting, make the song's own copy, or go back to the
        studio default."""
        what, code = act.split(":", 1)
        lib = self.effects_lib()
        if lib is None or lib.device(code) is None:
            return
        from sm.effects import library as EL
        if what == "effects_open":
            cur = lib.for_song(s.d.get("effects"), code, s.sid)
            self.show_section("effects")
            if self.effects is not None:
                self.effects.show_setting(code, sid=cur.sid if cur.kind != "song" else None,
                                          song=s.sid if cur.kind == "song" else None)
        elif what == "effects_copy":
            cur = lib.for_song(s.d.get("effects"), code, s.sid)
            if cur.kind == "song":
                return
            try:
                lib.make_song_copy(cur, s.sid, s.label)
            except (FileExistsError, OSError) as e:
                if not isinstance(e, FileExistsError):
                    QMessageBox.warning(self, "Effects", f"Couldn't make the copy: {e}")
                    return
            EL.set_on_card(s, code, EL.SONG)
            s.save()
            lib.scan()        # 1.66.1: a copy already on Drive (made elsewhere) is only known once the folder is read
            self.card.fill_effects()
            self.statusBar().showMessage(f"{s.sid} has its own {lib.device(code).name} setting — "
                                         "change it in Effects")
        elif what == "effects_default":
            EL.set_on_card(s, code, None)
            s.save()
            self.card.fill_effects()

    def _kits_window(self):
        """The Kits section (1.14). It shares the Patches session, because only one section is on screen at a
        time, and it reads its folder straight from Drive — a kit.json is small."""
        if self.kits is not None:
            return self.kits
        root = self.settings.get("studio_root")
        if not root:
            return None
        from sm.kits.library import layout as KL
        from sm.kits.ui.main_window import MainWindow as KitsWindow
        patches = self._patches_window()                   # for the shared session; None only if its db won't open
        kroot = KL.kits_root(root)
        try:
            KL.make_library(kroot)
        except OSError as e:
            log.warning("Couldn't make the Kits folders: %s", e)
        w = KitsWindow(kroot, session=patches.session if patches else None, hooks=self._kit_hooks())
        w.setWindowFlags(Qt.Widget)
        self.sections.addWidget(w)
        self.kits = w
        w.scan()
        return w

    def _kit_hooks(self):
        """What the Kits section asks Studio Manager for: the drum patterns of a genre for a kit's Send demo,
        the song list, and the Deluge when it wants to read kits off it (1.25).

        `songs` was asked for by Grab from 1.17 and never supplied — `grab()` guards with hasattr, so its song
        list has been quietly empty ever since. It is here now, so a grabbed kit can be a song's too."""
        class Hooks:
            def __init__(self, win):
                self.win = win

            def songs(self):
                st = self.win.studio
                return [(x.sid, x.label) for x in sorted(st.songs, key=lambda x: x.sid)] if st else []

            # the Deluge, one section at a time — the same three the Patterns section uses
            def deluge_busy(self, who):
                return self.win.deluge_user not in (None, who)

            def take_deluge(self, who):
                return self.win.take_deluge(who)

            def give_deluge(self, who):
                self.win.give_deluge(who)

            # 1.63: Build MPC kit picks from the Samples library. The database is Samples' own (opened here
            # if Samples has never been shown this session); the root is where its files are.
            def sample_db(self):
                return self.win._open_sample_db()

            def samples_root(self):
                r = self.win.settings.get("studio_root")
                return os.path.join(r, "Samples") if r else ""

            def deluge_source(self):
                """'usb', or the card's drive when Settings points at one (1.28.1). Kits used to hardcode
                "usb", so a card in a reader was still read down the cable at about a second a file."""
                return self.win.settings.get("deluge", "usb")

            def patterns_for(self, genre):
                st = self.win.studio
                if st is None:
                    return []
                self.win.refresh_patterns_if_changed()
                pats = [p for p in getattr(st, "patterns", {}).values()
                        if (p.genre or "").lower() == (genre or "").lower()
                        and (p.part or "").lower() in ("drums", "perc")]
                return [(p.pid, p.name, p.path) for p in sorted(pats, key=lambda p: p.pid, reverse=True)]

            def add_genres(self, items):
                """Add genres to the list, through Studio's own path (1.34, for MPC genres).

                `items` is `{code: (genre, sub-genre)}` and may span several families — 1.35 adds Techno ›
                Classic and the Year family alongside Rap, so one button covers everything the mapping needs.

                `Studio.save_genres` is the only thing that may change this list: it checks the new table
                against the codes IDs already use, applies it everywhere, saves genres.json and journals
                what changed. Kits writing that file itself would skip every one of those and lose the race
                with Settings › Genres…, which holds the list in memory while it is open.
                """
                st = self.win.studio
                if st is None:
                    return ["No Studio folder is open."]
                table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS}
                for code, (fam, sub) in items.items():
                    table[code] = (fam, sub)
                return st.save_genres(table) or []

        return Hooks(self)

    def _picker_hooks(self):
        """Add sound…'s Play and Get from synth buttons (spec 10.4), both through the Patches section."""
        def audition(h):
            w = self._patches_window()
            return w.audition_hash(h) if w else "Presets couldn't be opened."

        def get(synth):
            w = self._patches_window()
            if w is None:
                return
            w.open_read("get", synth)
            if self.studio and self.patch_db is not None:
                from sm.patches.library import index as patch_index
                self.studio.patches = patch_index.build(self.patch_db)
        if self._open_patch_db() is None:
            return {}
        return {"audition": audition, "get_from_synth": get}

    def _rail(self, key):
        """Which section you are in: its button is checked, which look.py draws with a copper edge."""
        for k in ("songs", "patches", "patterns", "kits", "samples", "effects"):
            b = getattr(self, f"rail_{k}")
            b.setChecked(k == key)

    def _section_on_screen(self):
        cur = self.sections.currentWidget()
        return next((k for k, w in (("patches", self.patches), ("patterns", self.patterns), ("samples", self.samples),
                                    ("kits", self.kits), ("effects", self.effects))
                     if w is not None and cur is w), "songs")

    def show_section(self, key):
        if key == "effects":                           # 1.62: small JSON files, read straight from Drive
            w = self._effects_window()
            if w is None:
                self._rail(self._section_on_screen())
                return
            self.sections.setCurrentWidget(w)
            self._rail(key)
            w.scan()
            return
        if key in ("patches", "patterns", "kits", "samples"):
            w = {"patches": self._patches_window, "patterns": self._patterns_window,
                 "kits": self._kits_window, "samples": self._samples_window}[key]()
            if w is None:
                self._rail(self._section_on_screen())
                return
            self.sections.setCurrentWidget(w)
            self._rail(key)
            if key == "patches":
                # the section on screen gets the instruments: Samples hands back the Deluge
                for dev in ("deluge",):
                    if self.holders[dev] == "samples" and self.samples is not None and self.samples.release(dev):
                        self.give_device(dev, "samples")
                w.fill_tree(); w.refresh()
            elif key == "kits":
                # 1.14 had Samples hand the Syntakt back here; Kits needs no instrument of its own now (an MPC
                # kit is a file on a drive and a Deluge kit is read in its own job).
                w.scan()
            elif key == "samples":
                w.take_back()
                w._rows_gen += 1                       # 1.13.1: the list is drawn again from the database
                w._loop_filter_changed()               # (this calls _build_library_root and lists again)
            else:
                self._sync_pattern_settings()
                if w.lib is not None:
                    w._fill_tree(keep=True)            # Used in and the song counts follow the cards
            self._check_freshness(key)                 # 1.13.1: and read the folder again if it has changed
        else:
            was = self.sections.currentIndex() != 0
            self.sections.setCurrentIndex(0)
            self._rail("songs")
            if was:
                self.refresh_libraries()               # sounds kept or retyped in Patches, samples read in Samples

    # ------------------------------------------------------------------ keeping the sections in step (1.13.1)
    def section_root(self, key):
        """The folder a section reads: <Studio>\\Patches, \\Patterns or \\Samples."""
        root = self.settings.get("studio_root")
        return os.path.join(root, {"patches": "Patches", "patterns": "Patterns", "kits": "Kits",
                                   "samples": "Samples"}[key]) \
            if root else ""

    def mark_stale(self, *keys, why=""):
        """Something we just did wrote into these sections' folders, so they must read them again before they
        are shown. Called by the writers themselves (a song copy writes into all three), which is both cheaper
        and surer than hoping the dates give it away."""
        for k in keys:
            w = self.watch.get(k)
            if w is not None:
                w.mark(why or k)

    def _section_window(self, key):
        return {"patches": self.patches, "patterns": self.patterns, "kits": self.kits,
                "samples": self.samples}.get(key)

    def _rescan_section(self, key):
        """Ask a section to read its folder, the same way its own Rescan does."""
        w = self._section_window(key)
        if w is None:
            return
        log.info("%s: rereading its folder — something changed since it last looked", key)
        if key == "patches":
            w.scan()
        elif key == "patterns":
            w.scan(quiet=True)
        elif key == "kits":
            w.scan()
        else:
            w._scan_library(quiet=True)

    def _check_freshness(self, key):
        """Has this section's folder changed since the section last read it? Marked changes are known at once;
        anything else (Drive syncing from the other PC, a pack dropped in by hand) takes a look at the folder,
        which runs on a background thread so switching sections never waits for it."""
        watch = self.watch.get(key)
        if watch is None or self._section_window(key) is None:
            return
        watch.root = self.section_root(key)
        if watch.dirty:
            watch.settle()
            self._rescan_section(key)
            return
        if watch.last is None or self._freshness_busy or not watch.root:
            if watch.last is None and watch.root:
                self._freshness_busy = True            # the first look only records where things stand
                run_job(Job(freshness.signature, watch.root),
                        done=lambda sig, k=key: self._freshness_done(k, sig, rescan=False),
                        failed=lambda _e: setattr(self, "_freshness_busy", False))
            return
        self._freshness_busy = True
        run_job(Job(freshness.signature, watch.root),
                done=lambda sig, k=key: self._freshness_done(k, sig, rescan=True),
                failed=lambda _e: setattr(self, "_freshness_busy", False))

    def _freshness_done(self, key, sig, rescan):
        self._freshness_busy = False
        watch = self.watch.get(key)
        if watch is None:
            return
        changed = rescan and watch.last is not None and sig != watch.last
        watch.settle(sig)
        if changed:
            self._rescan_section(key)

    # ------------------------------------------------------------------ the Patterns section (spec 11)
    def _sync_pattern_settings(self):
        """The Patterns section takes its library folder and Deluge setting from Studio Manager's Settings."""
        ps = getattr(self, "pattern_settings", None)
        if ps is None or not self.settings.get("studio_root"):
            return
        lib = os.path.join(self.settings["studio_root"], "Patterns")
        changed = ps.get("library_root") != lib or ps.get("deluge") != self.settings.get("deluge", "usb")
        ps["library_root"], ps["deluge"], ps["first_run_done"] = lib, self.settings.get("deluge", "usb"), True
        ps.save()
        if changed and self.patterns is not None:
            self.patterns.scan()

    def _patterns_window(self):
        if self.patterns is not None:
            return self.patterns
        from sm import patchlinks
        if patchlinks.patterns_need_copy():
            while patchlinks.pattern_manager_running():
                if QMessageBox.question(self, APP_NAME, "Patterns is now part of Studio Manager. Close the Pattern "
                                        "Manager, then press Retry to copy its library.\n\nCancel opens Patterns "
                                        "later, without the copy.", QMessageBox.Retry | QMessageBox.Cancel) \
                        != QMessageBox.Retry:
                    return None
            try:
                n = patchlinks.copy_patterns()
                QMessageBox.information(self, APP_NAME, "Patterns: the Pattern Manager's ratings, tags, notes and Send "
                                        f"history were copied in ({n:,} rated or noted items). From now on use "
                                        "Patterns here; the Pattern Manager is kept only as a fallback.")
            except Exception as e:  # noqa: BLE001
                log.exception("copying the Pattern Manager's database")
                QMessageBox.warning(self, APP_NAME, f"Couldn't copy the Pattern Manager's library: {e}")
                return None
        from sm.patterns.settings import Settings as PSettings
        from sm.patterns.ui.main_window import MainWindow as PatternsWindow
        self.pattern_settings = PSettings.load()
        self.pattern_settings["first_run_done"] = True
        if self.settings.get("studio_root"):
            self.pattern_settings["library_root"] = os.path.join(self.settings["studio_root"], "Patterns")
        self.pattern_settings["deluge"] = self.settings.get("deluge", "usb")
        self.pattern_settings.save()
        w = PatternsWindow(self.pattern_settings, hooks=patchlinks.PatternHooks(self))
        w.setWindowFlags(Qt.Widget)
        self.sections.addWidget(w)
        self.patterns = w
        return w

    def open_pattern(self, pid):
        """A line of the card's Patterns list: show the pattern in Patterns."""
        w = self._patterns_window()
        if w is None:
            return
        self._remember_place()
        self.show_section("patterns")
        from PySide6.QtCore import QTimer

        def when_read(tries=40):                       # the section may still be reading its library
            if w.lib and not w.scanning:
                if not w.show_pattern_id(pid):
                    w.statusBar().showMessage(f"{pid} isn't in the pattern library.")
            elif tries:
                QTimer.singleShot(250, lambda: when_read(tries - 1))
        when_read()

    # ------------------------------------------------------------------ the Samples section (spec 12)
    def _open_sample_db(self):
        """The Samples database, if Samples has been opened here (so its data was copied); else None."""
        if self.sample_db is not None:
            return self.sample_db
        from sm.samples.settings import app_dir
        path = os.path.join(app_dir(), "library.db")
        if os.path.exists(path):
            try:
                from sm.samples.library.db import LibraryDB
                self.sample_db = LibraryDB(path)
            except Exception:  # noqa: BLE001
                log.exception("opening the Samples database")
        return self.sample_db

    def _samples_window(self):
        if self.samples is not None:
            return self.samples
        from sm import patchlinks
        if patchlinks.samples_need_copy():
            while patchlinks.sample_manager_running():
                if QMessageBox.question(self, APP_NAME, "Samples is now part of Studio Manager. Close the Sample "
                                        "Manager, then press Retry to copy its library.\n\nCancel opens Samples "
                                        "later, without the copy.", QMessageBox.Retry | QMessageBox.Cancel) \
                        != QMessageBox.Retry:
                    return None
            try:
                names = patchlinks.copy_samples()
                QMessageBox.information(self, APP_NAME, "Samples: the Sample Manager's library database, History "
                                        "(for Undo) and backups were copied in "
                                        f"({len(names)} items). Its caches fill again as needed, so the first USB "
                                        "read of the card is slow once more. From now on use Samples here; the "
                                        "Sample Manager is kept only as a fallback.")
            except Exception as e:  # noqa: BLE001
                log.exception("copying the Sample Manager's data")
                QMessageBox.warning(self, APP_NAME, f"Couldn't copy the Sample Manager's library: {e}")
                return None
        from sm.samples.settings import Settings as SSettings
        from sm.samples.ui.main_window import MainWindow as SamplesWindow
        ss = SSettings.load()
        if self.settings.get("studio_root"):
            ss["library_root"] = os.path.join(self.settings["studio_root"], "Samples")
        ss["first_run_done"] = True
        ss["last_card"] = self.settings.get("deluge") or "usb"     # 1.0.1: one Deluge setting for every section
        ss.save()
        w = SamplesWindow(ss, hooks=patchlinks.SampleHooks(self))
        w.setWindowFlags(Qt.Widget)
        self.sections.addWidget(w)
        self.samples = w
        self.sample_db = w.libdb
        if self.studio is not None:
            self.studio.sample_db = w.libdb
        return w

    def open_sample(self, sid, path=""):
        w = self._samples_window()
        if w is None:
            return
        self._remember_place()
        self.show_section("samples")
        if not w.show_sample(sid, path):
            QMessageBox.information(self, APP_NAME, f"{sid or path} isn't in the sample library"
                                    + (" or on the open card." if path else "."))

    # ------------------------------------------------------------------ the Deluge (11.3, 12.3)
    @property
    def deluge_user(self):
        return self.holders["deluge"]

    def take_device(self, dev, who) -> bool:
        """One section at a time. Samples, which keeps the Deluge open, hands it over when it can;
        the Patches session lets go while anyone else has it."""
        h = self.holders[dev]
        if h not in (None, who):
            if h == "samples" and self.samples is not None and self.samples.release(dev):
                self.holders[dev] = None
            else:
                return False
        self.holders[dev] = who
        if self.patches is not None:
            self.patches.session.pause(dev)
        return True

    def give_device(self, dev, who):
        if self.holders[dev] != who:
            return
        self.holders[dev] = None
        if self.patches is not None:
            self.patches.session.resume(dev)

    def take_deluge(self, who) -> bool:
        return self.take_device("deluge", who)

    def give_deluge(self, who):
        self.give_device("deluge", who)

    def _restore_place(self):
        last = style.ui_get("last") or {}
        if self.studio and last.get("song") and self.studio.song(last["song"]):
            self.current = ("song", last["song"])
            self._select_current_in_tree()
            self._show_current()
        if last.get("section") in ("patterns", "patches", "samples"):
            try:
                self.show_section(last["section"])
            except Exception:  # noqa: BLE001 — never let a remembered place stop the app opening
                log.exception("Couldn't reopen %s", last.get("section"))

    # ------------------------------------------------------------------ Back (1.2)
    def _remember_place(self):
        """Called before a jump to another section (a card's patch, a pattern's song …): Back returns here."""
        here = (self._section_on_screen(), self.current)
        if not self._back or self._back[-1] != here:
            self._back.append(here)
            del self._back[:-20]
        self.back_btn.setEnabled(True)

    def go_back(self):
        if not self._back:
            return
        key, cur = self._back.pop()
        self.back_btn.setEnabled(bool(self._back))
        self.show_section(key)
        if key == "songs" and cur:
            self.current = cur
            self._select_current_in_tree()
            self._show_current()

    def open_song(self, sid):
        if self._section_on_screen() != "songs" or self.current != ("song", sid):
            self._remember_place()
        self.show_section("songs")
        if self.studio and self.studio.song(sid):
            self.current = ("song", sid)
            self._select_current_in_tree()
            self._show_current()

    def open_patch(self, pid):
        w = self._patches_window()
        if w is None:
            return
        self._remember_place()
        self.show_section("patches")
        w.show_patch(pid)

    def closeEvent(self, e):
        if self.samples is not None and not self.samples.may_close():
            e.ignore()
            return
        self.card.stop_playback()
        style.ui_set("window", [self.width(), self.height()])
        style.ui_set("last", {"section": self._section_on_screen(),
                              "song": self.current[1] if self.current and self.current[0] == "song" else ""})
        if self.samples is not None:
            self.samples.shutdown()
        if self.patches is not None:
            self.patches.shutdown()
        if self.patterns is not None:
            self.patterns.shutdown()
        super().closeEvent(e)

    def _tree_menu(self, pos):
        it = self.tree.itemAt(pos)
        d = it.data(0, ROLE) if it else None
        if not d:
            return
        m = QMenu(self)
        if d[0] == "song":
            s = self.studio.song(d[1])
            m.addAction("Song sheet", lambda: (self._go_song(d[1]), self.song_sheet()))
            m.addAction("Make a song copy…", lambda: (self._go_song(d[1]), self.copy_song()))
            m.addAction("Rename…", lambda: self.rename_song(d[1]))            # 1.54
            m.addAction("Change genre…", lambda: self.change_genre(d[1]))      # 1.15
            m.addAction("Open the song's folder", lambda: open_folder(s.folder))
            m.addSeparator()
            m.addAction("Delete the song…", lambda: self.delete_song(d[1]))     # 1.30
        elif d[0] == "folder":
            m.addAction("Make card", lambda: (setattr(self, "current", tuple(d)), self._make_current()))
            m.addAction("Open the folder", lambda: open_folder(self.studio.folders[d[1]]))
        elif d[0] == "list" and len(d) > 3:
            def drop():
                lists = search.load_lists(self.studio)
                lists.pop(d[2], None)
                search.save_lists(self.studio, lists)
                self._fill_tree()
            m.addAction("Delete this smart list", drop)
        elif d[0] == "deluge":
            m.addAction("Read the Deluge again", self.read_deluge)
        if not m.isEmpty():
            m.exec(self.tree.viewport().mapToGlobal(pos))

    def set_deluge(self, where):
        """1.0.1: one Deluge setting ("usb" or the card's folder) for every section. Samples' Card box sets it too."""
        where = where or "usb"
        if self.settings.get("deluge") == where:
            return
        self.settings["deluge"] = where
        self.settings.save()
        self._sync_pattern_settings()
        self._pill()

    def open_settings(self):
        old = self.settings["studio_root"]
        old_deluge = self.settings.get("deluge")
        def samples_settings():
            w = self._samples_window()
            if w is not None:
                w._settings_dialog()
        def sample_types():
            w = self._samples_window()
            if w is not None:
                w._edit_type_list()
        def effect_devices():
            from sm.effects.devices_ui import DevicesDialog
            DevicesDialog(self, self.settings.get("studio_root", "")).exec()
            if self.effects is not None:
                self.effects.scan()
        extras = [("Samples — backups, conversion, audition…", samples_settings),
                  ("Samples — sample types…", sample_types),      # 1.28: the list is Nigel's to manage
                  ("Effects — devices…", effect_devices)]         # 1.62: so is the list of pedals
        if SettingsDialog(self, self.settings, extras=extras, genres_fn=self.edit_genres).exec() == QDialog.Accepted:
            self._pill()
            if self.settings["studio_root"] != old:
                self.current = None
                self.dl_files = []
            if self.settings.get("deluge") != old_deluge:
                self._sync_pattern_settings()
                if self.samples is not None:
                    self.samples.use_deluge(self.settings.get("deluge") or "usb")
            self.rescan()

    def edit_genres(self):
        """Settings › Genres… (1.1.3): the list is saved by the dialog's OK (Songs\\_Studio Manager\\genres.json)."""
        if self.studio is None:
            QMessageBox.information(self, "Genres", "Choose the Studio folder first.")
            return
        GenresDialog(self, self.studio).exec()

    def show_history(self):
        """1.0 (spec 13.3): Songs' history, and a button for each section's own History (with its Undo)."""
        lines = self.studio.history() if self.studio else []
        d = QDialog(self)
        d.setWindowTitle("History")
        d.resize(900, 500)
        v = QVBoxLayout(d)
        v.addWidget(QLabel("<b>Songs</b> — every card made or changed"))
        t = QPlainTextEdit("\n".join(lines) or "Nothing yet.")
        t.setReadOnly(True)
        v.addWidget(t)
        row = QHBoxLayout()
        row.addWidget(QLabel("With Undo:"))

        def go(fn):
            d.accept()
            fn()
        for text, fn in (("Deleted — what left the libraries…", self._deleted_history),   # 1.30
                         ("Patterns — sends to the Deluge…", self._patterns_history),
                         ("Samples — changes to the card…", self._samples_history)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=fn: go(f))
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(d.reject)
        v.addWidget(bb)
        d.exec()

    def _deleted_history(self):
        """History › Deleted (1.30): every delete, with Undo and Empty the trash."""
        from sm.ui.delete_dialog import DeletedDialog, SECTION
        root = self.settings.get("studio_root") or ""
        if not root:
            return

        def after_undo(libraries):
            self.mark_stale(*[SECTION[lib] for lib in libraries if lib in SECTION], why="an undone delete")
            self.rescan()

        DeletedDialog(self, root, after_undo).exec()

    def _patterns_history(self):
        w = self._patterns_window()
        if w is not None:
            self.show_section("patterns")
            w.show_history()

    def _samples_history(self):
        w = self._samples_window()
        if w is not None:
            self.show_section("samples")
            from sm.samples.ui.apply_dialog import HistoryDialog
            HistoryDialog(w, w).exec()

    def _open_spec(self):
        name = f"Studio_Manager_Spec_v{'.'.join(__version__.split('.')[:2])}.pdf"
        pdf = os.path.join(self.settings.get("studio_root") or "", "Software", "Studio Manager", name)
        if os.path.isfile(pdf):
            open_folder(pdf)
            return
        QMessageBox.information(self, APP_NAME, "The spec is in Google Drive: Studio → Software → Studio Manager → "
                                f"Studio_Manager_Spec_v{'.'.join(__version__.split('.')[:2])}.pdf")

    def _about(self):
        QMessageBox.about(self, APP_NAME, f"<b>{APP_NAME} {__version__}</b><br>Songs, Patterns, Presets and Samples."
                          "<br><br>"
                          f"Studio folder: {self.settings.get('studio_root')}<br>Logs: {log_dir()}<br>"
                          "Design: Studio → Software → Studio Manager → Studio_Manager_Spec_v"
                          f"{'.'.join(__version__.split('.')[:2])}.pdf")
