"""The Kits section (1.14, spec section 13): a library of kits, beside Patches and Samples rather than inside
either, because a kit can be made of samples, of patches, or of both (Nigel, 1 Dec 2026).

The window follows the other sections: the left pane is LIBRARY (by instrument, then genre), SOURCES (where each
kit came from) and SMART LISTS, with counts and no colour; the middle is the list of kits, every one with its ID;
choosing one opens its page — its rows, and what DRUMS-3 makes of them (ui/kitview.py).

It has no database of its own. A kit is a folder with a kit.json in it, and that file is small, so the library is
read from Drive each time rather than kept in a second place that could fall out of step.
"""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QToolButton,
                               QProgressDialog, QSizePolicy, QSplitter, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QToolBar, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from sm import genres as _genres
from sm.ui import style

from ..library import kits as K
from ..library import layout as L
from ..library import mpckits as MK
from ..library import mpcbuild as MB
from .kitview import KitView
from .mpckitview import MpcKitView
from .mpcnorm_ui import MpcNormMixin
from .mpcgenres_ui import MpcGenresMixin
from .mpcids_ui import MpcIdsMixin
from .mpcrename_ui import MpcRenameMixin
from .mpcprojects_ui import MpcProjectsMixin

log = logging.getLogger("sm.kits")


def _verdict(kit):
    """A kit's DRUMS-3 verdict, worked out once per call. Cheap: it is a walk over at most seventeen rows."""
    from ..library import delugekit as dk
    return dk.check(kit.rows)
APP = "Kits"
# 1.26: Slot and Instrument went with the Syntakt kits — a Deluge kit has no slot, and there is only one
# instrument left. Song is what a kit is actually filed by now.
# 1.39: State joins them, because an MPC kit's useful fact is whether it was normalized and
# how many voices it had no pad for. A Deluge kit has no such state and leaves the cell empty.
COLUMNS = ("ID", "Name", "Song", "Genre", "Source", "State")


class MainWindow(MpcNormMixin, MpcGenresMixin, MpcIdsMixin, MpcRenameMixin, MpcProjectsMixin,
                 QMainWindow):
    def __init__(self, root: str, session=None, hooks=None):
        super().__init__()
        self.root = root or ""                 # Studio\Kits
        self.session = session                 # kept for the shared MIDI session; the Deluge read uses the hooks
        self.hooks = hooks                     # sm.patchlinks.KitHooks: songs, open_song, patterns_for
        self.kits: list = []
        self.scope: dict = {}
        self.setWindowTitle(APP)

        tb = QToolBar(); tb.setMovable(False); self.addToolBar(tb)
        rescan = QAction("Reload library", self)
        rescan.setShortcuts(["F5", "Ctrl+R"])
        rescan.setToolTip("Read the Kits folder again (F5)")
        rescan.triggered.connect(lambda: self.scan())
        tb.addAction(rescan); self.addAction(rescan)
        self.read_act = QAction("Read kits from the Deluge\u2026", self)      # 1.25
        self.read_act.setToolTip("Read the kits you have saved on the Deluge's card and file the ones named "
                                 "after a song. Nothing on the Deluge is changed.")
        self.read_act.triggered.connect(lambda: self.read_from_deluge())
        # 1.64 (Nigel, 16 Dec 2026: the Syntakt standing in for the MPC). The Deluge kit that plays DRUMS-3
        # patterns on an outside drum machine - one row per voice, each sending that machine's note.
        self.drumkits_act = QAction("Deluge drum kits\u2026", self)
        self.drumkits_act.setToolTip("Write the Deluge kit that plays your DRUMS-3 patterns on the "
                                     "Tonverk, the MPC or the Syntakt. Shows the rows first; Undo puts back what was there.")
        self.drumkits_act.triggered.connect(lambda: self.deluge_drum_kits())
        # 1.33: the MPC is the studio's drum machine and sample player now (Nigel, 8 Dec 2026), so Kits has
        # a second instrument. This one does not read kits into the library — it rewrites the note map of
        # Akai's own programs in place (since 1.57 by moving the sounds onto DRUMS-3's pads), so a pattern
        # plays the right drum on every row.
        self.mpc_act = QAction("MPC kits\u2026", self)
        self.mpc_act.setToolTip("Normalize the MPC's drum programs to one note map, put an original back, or "
                                "check that an update hasn't undone it. Reads first; nothing is written until "
                                "you say so.")
        self.mpc_act.triggered.connect(lambda: self.mpc_kits())
        # 1.34: Akai's genre word mapped onto Nigel's own genres, one decision per word rather than per kit.
        # Deliberately before anything is minted or renamed - a correction here is free, a renamed kit is not.
        self.mpc_genres_act = QAction("MPC genres\u2026", self)
        self.mpc_genres_act.setToolTip("Say what Akai's genre words mean in your scheme. Saving this writes "
                                       "one list; no kit is renamed and no ID is minted.")
        self.mpc_genres_act.triggered.connect(lambda: self.mpc_genres())
        # 1.36: step 3 of the plan. The IDs come from the genres, so this sits after them on the toolbar
        # and refuses to run before they are set.
        self.mpc_ids_act = QAction("MPC kit IDs\u2026", self)
        self.mpc_ids_act.setToolTip("Give each MPC kit an ID from its genre. Shows the whole plan first, "
                                    "and renames nothing on the card.")
        self.mpc_ids_act.triggered.connect(lambda: self.mpc_ids())
        # 1.36 step 4: the one MPC action that touches the card's own layout, so it sits last and carries
        # its own plan, journal and undo.
        self.mpc_rename_act = QAction("Rename MPC kits\u2026", self)
        self.mpc_rename_act.setToolTip("Rename each MPC kit to its ID, with its _[TrackData] folder. "
                                       "Shows the plan first, and Undo puts it back.")
        self.mpc_rename_act.triggered.connect(lambda: self.mpc_rename())
        # 1.41, step 8 of the plan, and the only MPC action with nothing to press: a project embeds its own
        # copy of the program, so a kit normalized afterwards never reaches it, and the fix is on the
        # instrument. All this can do is say which project and which voices.
        self.mpc_projects_act = QAction("Check MPC projects…", self)
        self.mpc_projects_act.setToolTip("See which projects hold a kit saved before it was normalized. "
                                         "Reads only — nothing on the MPC is written.")
        self.mpc_projects_act.triggered.connect(lambda: self.check_projects())
        # 1.63 (spec section 31): kits Nigel builds himself, from the Samples library on DRUMS-3's pads, and the
        # two-way sync with the MPC. First on the toolbar's MPC half because it is the one he will use daily.
        self.new_kit_act = QAction("New MPC kit…", self)
        self.new_kit_act.setToolTip("Build a kit from your Samples library on DRUMS-3's seventeen pads, hearing "
                                    "each sample as you go. A library kit or a song's own.")
        self.new_kit_act.triggered.connect(lambda: self.new_kit())
        self.sync_act = QAction("Sync with MPC…", self)
        self.sync_act.setToolTip("Send the kits you built to the MPC, and bring back the ones you changed "
                                 "and saved there. Shows the plan first.")
        self.sync_act.triggered.connect(lambda: self.sync_kits())
        # 1 Jan 2027, the new look: eleven words in a row ran off the end of the toolbar. One button per instrument,
        # as in Presets; the two he uses daily stay out on their own.
        for text, acts in (("Deluge ▾", (self.read_act, self.drumkits_act)),
                           ("MPC ▾", (self.mpc_act, self.mpc_genres_act, self.mpc_ids_act, self.mpc_rename_act, None,
                                      self.mpc_projects_act))):
            b = QToolButton(); b.setText(text); b.setPopupMode(QToolButton.InstantPopup)
            m = QMenu(self); m.setToolTipsVisible(True)
            for a in acts:
                m.addAction(a) if a is not None else m.addSeparator()
            b.setMenu(m); tb.addWidget(b)
        tb.addAction(self.new_kit_act)
        tb.addAction(self.sync_act)
        tb.addSeparator()
        self.search = QLineEdit(); self.search.setPlaceholderText("Search — name, ID, song or genre")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        self.search.setMinimumWidth(280)
        tb.addWidget(self.search)
        spacer = QWidget(); spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        self.device_lbl = style.muted(QLabel(""))
        tb.addWidget(self.device_lbl)

        self.tree = QTreeWidget(); self.tree.setHeaderHidden(True)
        self.tree.itemSelectionChanged.connect(self._scope_changed)
        self.tree.itemDoubleClicked.connect(self._tree_opened)          # 1.33: TARGETS ▸ MPC
        self.tree.setMinimumWidth(240)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)          # 1.30: Delete…
        self.table.customContextMenuRequested.connect(self._table_menu)
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        style.table(self.table, name=1)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        # 1.19 (Nigel, 2 Dec 2026: "instead of opening the kit page it acts like a spreadsheet"): this was the
        # one table in the app without this line, so Qt's default triggers turned a double-click — or any
        # typing — into an inline cell editor.
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        # 1.39: sensible widths on a first open, and your own are kept from then on. The list grew a State
        # column and gained 454 MPC kits, so Name and Source clipping by default is no longer a small thing.
        for col, width in ((0, 86), (1, 230), (2, 70), (3, 140), (4, 180)):
            self.table.setColumnWidth(col, width)
        style.remember_columns(self.table, "kits.list")
        self.table.itemSelectionChanged.connect(self._row_chosen)
        # And opening on selection alone meant a row that was ALREADY selected did nothing when clicked, which
        # is every time you come back from a kit's page to the list and click the same kit again.
        self.table.cellClicked.connect(self._row_clicked)

        self.view = KitView(session, patterns_fn=self._patterns_for,
                            kits_fn=lambda: self.kits, root_fn=lambda: self.root)
        self.view.changed.connect(lambda: self.scan())

        listw = style.pane(QWidget()); lv = QVBoxLayout(listw); lv.setContentsMargins(0, 0, 0, 0); lv.setSpacing(0)
        head = QHBoxLayout(); head.setContentsMargins(9, 14, 18, 8)
        self.list_title = style.title(QLabel("All kits")); self.list_count = style.muted(QLabel(""))
        head.addWidget(self.list_title); head.addSpacing(8); head.addWidget(self.list_count, 1, Qt.AlignBottom)
        lv.addLayout(head)
        lv.addWidget(self.table, 1)
        self.mpcview = MpcKitView()            # 1.39: an MPC kit is a different page; see mpckitview.py
        self.center = QStackedWidget()
        self.center.addWidget(listw)           # 0: the list
        self.center.addWidget(self.view)       # 1: a Deluge kit's page
        self.center.addWidget(self.mpcview)    # 2: an MPC kit's page

        split = QSplitter()
        split.addWidget(self.tree); split.addWidget(self.center)
        split.setStretchFactor(1, 1); split.setSizes([240, 1000])
        box = QWidget(); bl = QHBoxLayout(box); bl.setContentsMargins(0, 0, 0, 0); bl.addWidget(split)
        self.setCentralWidget(box)
        self.statusBar().showMessage("")

    # ------------------------------------------------------------------ the library
    def _song_label(self, sid: str) -> str:
        """'PG04 Ember Gate' when the Studio knows the song, else just its ID."""
        if self.hooks and hasattr(self.hooks, "songs"):
            for s_id, label in (self.hooks.songs() or []):
                if s_id == sid:
                    return label or sid
        return sid

    def _patterns_for(self, genre: str) -> list:
        return self.hooks.patterns_for(genre) if self.hooks else []

    def scan(self, seed=True):
        """Read the Kits folder. `seed` is accepted and ignored since 1.26: the app ships no kits of its own
        any more, so there is nothing to lay down the first time."""
        if not self.root:
            self.kits = []
            self.fill_tree(); self.refresh()
            return
        try:
            self.kits = K.scan(self.root)
        except OSError as e:
            log.warning("Couldn't read the Kits folder: %s", e)
            self.kits = []
        # 1.39: the MPC's kits come from the normalization RECORD, not from a walk - an MPC kit is Akai's
        # single program file, so there is no folder to find. See library/mpckits.py.
        try:
            self.kits += MK.read(self.root)
        except (OSError, ValueError) as e:
            log.warning("Couldn't read the MPC kits: %s", e)
        try:                                          # 1.63: the kits built here, from MPC\Sources\User and Songs
            self.kits += MB.scan(self.root)
        except (OSError, ValueError) as e:
            log.warning("Couldn't read the built MPC kits: %s", e)
        self.fill_tree(); self.refresh()

    def read_from_deluge(self):
        """1.25 (Nigel: "read kits from the deluge and have them added to the kit library under a songs
        category"). Read-only on the Deluge's side: the card's KITS folder is listed and read, the plan is
        shown, and only then is anything written to Drive.

        **The read runs on a background job** (1.28.1). It used to run on the UI thread behind a wait
        cursor, so the window stopped answering Windows for as long as the whole transfer took — about
        twenty seconds on Nigel's card — and Windows painted "Not Responding" over a read that was working
        perfectly. His logs/frozen.txt has six watchdog dumps of exactly that, each one a kit read in
        progress. Kits was the only section that never used the shared job helper; now it does, with the
        progress dialog Songs' Read Deluge has always had."""
        from ..library import delugeread as dr
        from sm.ui.jobs import Job, run_job
        if not self.root:
            QMessageBox.information(self, APP, "Set your Studio folder in Settings first.")
            return
        if self.hooks and hasattr(self.hooks, "deluge_busy") and self.hooks.deluge_busy(APP):
            QMessageBox.information(self, APP, "Another section is using the Deluge. Finish there first.")
            return
        songs = self.hooks.songs() if (self.hooks and hasattr(self.hooks, "songs")) else []
        # The configured source, not a hardcoded "usb" (1.28.1): Songs has always read settings["deluge"],
        # and Kits ignored it, so a card sitting in a reader was still read the slow way down the cable.
        src = "usb"
        if self.hooks and hasattr(self.hooks, "deluge_source"):
            src = self.hooks.deluge_source() or "usb"
        took = bool(self.hooks and hasattr(self.hooks, "take_deluge") and self.hooks.take_deluge(APP))

        prog = QProgressDialog("Looking at the Deluge's kits…", None, 0, 0, self)
        prog.setWindowTitle("Read kits from the Deluge")
        prog.setMinimumDuration(300)
        prog.setWindowModality(Qt.WindowModal)

        def progress(i, n, name):
            prog.setMaximum(n)
            prog.setValue(i)
            prog.setLabelText(f"Reading {name}…")

        def release():
            if took and self.hooks and hasattr(self.hooks, "give_deluge"):
                self.hooks.give_deluge(APP)

        def work(progress=None):
            """Over USB, and if the Deluge doesn't answer, a card in a reader — the fallback this has always
            had, now off the UI thread with it."""
            try:
                return dr.read(src, progress, songs=songs)
            except (OSError, ValueError, RuntimeError) as e:
                if src != "usb":
                    raise
                cards = __import__("sm.patterns.deluge", fromlist=["x"]).find_cards()
                if not cards:
                    raise RuntimeError(f"The Deluge didn't answer, and there is no card in a reader "
                                       f"either.\n\n{e}") from e
                return dr.read(cards[0], progress, songs=songs)

        def failed(msg):
            prog.close()
            release()
            QMessageBox.warning(self, APP, f"The kits couldn't be read.\n\n{msg}")

        def done(res):
            prog.close()
            release()
            self._kits_were_read(res, songs)

        run_job(Job(work, wants_progress=True), done=done, failed=failed, progress=progress)

    def deluge_drum_kits(self):
        """Kits › Deluge drum kits… (1.64): see and write the Deluge kit for the Tonverk, the MPC or the Syntakt."""
        from .drumkits_ui import DelugeKitsDialog
        if not self.root:
            QMessageBox.information(self, APP, "Set your Studio folder in Settings first.")
            return
        DelugeKitsDialog(self, self.root, self.hooks).exec()

    def _kits_were_read(self, res, songs):
        """Back on the UI thread with what the read found: show the plan, then file what was ticked."""
        from PySide6.QtWidgets import QApplication
        from .readkits import ReadKitsDialog
        found, how = res
        if not found:
            QMessageBox.information(self, APP, "The Deluge has no saved kits: its KITS folder is empty.")
            return
        dlg = ReadKitsDialog(self, found, how, songs=songs)
        # QDialog.Accepted is on the CLASS, not on an instance: `dlg.Accepted` raises AttributeError in
        # PySide6, and it does it after the dialog closes, so the whole read is thrown away at the last
        # step. Every other dialog in the app spells it QDialog.Accepted; this one did not (1.26.1).
        if dlg.exec() != QDialog.Accepted:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            kept, failed = dlg.file_them(self.root)
        finally:
            QApplication.restoreOverrideCursor()
        self.scan()
        if failed:
            QMessageBox.warning(self, APP, "Some kits couldn't be filed:\n\n"
                                + "\n".join(f"{n}: {why}" for n, why in failed))
        said = f"Kept {len(kept)} kit{'' if len(kept) == 1 else 's'} from the Deluge"
        if len(kept) == 1 and not self.show_kit_id(kept[0].kid):
            self.refresh()
        self.statusBar().showMessage(said)

    def kit_by_id(self, kid: str):
        return next((k for k in self.kits if k.kid == kid), None)

    # ------------------------------------------------------------------ the left pane
    def fill_tree(self):
        keep = self.scope
        self.tree.blockSignals(True); self.tree.clear()

        def head(text, key, tip=""):
            it = style.tree_head(self.tree, text)
            it.setData(0, Qt.UserRole, {"header": key})
            if tip:
                it.setToolTip(0, tip)
            return it

        lib = head("LIBRARY", "library")
        allit = QTreeWidgetItem([f"All kits  ({len(self.kits):,})"]); allit.setData(0, Qt.UserRole, {})
        lib.addChild(allit)
        for synth in L.SYNTHS:
            mine = [k for k in self.kits if k.synth == synth]
            si = QTreeWidgetItem([f"{L.SYNTH_LABEL[synth]}  ({len(mine):,})"])
            si.setData(0, Qt.UserRole, {"synth": synth})
            lib.addChild(si)
            fams = {}
            for k in mine:
                fams.setdefault(k.family or "No genre yet", []).append(k)
            for fam, ks in sorted(fams.items()):
                fi = QTreeWidgetItem([f"{fam}  ({len(ks)})"])
                fi.setData(0, Qt.UserRole, {"synth": synth, "family": fam})
                si.addChild(fi)
            si.setExpanded(keep.get("synth") == synth or len(L.SYNTHS) == 1)

        src = head("SOURCES  🔒", "sources", "Where each kit came from. The app never edits these folders; it only "
                                             "adds what you save off the synth and what Claude writes.")
        for synth in L.SYNTHS:
            kinds = {}
            for k in self.kits:
                if k.synth == synth:
                    kinds.setdefault((k.kind, k.who), []).append(k)
            if not kinds:
                continue
            si = QTreeWidgetItem([L.SYNTH_LABEL[synth]]); si.setData(0, Qt.UserRole, {"header": "sources"})
            src.addChild(si)
            for (kind, who), ks in sorted(kinds.items()):
                label = ks[0].source_label or "Elsewhere"
                ti = QTreeWidgetItem([f"{label}  ({len(ks)})"])
                ti.setData(0, Qt.UserRole, {"synth": synth, "kind": kind, "who": who})
                si.addChild(ti)
            si.setExpanded(True)

        # 1.26: TARGETS was eight banks of sixteen slots. A Deluge kit has no slot and belongs
        # to a song, so what hangs under DELUGE is the songs the kits were read for — which is how they are
        # filed on Drive, and still answers the question TARGETS asks in every section: what is on the device.
        by_song = K.by_song(self.kits)
        tg = head("TARGETS", "targets", "The kits read from the Deluge, by the song they were built for")
        ti = QTreeWidgetItem(["DELUGE" + (f"  ({sum(len(v) for v in by_song.values())})" if by_song
                                          else "  (nothing read yet)")])
        ti.setData(0, Qt.UserRole, {"synth": "deluge"} if by_song else {"header": "targets"})
        tg.addChild(ti)
        if not by_song:
            ti.setFlags(Qt.ItemIsEnabled)
        for sid in sorted(by_song):
            it = QTreeWidgetItem([f"{self._song_label(sid)}  ({len(by_song[sid])})"])
            it.setData(0, Qt.UserRole, {"song": sid})
            ti.addChild(it)
        ti.setExpanded(True)
        # 1.33: the MPC hangs here too, and it is a different kind of target — nothing of Akai's is read into
        # the library, so the row opens the dialog that is the feature. 1.39 gives it the count the record
        # knows, which is how many kits the app has normalized; whether the card still agrees is the dialog's
        # question, not this tree's.
        mpc = [k for k in self.kits if k.synth == MK.SYNTH]
        mi = QTreeWidgetItem([f"MPC  ({len(mpc):,})" if mpc else "MPC"])
        mi.setData(0, Qt.UserRole, {"header": "targets", "opens": "mpc"})
        mi.setToolTip(0, "The MPC's own drum programs. Double-click to normalize, revert or check them.")
        tg.addChild(mi)

        sh = head("SMART LISTS", "smart")
        for label, key, tip in (("In a song", "insong", "Deluge kits read for one song"),
                                ("In no song", "nosong", "Deluge kits that are not a song's"),
                                ("Not in DRUMS-3", "offstandard",
                                 "Deluge kits with rows that DRUMS-3 doesn't agree with"),
                                ("Thin kits", "thin",
                                 "MPC kits with fewer than five voices — not enough for a basic beat"),
                                ("No ID yet", "noid", "MPC kits with no genre, so no ID and no rename"),
                                ("Problems", "problem", "Folders whose kit.json wouldn't read")):
            n = len(self._filter({"smart": key}))
            it = QTreeWidgetItem([f"{label}  ({n:,})"]); it.setToolTip(0, tip)
            it.setData(0, Qt.UserRole, {"smart": key})
            sh.addChild(it)
        self.tree.blockSignals(False)
        self._reselect(keep)

    def _reselect(self, scope):
        def walk(it):
            if (it.data(0, Qt.UserRole) or {}) == scope:
                self.tree.blockSignals(True); self.tree.setCurrentItem(it); self.tree.blockSignals(False)
                return True
            return any(walk(it.child(i)) for i in range(it.childCount()))
        for i in range(self.tree.topLevelItemCount()):
            if walk(self.tree.topLevelItem(i)):
                return

    def _tree_opened(self, item, _col=0):
        """A tree row that does something when opened rather than just filtering the list (1.33).

        Matched on the row's own data, not its text: 1.39 put a count after "MPC", and a label is not an
        identity — the same mistake, in miniature, that keying a record on a pack's title was.
        """
        d = (item.data(0, Qt.UserRole) if item is not None else None) or {}
        if d.get("opens") == "mpc":
            self.mpc_kits()

    def _scope_changed(self):
        it = self.tree.currentItem()
        d = (it.data(0, Qt.UserRole) if it else None) or {}
        if d.get("header"):
            return
        self.scope = d
        self.center.setCurrentIndex(0)
        self.refresh()

    # ------------------------------------------------------------------ the list
    def _filter(self, scope=None) -> list:
        s = scope if scope is not None else self.scope
        out = self.kits
        if s.get("synth"):
            out = [k for k in out if k.synth == s["synth"]]
        if s.get("family"):
            out = [k for k in out if (k.family or "No genre yet") == s["family"]]
        if s.get("song"):
            out = [k for k in out if k.song == s["song"]]
        if s.get("kind"):
            out = [k for k in out if k.kind == s["kind"] and (k.who or "") == (s.get("who") or "")]
        smart = s.get("smart")
        # 1.39: the first three ask a question only a Deluge kit can answer - it is read off the card and
        # belongs to a song, and DRUMS-3 is judged from its rows. An MPC kit has no rows and no song, so it
        # is not "in no song" or "not in DRUMS-3"; it is simply out of scope, and saying so keeps 453 kits
        # from swamping a list that is about the Deluge.
        if smart == "insong":
            out = [k for k in out if k.synth == "deluge" and k.kind == "songs"]
        elif smart == "nosong":
            out = [k for k in out if k.synth == "deluge" and k.kind != "songs"]
        elif smart == "offstandard":
            out = [k for k in out if k.synth == "deluge" and not k.problem and not _verdict(k).ok]
        elif smart == "problem":
            out = [k for k in out if k.problem]
        elif smart == "thin":
            out = [k for k in out if getattr(k, "thin", False)]
        elif smart == "noid":
            out = [k for k in out if k.synth == "mpc" and not k.kid]
        q = self.search.text().strip().lower() if scope is None else ""
        if q:
            out = [k for k in out if q in f"{k.kid} {k.name} {k.who} {k.genre} {k.pack_id if k.synth == 'mpc' else ''}".lower()]
        return out

    def refresh(self):
        rows = self._filter()
        self.rows = rows
        self.table.setRowCount(len(rows))
        for i, k in enumerate(rows):
            cells = (k.kid or "—", getattr(k, "short", k.name) + ("  ⚠" if k.problem else ""), k.song,
                     _genres.label(k.code) if k.code else "", k.source_label,
                     getattr(k, "state", ""))
            for c, text in enumerate(cells):
                self.table.setItem(i, c, QTableWidgetItem(text))
        it = self.tree.currentItem()
        said = (it.text(0).split("  (")[0] if it is not None and self.scope else "") or "All kits"
        if self.scope.get("family") or self.scope.get("kind"):
            said = f"{L.SYNTH_LABEL.get(self.scope.get('synth'), '')} · {said}".strip(" ·")
        self.list_title.setText(said)
        self.list_count.setText(style.plural(len(rows), "kit") + (" found" if self.search.text().strip() else ""))
        self.statusBar().showMessage(style.plural(len(rows), "kit") + " shown"
                                     + (f" of {len(self.kits):,}" if len(rows) != len(self.kits) else ""))

    # ---------------------------------------------------------------- delete (1.30)
    def _selected_kits(self) -> list:
        out = []
        for ix in (self.table.selectionModel().selectedRows() if self.table.selectionModel() else []):
            if ix.row() < len(self.rows) and self.rows[ix.row()] not in out:
                out.append(self.rows[ix.row()])
        return out

    def _table_menu(self, pos):
        kits = self._selected_kits()
        if not kits:
            return
        m = QMenu(self)
        built = [k for k in kits if getattr(k, "built", False)]
        if len(kits) == 1 and built:                    # 1.63
            m.addAction("Edit kit…", lambda: self.edit_kit(built[0]))
            m.addAction("Send to MPC", lambda: self.send_kit(built[0]))
        if len(kits) == 1 and kits[0].synth == MK.SYNTH:
            m.addAction("Make a song copy…", lambda: self.song_copy(kits[0]))
            m.addSeparator()
        # 1.39: an MPC kit is Akai's program on the card, and the app never removes one - Revert in
        # MPC kits… is what puts a kit back, and that restores contents rather than taking anything away.
        # 1.63: a kit BUILT here is the app's own work, and goes through the library's trash like any other.
        if any(k.synth == MK.SYNTH and not getattr(k, "built", False) for k in kits):
            act = m.addAction("Delete from the library…")
            act.setEnabled(False)
            act.setToolTip("An MPC kit is Akai's own file on the card; use Revert in MPC kits… instead")
        else:
            m.addAction(f"Delete {len(kits)} from the library…" if len(kits) > 1
                        else "Delete from the library…", lambda: self._delete_kits(kits))
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _delete_kits(self, kits):
        """A kit is a folder of its own, so there is nothing to purge from a database: the library is read from
        Drive. A factory kit, and a kit in a pack you bought, come back on the confirmation with their reason."""
        from sm.ui import delete_dialog as DD
        sroot = DD.studio_root(self)
        if not sroot:
            return
        paths = []
        for k in kits:
            paths += [p for p in getattr(k, "paths", []) if os.path.exists(p)] or ([k.folder] if k.folder else [])
        plan = DD.D.plan_files(sroot, "Kits", paths, what="Kits")
        plan.title = kits[0].label if len(kits) == 1 else f"{len(kits):,} kits"
        if DD.do_delete(self, plan):
            self.scan()

    def _row_chosen(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return
        kit = self.rows[rows[0].row()] if rows[0].row() < len(self.rows) else None
        if kit is None:
            return
        if kit.problem:
            QMessageBox.information(self, APP, f"{kit.label} can't be read:\n\n{kit.problem}\n\n{kit.folder}")
            return
        self.show_kit(kit)

    def _row_clicked(self, row: int, _col: int = 0):
        kit = self.rows[row] if 0 <= row < len(self.rows) else None
        if kit is not None:
            self.show_kit(kit)

    def show_kit(self, kit):
        """A Deluge kit's page shows its rows; an MPC kit has none, so it gets its own page.

        Routing on `synth` rather than on whether `rows` happens to be empty: a Deluge kit with no rows is a
        kit the app failed to read and should say so on its own page, not be quietly shown as an MPC one.
        """
        if getattr(kit, "built", False):              # 1.63: a built kit's page IS its builder
            self.edit_kit(kit)
            return
        if kit.synth == MK.SYNTH:
            self.mpcview.show_kit(kit, notes=self._mpc_notes(), kits_root=self.root)
            self.center.setCurrentIndex(2)
            return
        self.view.show_kit(kit)
        self.center.setCurrentIndex(1)

    def _mpc_notes(self) -> dict:
        """voice -> note for the MPC standard, read once and kept; Nigel's standards.json reaches it."""
        from ..library import mpcnorm as N
        try:
            return N.notes_of_standard()
        except (OSError, ValueError, KeyError) as e:
            log.warning("Couldn't read the MPC standard: %s", e)
            return {}

    def show_kit_id(self, kid: str) -> bool:
        kit = self.kit_by_id(kid)
        if kit is None:
            return False
        self.show_kit(kit)
        return True

    # ------------------------------------------------------------------ building kits (1.63)
    def _sample_db(self):
        return self.hooks.sample_db() if (self.hooks and hasattr(self.hooks, "sample_db")) else None

    def _samples_root(self) -> str:
        return self.hooks.samples_root() if (self.hooks and hasattr(self.hooks, "samples_root")) else ""

    def _songs(self) -> list:
        return self.hooks.songs() if (self.hooks and hasattr(self.hooks, "songs")) else []

    def _open_builder(self, **kw):
        """Non-modal, so the click that opened it cannot open it a second time, and Samples' player keeps going
        while it is up. One builder at a time."""
        from .mpcbuild_ui import BuildDialog
        if getattr(self, "_builder", None) is not None and self._builder.isVisible():
            self._builder.raise_(); self._builder.activateWindow()
            return self._builder
        if self._sample_db() is None:
            QMessageBox.information(self, APP, "The Samples library hasn't been read on this PC yet. Open "
                                    "Samples once, then build the kit here.")
        dlg = BuildDialog(self, self.root, sample_db=self._sample_db(), samples_root=self._samples_root(), **kw)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.destroyed.connect(lambda *_: (setattr(self, "_builder", None), self.scan()))
        self._builder = dlg
        dlg.show()
        return dlg

    def new_kit(self, kind: str = "user", song: str = ""):
        from .mpcbuild_ui import NewKitDialog
        if not self.root:
            QMessageBox.information(self, APP, "Set your Studio folder in Settings first.")
            return None
        dlg = NewKitDialog(self, self._songs(), kind=kind, song=song)
        if dlg.exec() != QDialog.Accepted:
            return None
        return self._open_builder(new=dlg.result_dict())

    def edit_kit(self, kit):
        if getattr(self, "_builder", None) is not None and self._builder.isVisible() \
                and self._builder.program == kit.program:
            self._builder.raise_()
            return self._builder
        return self._open_builder(program=kit.program)

    def song_copy(self, kit):
        """Make a song copy… of any MPC kit: the builder opens on a copy named for the song, its pads filled
        from the kit. An Akai kit is read off the card, so the card has to be here for one of those."""
        from .mpcbuild_ui import NewKitDialog
        if getattr(kit, "built", False):
            src = kit.program
        else:
            from .mpcbuild_ui import mpc_card
            from ..library import mpcnorm as N
            card = mpc_card()
            # the record's key is the pack's identifier and the file name - the one thing that tells apart
            # the 32 kits Akai ships under the same name in two packs (1.36)
            src = N.program_keys(card).get(kit.key, "") if card else ""
            if not src:
                QMessageBox.information(self, APP, f"{kit.label} is on the MPC's card, which isn't here. "
                                        "Put the MPC in controller mode and try again.")
                return None
        try:
            start = MB.from_kit(src)
        except MB.BuildError as e:
            QMessageBox.warning(self, APP, f"{kit.label} can't be copied:\n\n{e}")
            return None
        bare = kit.name
        for pre in (kit.kid, kit.song):
            if pre and bare.startswith(pre):
                bare = bare[len(pre):].strip()
        dlg = NewKitDialog(self, self._songs(), kind="songs", name=bare)
        dlg.lib.setEnabled(False)
        if dlg.exec() != QDialog.Accepted:
            return None
        return self._open_builder(new=dlg.result_dict(), start=start)

    def send_kit(self, kit):
        from .mpcbuild_ui import mpc_card
        root = mpc_card()
        if not root:
            QMessageBox.information(self, APP, "The MPC's card isn't here. Put the MPC in controller mode — it "
                                    "must be the card Samples has set up.")
            return
        try:
            MB.send(self.root, kit, root)
        except (MB.BuildError, OSError) as e:
            QMessageBox.warning(self, APP, f"{kit.label} couldn't be sent.\n\n{e}")
            return
        self.scan()
        self.statusBar().showMessage(f"Sent {kit.label} to the MPC's {MB.CARD_DIR} folder. A project keeps its "
                                     "own copy: load the kit into it again on the MPC.")

    def sync_kits(self):
        """Look on a job (fingerprinting reads every kit), then show the plan, then do only what was ticked."""
        from sm.ui.jobs import Job, run_job
        from .mpcbuild_ui import SyncDialog, do_sync, mpc_card
        if not self.root:
            return
        card_root = mpc_card()
        songs = self._songs()
        prog = QProgressDialog("Looking at the MPC…", None, 0, 0, self)
        prog.setWindowTitle("Sync with MPC"); prog.setMinimumDuration(200); prog.setWindowModality(Qt.WindowModal)

        def work():
            return MB.plan_sync(self.root, MB.mpc_places(card_root), songs=songs)

        def failed(msg):
            prog.close()
            QMessageBox.warning(self, APP, f"The MPC couldn't be read.\n\n{msg}")

        def done(lines):
            prog.close()
            if not lines:
                QMessageBox.information(self, APP, "There are no built kits yet, and nothing on the MPC named "
                                        "for a song. New MPC kit… makes one.")
                return
            dlg = SyncDialog(self, lines, card_root)
            if dlg.exec() != QDialog.Accepted:
                return
            said = do_sync(self.root, dlg.chosen(), card_root, dict(songs))
            self.scan()
            if said:
                QMessageBox.information(self, APP, "\n".join(said))

        run_job(Job(work), done=done, failed=failed)

    # ------------------------------------------------------------------ Studio Manager asks for these
    def set_root(self, root: str):
        if os.path.normpath(root or "") != os.path.normpath(self.root or ""):
            self.root = root or ""
            self._seeded = False
            self.scan()

    def shutdown(self):
        pass
