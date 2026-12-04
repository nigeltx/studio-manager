"""The Kits section (1.14, spec section 13): a library of kits, beside Patches and Samples rather than inside
either, because a kit can be made of samples, of patches, or of both (Nigel, 1 Dec 2026).

The window follows the other sections: the left pane is LIBRARY (by instrument, then genre), SOURCES (where each
kit came from) and SMART LISTS, with counts and no colour; the middle is the list of kits, every one with its ID;
choosing one opens its page — the guide, the twelve tracks, and everything you do with the Syntakt (ui/kitview.py).

It has no database of its own. A kit is a folder with a kit.json in it, and that file is small, so the library is
read from Drive each time rather than kept in a second place that could fall out of step.
"""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QSizePolicy, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QToolBar,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from sm import genres as _genres
from sm.ui import style

from ..library import kits as K
from ..library import layout as L
from .kitview import KitView

log = logging.getLogger("sm.kits")
APP = "Kits"
COLUMNS = ("ID", "Name", "Slot", "Genre", "Instrument", "Source")


class MainWindow(QMainWindow):
    def __init__(self, root: str, session=None, hooks=None):
        super().__init__()
        self.root = root or ""                 # Studio\Kits
        self.session = session                 # the MIDI session, shared with Patches (the Syntakt is one port)
        self.hooks = hooks                     # sm.patchlinks.KitHooks: songs, open_song, patterns_for
        self.kits: list = []
        self.scope: dict = {}
        self._seeded = False
        self.setWindowTitle(APP)

        tb = QToolBar(); tb.setMovable(False); self.addToolBar(tb)
        rescan = QAction("Rescan", self)
        rescan.setShortcuts(["F5", "Ctrl+R"])
        rescan.setToolTip("Read the Kits folder again (F5)")
        rescan.triggered.connect(lambda: self.scan())
        tb.addAction(rescan); self.addAction(rescan)
        self.grab_act = QAction("Grab from the Syntakt…", self)      # 1.17
        self.grab_act.setToolTip("Read whatever pattern is selected on the Syntakt and keep it as a kit. "
                                 "Nothing on the Syntakt is changed.")
        self.grab_act.triggered.connect(lambda: self.grab_from_syntakt())
        tb.addAction(self.grab_act)
        self.read_act = QAction("Read kits from the Deluge\u2026", self)      # 1.25
        self.read_act.setToolTip("Read the kits you have saved on the Deluge's card and file the ones named "
                                 "after a song. Nothing on the Deluge is changed.")
        self.read_act.triggered.connect(lambda: self.read_from_deluge())
        tb.addAction(self.read_act)
        self.search = QLineEdit(); self.search.setPlaceholderText("Search — name, ID, genre or instrument")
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
        self.tree.setMinimumWidth(240)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        style.table(self.table)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        # 1.19 (Nigel, 2 Dec 2026: "instead of opening the kit page it acts like a spreadsheet"): this was the
        # one table in the app without this line, so Qt's default triggers turned a double-click — or any
        # typing — into an inline cell editor.
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._row_chosen)
        # And opening on selection alone meant a row that was ALREADY selected did nothing when clicked, which
        # is every time you come back from a kit's page to the list and click the same kit again.
        self.table.cellClicked.connect(self._row_clicked)

        self.view = KitView(session, patterns_fn=self._patterns_for,
                            kits_fn=lambda: self.kits, root_fn=lambda: self.root)
        self.view.changed.connect(lambda: self.scan())

        listw = QWidget(); lv = QVBoxLayout(listw); lv.setContentsMargins(0, 0, 0, 0); lv.setSpacing(4)
        lv.addWidget(self.table, 1)
        self.center = QStackedWidget()
        self.center.addWidget(listw)           # 0: the list
        self.center.addWidget(self.view)       # 1: a kit's page

        split = QSplitter()
        split.addWidget(self.tree); split.addWidget(self.center)
        split.setStretchFactor(1, 1)
        box = QWidget(); bl = QHBoxLayout(box); bl.setContentsMargins(0, 0, 0, 0); bl.addWidget(split)
        self.setCentralWidget(box)
        self.statusBar().showMessage("")

    # ------------------------------------------------------------------ the library
    def _patterns_for(self, genre: str) -> list:
        return self.hooks.patterns_for(genre) if self.hooks else []

    def scan(self, seed=True):
        """Read the Kits folder. The built-in kits get their folders, with their guides, the first time."""
        if not self.root:
            self.kits = []
            self.fill_tree(); self.refresh()
            return
        if seed and not self._seeded:
            self._seeded = True
            try:
                from sm.selftest import data_file
                added = K.seed(self.root, data_file("kits"))
                if added:
                    log.info("Kits added to the library: %s", ", ".join(added))
            except OSError as e:
                log.warning("Couldn't make the kit folders: %s", e)
        try:
            self.kits = K.scan(self.root)
        except OSError as e:
            log.warning("Couldn't read the Kits folder: %s", e)
            self.kits = []
        _genres.set_kits(*K.genre_kits([k for k in self.kits if k.synth == "syntakt"]))
        self.fill_tree(); self.refresh()

    def grab_from_syntakt(self):
        """1.17 (Nigel: "make a pattern on the Syntakt and grab it as a kit"). Reads what is selected — the app
        sends nothing first, so the pattern you are looking at is the one that is read.

        Renamed from `grab` in 1.25: every QWidget already has a `grab()`, Qt's own "render me to a pixmap",
        so this was silently overriding it. Anything that screenshotted this window — a Qt internal, a test,
        the offscreen check this project's rules require before pushing — opened the Syntakt dialog and hung
        instead."""
        from PySide6.QtWidgets import QApplication
        from .grab import grab as do_grab
        drv = (self.session.drivers.get("syntakt") if self.session else None)
        if not self.root:
            QMessageBox.information(self, APP, "Set your Studio folder in Settings first.")
            return
        if not drv or not self.session.ready("syntakt") or drv.dev is None:
            QMessageBox.information(self, APP, "The Syntakt isn't connected over USB.")
            return
        songs = self.hooks.songs() if (self.hooks and hasattr(self.hooks, "songs")) else []
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            kit = do_grab(drv.dev, self.root, parent=self, songs=songs)
        except K.KitReadError as e:
            QMessageBox.warning(self, APP, str(e))
            return
        except OSError as e:
            QMessageBox.warning(self, APP, f"The kit couldn't be written: {e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        if kit is None:
            return
        self.scan()
        if not self.show_kit_id(kit.kid):
            self.refresh()
        self.statusBar().showMessage(f"Grabbed {kit.label} ({kit.kid}) from the Syntakt")

    def read_from_deluge(self):
        """1.25 (Nigel: "read kits from the deluge and have them added to the kit library under a songs
        category"). Read-only on the Deluge's side: the card's KITS folder is listed and read, the plan is
        shown, and only then is anything written to Drive."""
        from PySide6.QtWidgets import QApplication
        from ..library import delugeread as dr
        from .readkits import ReadKitsDialog
        if not self.root:
            QMessageBox.information(self, APP, "Set your Studio folder in Settings first.")
            return
        if self.hooks and hasattr(self.hooks, "deluge_busy") and self.hooks.deluge_busy(APP):
            QMessageBox.information(self, APP, "Another section is using the Deluge. Finish there first.")
            return
        took = bool(self.hooks and hasattr(self.hooks, "take_deluge") and self.hooks.take_deluge(APP))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            found, how = dr.read("usb")
        except (OSError, ValueError, RuntimeError) as e:
            QApplication.restoreOverrideCursor()
            cards = __import__("sm.patterns.deluge", fromlist=["x"]).find_cards()
            if not cards:
                QMessageBox.warning(self, APP, f"The Deluge didn't answer, and there is no card in a reader "
                                               f"either.\n\n{e}")
                return
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                found, how = dr.read(cards[0])
            except OSError as e2:
                QMessageBox.warning(self, APP, f"The card couldn't be read: {e2}")
                return
            finally:
                QApplication.restoreOverrideCursor()
        else:
            QApplication.restoreOverrideCursor()
        finally:
            if took and hasattr(self.hooks, "give_deluge"):
                self.hooks.give_deluge(APP)
        if not found:
            QMessageBox.information(self, APP, "The Deluge has no saved kits: its KITS folder is empty.")
            return
        songs = self.hooks.songs() if (self.hooks and hasattr(self.hooks, "songs")) else []
        dlg = ReadKitsDialog(self, found, how, songs=songs)
        if dlg.exec() != dlg.Accepted:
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

        tg = head("TARGETS", "targets", "What is in each instrument's kit project now, by bank")
        for synth in L.SYNTHS:
            mine = [k for k in self.kits if k.synth == synth and k.slot]
            ti = QTreeWidgetItem([f"{L.SYNTH_LABEL[synth].upper()}"
                                  + (f"  ({len(mine)})" if mine else "  (no kits yet)")])
            ti.setData(0, Qt.UserRole, {"synth": synth} if mine else {"header": "targets"})
            tg.addChild(ti)
            if not mine:
                ti.setFlags(Qt.ItemIsEnabled)
                continue
            # 1.17.2: every bank that has kits, named after the genres of the kits in it — nothing is left
            # over in an "Other slots" heap just because its letter wasn't in the original three.
            for letter, label, here in K.banks_in_use(mine):
                bi = QTreeWidgetItem([f"{label}  {letter}01–{letter}16  ({len(here)})"])
                bi.setData(0, Qt.UserRole, {"synth": synth, "bank": letter})
                ti.addChild(bi)
            odd = [k for k in mine if k.slot[:1] not in K.LETTERS]
            if odd:                                      # a slot that isn't A01–H16 at all
                oi = QTreeWidgetItem([f"Not a Syntakt slot  ({len(odd)})"])
                oi.setData(0, Qt.UserRole, {"synth": synth, "bank": "other"})
                ti.addChild(oi)
            ti.setExpanded(True)

        sh = head("SMART LISTS", "smart")
        for label, key, tip in (("Claude's", "ai", "Kits Claude designed"),
                                ("Mine", "user", "Kits you made on the synth and saved"),
                                ("In a song", "insong", "Kits kept for one song"),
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
        if s.get("bank"):
            if s["bank"] == "other":
                out = [k for k in out if (k.slot or "")[:1] not in K.LETTERS]
            else:
                out = [k for k in out if (k.slot or "")[:1] == s["bank"]]
        if s.get("kind"):
            out = [k for k in out if k.kind == s["kind"] and (k.who or "") == (s.get("who") or "")]
        smart = s.get("smart")
        if smart == "ai":
            out = [k for k in out if k.kind == "ai"]
        elif smart == "user":
            out = [k for k in out if k.kind == "user"]
        elif smart == "insong":
            out = [k for k in out if k.kind == "songs"]
        elif smart == "problem":
            out = [k for k in out if k.problem]
        q = self.search.text().strip().lower() if scope is None else ""
        if q:
            out = [k for k in out
                   if q in f"{k.kid} {k.name} {k.slot} {k.genre} {L.SYNTH_LABEL.get(k.synth, '')}".lower()]
        return out

    def refresh(self):
        rows = self._filter()
        self.rows = rows
        self.table.setRowCount(len(rows))
        for i, k in enumerate(rows):
            cells = (k.kid or "—", k.name + ("  ⚠" if k.problem else ""), k.slot,
                     _genres.label(k.code) if k.code else "", L.SYNTH_LABEL.get(k.synth, k.synth),
                     k.source_label)
            for c, text in enumerate(cells):
                self.table.setItem(i, c, QTableWidgetItem(text))
        self.statusBar().showMessage(style.plural(len(rows), "kit") + " shown"
                                     + (f" of {len(self.kits):,}" if len(rows) != len(self.kits) else ""))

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
        self.view.show_kit(kit)
        self.center.setCurrentIndex(1)

    def show_kit_id(self, kid: str) -> bool:
        kit = self.kit_by_id(kid)
        if kit is None:
            return False
        self.show_kit(kit)
        return True

    # ------------------------------------------------------------------ Studio Manager asks for these
    def set_root(self, root: str):
        if os.path.normpath(root or "") != os.path.normpath(self.root or ""):
            self.root = root or ""
            self._seeded = False
            self.scan()

    def shutdown(self):
        pass
