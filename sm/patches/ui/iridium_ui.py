"""The Iridium in the Patches window (1.67, spec section 32): Synths ▾ › Iridium, the right-click lines, and the
dialogs. The window side only - every rule is in sm/patches/library/iridium.py.

The flow, which is the instrument's and not the app's: the app writes files to the transfer card, Nigel takes the
card to the Iridium and presses Import (or Export), and comes back and says so. So every dialog that writes ends
by saying exactly what to press, and nothing is recorded as on the Iridium until he says it was imported.
"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QInputDialog,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from sm.ui import style

from ..library import iridium as I
from ..library.formats import sha
from ..library.scanner import Scanner

APP = "Presets"
WHAT = {"in step": "in step", "from iridium": "changed on the Iridium - comes into the app",
        "from app": "changed in the app - goes to the Iridium", "both": "changed in BOTH - choose",
        "new on iridium": "new on the Iridium - comes into the app", "gone on iridium": "gone from the Iridium",
        "gone in app": "deleted in the app - leaves the Iridium", "not a song": "not named by a song - kept as it is"}


def _table(cols):
    t = QTableWidget(0, len(cols)); t.setHorizontalHeaderLabels(cols)
    t.setEditTriggers(QTableWidget.NoEditTriggers)     # a slot is changed in its spin box, never by typing in a cell
    style.table(t)
    t.verticalHeader().setVisible(False)
    for c in range(len(cols) - 1):
        t.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(len(cols) - 1, QHeaderView.Stretch)
    return t


def _cell(t, r, c, text, tip=""):
    it = QTableWidgetItem(str(text)); it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if tip:
        it.setToolTip(tip)
    t.setItem(r, c, it)
    return it


def _steps(lines) -> str:
    return "<ol>" + "".join(f"<li>{x}</li>" for x in lines) + "</ol>"


class IridiumMixin:
    """Methods the Patches MainWindow takes on. Needs self.db, self.fill_tree, self.refresh, self.status_lbl,
    self.selected_rows, self.songs."""

    # ---------------------------------------------------------------- the record and the card
    def iridium_root(self):
        root = self.db.setting("library_root")
        if not root:
            QMessageBox.warning(self, APP, "Choose the library folder first (Library ▾ › Library folder…).")
        return root

    def iridium_apply(self):
        """Put the record into slot_state and redraw: after every scan and every change to the record."""
        root = self.db.setting("library_root")
        if not root:
            return
        try:
            I.to_db(self.db, I.load(root))
        except Exception as e:                       # noqa: BLE001 - a damaged record must not stop the window
            self.status_lbl.setText(f"Couldn't read the Iridium's record: {e}")

    def iridium_card(self):
        """The transfer card, or None after saying why. Two cards: ask which."""
        cards = I.find_cards()
        if not cards:
            if QMessageBox.question(self, APP, "No Iridium transfer card is in the PC.\n\nPut the microSD card (or "
                                    "USB stick) in. If it has never been used for the Iridium, set it up now?"
                                    ) == QMessageBox.Yes:
                return self.iridium_setup_card()
            return None
        if len(cards) == 1:
            return cards[0]
        pick, ok = QInputDialog.getItem(self, APP, "Which transfer card?", cards, 0, False)
        return pick if ok else None

    def iridium_setup_card(self):
        free = [d for d in I.drives() if not I.is_ours(d)]
        if not free:
            QMessageBox.information(self, APP, "No drive is mounted that could be a transfer card.")
            return None
        pick, ok = QInputDialog.getItem(self, "Set up a transfer card",
                                        "Which drive is the card or stick you take to the Iridium? The app writes a "
                                        f"'{I.HOME}' folder on it and never touches anything else.", free, 0, False)
        if not ok:
            return None
        I.claim(pick)
        self.status_lbl.setText(f"{pick} is the Iridium's transfer card.")
        return pick

    # ---------------------------------------------------------------- the menus
    def iridium_menu(self, sub):
        """The toolbar's Iridium ▾ (1.68): the reads first, as on every synth, then what only the Iridium has."""
        for mode in ("get", "init", "backup", "refresh"):
            sub.addAction(READ_LABEL[mode] + ("" if mode == "refresh" else "…"), lambda m=mode: self.iridium_read(m))
        sub.addSeparator()
        sounds = [r for r in self.selected_rows() if r["synth"] == I.SYNTH and r["kind"] == "sound"]
        a = sub.addAction(f"Send {len(sounds)} selected to the Iridium…" if sounds
                          else "Send to the Iridium… (select Iridium presets)", lambda: self.iridium_send(sounds))
        a.setEnabled(bool(sounds))
        sub.addAction("Imported…", self.iridium_imported)
        sub.addAction("Sync song presets…", self.iridium_sync)
        sub.addAction("Restore factory presets…", lambda: self.iridium_restore())
        sub.addSeparator()
        sub.addAction("Show the loaded preset (USB)", self.iridium_loaded)
        sub.addAction("Check the transfer card…", self.iridium_check_card)
        sub.addAction("Set up a transfer card…", self.iridium_setup_card)
        sub.addSeparator()
        rec = I.load(self.db.setting("library_root")) if self.db.setting("library_root") else {"slots": {}, "sync": {}}
        for text in (f"Factory presets marked {rec['factory_at']}: {len(rec.get('factory') or {}):,}"
                     if rec.get("factory_at") else "Factory presets not marked yet",
                     f"Song presets synced {rec['synced_at']}: {len(rec['sync'])}" if rec.get("synced_at")
                     else "Song presets not synced yet"):
            sub.addAction(text).setEnabled(False)

    def iridium_check_card(self):
        cards = I.find_cards()
        if cards:
            QMessageBox.information(self, APP, "The transfer card is in the PC: " + ", ".join(cards)
                                    + (f"<br>To Iridium holds {len(I.outgoing(cards[0]))} file(s) waiting to be imported."
                                       if I.outgoing(cards[0]) else ""))
        elif QMessageBox.question(self, APP, "No transfer card is in the PC. Put the card or stick in. If it has never "
                                             "been used for the Iridium, set it up now?") == QMessageBox.Yes:
            self.iridium_setup_card()

    def iridium_row_menu(self, m, sounds):
        """The list's right-click, for Iridium patches."""
        ir = [r for r in sounds if r["synth"] == I.SYNTH]
        if not ir:
            return
        m.addSeparator()
        m.addAction(f"Send to the Iridium… ({len(ir)})" if len(ir) > 1 else "Send to the Iridium…",
                    lambda: self.iridium_send(ir))
        if len(ir) == 1:
            m.addAction("Set its slot on the Iridium…", lambda: self.iridium_mark(ir[0]))
            slots = [s for s in self.db.slots_of(ir[0]["hash"]) if s["synth"] == I.SYNTH]
            if slots:
                m.addAction("Not on the Iridium any more…", lambda: self.iridium_not_there(ir[0], slots))
                fac = [s for s in slots if s["slot"] in I.factory_slots(self.db, I.load_for(self.db))]
                if fac:
                    m.addAction("Restore its factory preset…", lambda: self.iridium_restore([s["slot"] for s in fac]))

    # ---------------------------------------------------------------- send
    def iridium_send(self, rows):
        rows = [r for r in rows if r["synth"] == I.SYNTH and r["kind"] == "sound"]
        root = self.iridium_root()
        if not rows or not root:
            return
        card = self.iridium_card()
        if not card:
            return
        items = [{"hash": r["hash"], "name": r["name"],
                  "data": self.db.one("SELECT data FROM patch WHERE hash=?", (r["hash"],))} for r in rows]
        SendDialog(self, self.db, root, card, items).exec()
        self.iridium_apply(); self.fill_tree(); self.refresh()

    def iridium_imported(self):
        root = self.iridium_root()
        if not root:
            return
        rec = I.load(root)
        if not rec["sent"]:
            QMessageBox.information(self, APP, "Nothing is waiting to be imported: Send to the Iridium writes the "
                                               "files and this says where they went.")
            return
        dlg = ImportedDialog(self, self.db, root)
        dlg.exec()
        if getattr(dlg, "recorded", False):        # 1.68: imported, so the files on the card have done their job
            for card in I.find_cards():
                n = I.clear_outgoing(card)
                if n:
                    self.status_lbl.setText(f"Recorded the import, and cleared {n} file{'s' if n != 1 else ''} "
                                            f"from To Iridium on the card.")
        self.iridium_apply(); self.fill_tree(); self.refresh()

    # ---------------------------------------------------------------- marks by hand
    def iridium_mark(self, r):
        root = self.iridium_root()
        if not root:
            return
        n, ok = QInputDialog.getInt(self, "Set its slot on the Iridium", f"Which slot is {r['name']} in on the Iridium?",
                                    1, 1, I.LAST_SLOT)
        if not ok:
            return
        rec = I.load(root)
        fac = I.factory_slots(self.db, I.load_for(self.db)).get(n)
        if fac and fac[0] == r["hash"]:
            I.unmark(rec, n)                         # the factory patch in its own slot: nothing to record
        else:
            I.mark(rec, n, r["hash"], r["name"], "marked")
        I.save(root, rec)
        self.iridium_apply(); self.fill_tree(); self.refresh()

    def iridium_not_there(self, r, slots):
        root = self.iridium_root()
        if not root:
            return
        where = ", ".join(str(s["slot"]) for s in slots)
        if QMessageBox.question(self, APP, f"Record {r['name']} as no longer in slot {where}?\n\nThe slot is then "
                                           "shown as empty until something is marked or sent there.") != QMessageBox.Yes:
            return
        rec = I.load(root)
        for s in slots:
            I.mark(rec, s["slot"], None, "", "marked")
        I.save(root, rec)
        self.iridium_apply(); self.fill_tree(); self.refresh()

    # ---------------------------------------------------------------- restore a factory slot
    def iridium_restore(self, slots=None):
        root = self.iridium_root()
        if not root:
            return
        fac = I.factory_slots(self.db, I.load_for(self.db))
        if not fac:
            QMessageBox.information(self, APP, "No factory presets are in the library: put Waldorf's factory set in "
                                               "Patches › Iridium › Sources › Factory and Rescan.")
            return
        if not slots:
            text, ok = QInputDialog.getText(self, "Restore factory presets",
                                            "Which slots? (e.g.  202   or   1100-1105, 1240)")
            if not ok:
                return
            try:
                slots = parse_slots(text)
            except ValueError as e:
                QMessageBox.warning(self, APP, str(e)); return
        bad = [s for s in slots if s not in fac]
        if bad:
            QMessageBox.warning(self, APP, "Not factory slots: " + ", ".join(map(str, bad))
                                + f"\n\nFactory presets are in slots 1-{max(fac)}.")
            return
        card = self.iridium_card()
        if not card:
            return
        if os.listdir(os.path.join(card, I.HOME, I.OUTGOING)) if os.path.isdir(os.path.join(card, I.HOME, I.OUTGOING)) else []:
            if QMessageBox.question(self, APP, "To Iridium already holds files. Move them to the card's trash first, so "
                                               "the Import takes only these?") == QMessageBox.Yes:
                I.clear_outgoing(card)
        done = I.restore_factory(card, self.db, slots)
        rec = I.load(root)
        for s, _, _ in done:
            I.unmark(rec, s)
        I.save(root, rec)
        self.iridium_apply(); self.fill_tree(); self.refresh()
        runs = runs_of([s for s, _, _ in done])
        steps = [f"Take the card to the Iridium: Load › Actions › Import, folder <b>{I.HOME} › {I.OUTGOING}</b>."]
        for a, b in runs:
            files = [n for s, n, _ in done if a <= s <= b]
            steps.append(f"Select {('<b>' + files[0] + '</b>') if a == b else f'the {b - a + 1} files for {a}-{b}'}, "
                         f"start at slot <b>{a}</b>, and tick <b>overwrite existing entries</b>.")
        QMessageBox.information(self, "Restore factory presets",
                                "Waldorf's own file is on the card for " + ", ".join(
                                    f"{s} {n}" for s, n, _ in done) + "." + _steps(steps)
                                + "The record now shows the factory preset in each slot again.")

    # ---------------------------------------------------------------- the reads (1.68)
    def iridium_read(self, mode):
        """Get from synth, Mark factory presets, Back up, Update the slot list - each from an export of every slot on
        the transfer card, which is the Iridium's own way of being read."""
        root = self.iridium_root()
        if not root:
            return
        card = self.iridium_card()
        if not card:
            return
        dlg = ReadDialog(self, self.db, root, card, mode, songs=self.songs, moves=self._id_moves())
        dlg.exec()
        if dlg.kept:
            Scanner(self.db.path, [(root, "library")]).run()
            if self.songs is not None:
                try:
                    self.songs.kept_song_sounds()
                except Exception:                    # noqa: BLE001
                    pass
        if mode == "get" and dlg.result() == QDialog.Accepted:
            self.iridium_catch_up()
        self.iridium_apply(); self.fill_tree(); self.refresh()
        if dlg.said:
            self.status_lbl.setText(dlg.said)

    def _id_moves(self):
        try:
            return self.songs.id_moves() if self.songs is not None else ({}, set())
        except Exception:                            # noqa: BLE001 - no history is no catch-up, never a failed read
            return {}, set()

    def iridium_catch_up(self) -> int:
        """1.68.2: song presets in the library still under an old song ID (ZZ06, which became ER01 before 1.68.1
        renamed presets with their song) are offered for renaming into the song they belong to now. Runs after Get
        from synth and before Sync song presets; says nothing when nothing is behind. -> how many were moved."""
        root = self.iridium_root()
        if not root:
            return 0
        ids, cards = self._id_moves()
        items = I.behind(I.app_songs(self.db, root), ids, cards)
        if not items:
            return 0
        lines = "".join(f"<li><b>{it['name']}</b> becomes <b>{it['to']}</b></li>" for it in items)
        if QMessageBox.question(self, APP, "These Iridium song presets are still named after a song ID that has "
                                "changed since (Change genre):<ul>" + lines + "</ul>Rename each one inside, move it "
                                "into its song's presets and put it on the song card? The old copy goes to the "
                                "library's trash (History › Deleted can undo it). The next Sync song presets puts the "
                                "new name on the Iridium.") != QMessageBox.Yes:
            return 0
        from sm import deletion as D
        label = (lambda sid: self.songs.label(sid)) if self.songs is not None else None
        pairs, old = I.catch_up(root, items, label)
        sroot = os.path.dirname(root)
        plan = D.plan_files(sroot, "Patches", I.leftovers(old), what="a song preset under its old song ID")
        rec = D.run(plan)
        D.remember(sroot, rec)
        for m in rec.moves:
            self.db.forget_under(m["rel"].replace("\\", "/"))
        Scanner(self.db.path, [(root, "library")]).run()
        if self.songs is not None:
            try:
                self.songs.replaced(pairs)
                self.songs.kept_song_sounds()
            except Exception:                        # noqa: BLE001
                pass
        self.status_lbl.setText(f"Renamed {len(items)} Iridium song preset{'s' if len(items) != 1 else ''} to "
                                "their song's ID.")
        return len(items)

    # ---------------------------------------------------------------- sync
    def iridium_sync(self):
        root = self.iridium_root()
        if not root:
            return
        card = self.iridium_card()
        if not card:
            return
        self.iridium_catch_up()
        dlg = SyncDialog(self, self.db, root, card, songs=self.songs, moves=self._id_moves())
        dlg.exec()
        if dlg.took_in:
            Scanner(self.db.path, [(root, "library")]).run()
            if self.songs is not None:
                try:
                    self.songs.replaced(dlg.replaced)
                    self.songs.kept_song_sounds()
                except Exception:                    # noqa: BLE001
                    pass
        self.iridium_apply(); self.fill_tree(); self.refresh()

    # ---------------------------------------------------------------- USB
    def iridium_loaded(self):
        from ..midi import midici
        name, why = midici.loaded_name()
        if not name:
            QMessageBox.information(self, APP, why)
            return
        hits = self.db.q("SELECT name FROM patch WHERE synth=? AND name=?", (I.SYNTH, name))
        QMessageBox.information(self, APP, f"The Iridium has <b>{name}</b> loaded."
                                + ("" if hits else "<br><br>No preset of that name is in the library."))
        self.search.setText(f'"{name}"')


# ---------------------------------------------------------------- helpers
def parse_slots(text: str) -> list[int]:
    out = []
    for part in (text or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
            if b < a or b - a > 500:
                raise ValueError(f"'{part}' is not a range of slots")
            out += list(range(a, b + 1))
        elif part.isdigit():
            out.append(int(part))
        else:
            raise ValueError(f"'{part}' is not a slot number")
    if not out:
        raise ValueError("No slots given.")
    return sorted(set(out))


def runs_of(slots) -> list[tuple[int, int]]:
    """[202, 203, 204, 900] -> [(202, 204), (900, 900)]: one Import per run of neighbouring slots."""
    out = []
    for s in sorted(slots):
        if out and s == out[-1][1] + 1:
            out[-1] = (out[-1][0], s)
        else:
            out.append((s, s))
    return out


class SendDialog(QDialog):
    """Send to the Iridium: where Import should start, whether to overwrite, and the slot each file will land in."""

    def __init__(self, parent, db, root, card, items):
        super().__init__(parent)
        self.db, self.root, self.card, self.items = db, root, card, items
        self.rec = I.load(root)
        self.setWindowTitle(f"Send {len(items)} to the Iridium")
        self.resize(720, 480)
        v = QVBoxLayout(self)
        lab = style.muted(QLabel(
            f"The files go to <b>{card} › {I.HOME} › {I.OUTGOING}</b>, each named by the slot it is meant for. "
            f"Song presets live in {I.SONG_FIRST}-{I.SONG_LAST} and are kept there by Sync song presets, so start "
            "somewhere else."))
        lab.setWordWrap(True)
        v.addWidget(lab)
        h = QHBoxLayout()
        h.addWidget(QLabel("Import starts at slot"))
        self.start = QSpinBox(); self.start.setRange(1, I.LAST_SLOT)
        first = I.free_slots(db, self.rec, 1, start=1300)
        self.start.setValue(first[0] if first else 1300)
        h.addWidget(self.start)
        self.over = QCheckBox("Overwrite existing entries")
        h.addWidget(self.over); h.addStretch(1)
        v.addLayout(h)
        self.t = _table(["Slot", "File", "Preset"])
        v.addWidget(self.t, 1)
        self.warn = QLabel(""); self.warn.setWordWrap(True); self.warn.setStyleSheet("color:#9a3412;")
        v.addWidget(self.warn)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.go = bb.addButton("Write to the card", QDialogButtonBox.AcceptRole)
        bb.accepted.connect(self._write); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.start.valueChanged.connect(self._fill); self.over.toggled.connect(self._fill)
        self._fill()

    def _fill(self):
        self.t.setRowCount(0); self.warn.setText("")
        try:
            self.plan = I.plan_send(self.db, self.rec, self.items, self.start.value(), self.over.isChecked())
        except ValueError as e:
            self.plan = []; self.warn.setText(str(e)); self.go.setEnabled(False)
            return
        on = I.on_iridium(self.db, self.rec)
        songs = [p["slot"] for p in self.plan if I.in_song_range(p["slot"])]
        over = [p["slot"] for p in self.plan if p["slot"] in on]
        for i, p in enumerate(self.plan):
            self.t.insertRow(i)
            _cell(self.t, i, 0, p["slot"]); _cell(self.t, i, 1, p["file"])
            was = on.get(p["slot"])
            _cell(self.t, i, 2, p["name"] + (f"   (replaces {was['name']})" if was else ""))
        bits = []
        locked = [p["slot"] for p in self.plan if on.get(p["slot"], {}).get("how") == "factory"]
        if locked:                                   # factory slots are locked (17 Dec 2026): never written over
            self.warn.setText("Overwrite would replace factory presets in " + ", ".join(map(str, locked))
                              + ". Start somewhere else, or untick Overwrite.")
            self.go.setEnabled(False)
            return
        if songs:
            bits.append(f"{len(songs)} would land in the song range {I.SONG_FIRST}-{I.SONG_LAST}, which Sync song presets "
                        "rewrites.")
        if over:
            bits.append("Overwrite replaces " + ", ".join(map(str, over)) + ".")
        self.warn.setText(" ".join(bits))
        self.go.setEnabled(bool(self.plan))

    def _write(self):
        if any(I.in_song_range(p["slot"]) for p in self.plan) and QMessageBox.question(
                self, "Send", "Some land in the song range, which the next Sync song presets writes over. Send anyway?"
        ) != QMessageBox.Yes:
            return
        left = I.outgoing(self.card)
        if left and QMessageBox.question(
                self, "Send", f"To Iridium on the card still holds {len(left)} file(s) from before. Move them to the "
                              "card's trash first, so the Import takes only these?") == QMessageBox.Yes:
            I.clear_outgoing(self.card)
        I.send(self.card, [(p["file"], p["data"]) for p in self.plan])
        self.rec["sent"] = [{"slot": p["slot"], "file": p["file"], "hash": p["hash"], "name": p["name"]}
                            for p in self.plan]
        self.rec["sent_at"] = time.strftime("%Y-%m-%d %H:%M")
        self.rec["sent_overwrite"] = self.over.isChecked()
        I.save(self.root, self.rec)
        start = self.plan[0]["slot"]
        QMessageBox.information(self, "Sent", f"{len(self.plan)} file{'s are' if len(self.plan) != 1 else ' is'} on "
                                "the card." + _steps([
                                    f"On the Iridium: Load › Actions › Import, folder <b>{I.HOME} › {I.OUTGOING}</b>.",
                                    "Select them all.",
                                    f"Start at slot <b>{start}</b>, overwrite existing entries "
                                    f"<b>{'ticked' if self.over.isChecked() else 'not ticked'}</b>.",
                                    "Back here: Synths ▾ › Iridium › Imported… to record where they went."]))
        self.accept()


class ImportedDialog(QDialog):
    """What was sent, and the slot each landed in - the planned slot unless Nigel changes it."""

    def __init__(self, parent, db, root):
        super().__init__(parent)
        self.db, self.root = db, root
        self.rec = I.load(root)
        sent = self.rec["sent"]
        self.setWindowTitle("Imported on the Iridium")
        self.resize(640, 420)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"Sent {self.rec.get('sent_at', '')}. Correct any slot the Iridium chose differently, "
                           "then Record."))
        self.t = _table(["Slot", "Preset"])
        self.spins = []
        for i, s in enumerate(sent):
            self.t.insertRow(i)
            sp = QSpinBox(); sp.setRange(1, I.LAST_SLOT); sp.setValue(int(s["slot"]))
            self.t.setCellWidget(i, 0, sp); self.spins.append(sp)
            _cell(self.t, i, 1, s["name"])
        v.addWidget(self.t, 1)
        bb = QDialogButtonBox()
        rec_btn = bb.addButton("Record", QDialogButtonBox.AcceptRole)
        bb.addButton("Not imported - forget them", QDialogButtonBox.DestructiveRole).clicked.connect(self._forget)
        bb.addButton(QDialogButtonBox.Cancel)
        rec_btn.clicked.connect(self._record); bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _record(self):
        slots = [sp.value() for sp in self.spins]
        if len(set(slots)) != len(slots):
            QMessageBox.warning(self, APP, "Two presets can't be in one slot."); return
        fac = I.factory_slots(self.db, I.load_for(self.db))
        for s, n in zip(self.rec["sent"], slots):
            if fac.get(n, (None,))[0] == s["hash"]:
                I.unmark(self.rec, n)
            else:
                I.mark(self.rec, n, s["hash"], s["name"], "imported")
        self.rec["sent"] = []
        I.save(self.root, self.rec)
        self.recorded = True
        self.accept()

    def _forget(self):
        self.rec["sent"] = []
        I.save(self.root, self.rec)
        self.reject()


READ_LABEL = {"get": "Get from synth", "init": "Mark factory presets", "backup": "Back up",
              "refresh": "Update the slot list"}
READ_WHAT = {
    "get": "reads every preset in the export, keeps the ones the library hasn't got, and updates the slot list to "
           "exactly what the Iridium holds.",
    "init": "reads the export of a factory-reset Iridium: every preset in it is recorded as factory in its slot, and "
            "any the library hasn't got as factory is kept in Sources › Factory.",
    "backup": "copies the whole export into Patches › Iridium › Backups, under today's date.",
    "refresh": "reads the export and updates the slot list to exactly what the Iridium holds. Nothing is kept."}


class ReadDialog(QDialog):
    """One dialog for the four reads: pick the export, read it (with progress), see what will happen, do it."""

    def __init__(self, parent, db, root, card, mode, songs=None, moves=({}, set())):
        super().__init__(parent)
        self.db, self.root, self.card, self.mode, self.songs = db, root, card, mode, songs
        self.moves = moves                               # 1.68.2: a preset under an old song ID is kept as its song's
        self.kept, self.said, self.export, self.items = 0, "", None, []
        self.setWindowTitle(f"Iridium — {READ_LABEL[mode]}")
        self.resize(820, 560)
        v = QVBoxLayout(self)
        head = QLabel(f"<b>{READ_LABEL[mode]}</b> {READ_WHAT[mode]}"); head.setWordWrap(True); v.addWidget(head)
        steps = ([f"On the Iridium: [Global] factory reset first (this deletes your own presets — Back up first)."]
                 if mode == "init" else [])
        steps += [f"On the Iridium: Load › Actions › Export, every slot (1 to {I.LAST_SLOT}), presets only, into any "
                  "folder on the transfer card.", "Bring the card back here and pick that export below."]
        how = QLabel(_steps(steps)); how.setWordWrap(True); v.addWidget(how)
        h = QHBoxLayout(); h.addWidget(QLabel("Export:"))
        self.pick = QComboBox(); h.addWidget(self.pick, 1)
        self.read_btn = QPushButton("Read it"); h.addWidget(self.read_btn)
        v.addLayout(h)
        self.found = I.exports(card)
        for e in self.found:
            when = time.strftime("%d %b %Y %H:%M", time.localtime(e["when"]))
            self.pick.addItem(f"{e['rel']}  —  {e['count']:,} presets, slots {e['first']}–{e['last']}, {when}", e)
        self.warn = QLabel(""); self.warn.setWordWrap(True); self.warn.setStyleSheet("color:#9a3412;")
        v.addWidget(self.warn)
        from PySide6.QtWidgets import QProgressBar
        self.bar = QProgressBar(); self.bar.hide(); v.addWidget(self.bar)
        self.sum = QLabel(""); self.sum.setWordWrap(True); self.sum.setTextFormat(Qt.RichText); v.addWidget(self.sum)
        self.t = _table(["Keep", "Slot", "Preset", "Goes to"])
        self.ticks = []
        v.addWidget(self.t, 1)
        self.t.setVisible(mode in ("get", "init"))
        if mode == "get":
            hp = QHBoxLayout(); hp.addWidget(QLabel("Pack name in Sources › User:"))
            self.pack = QLineEdit(f"Iridium read {time.strftime('%Y-%m-%d')}"); hp.addWidget(self.pack, 1)
            v.addLayout(hp)
        else:
            self.pack = QLineEdit(f"Iridium factory {time.strftime('%Y-%m-%d')}")
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.go = bb.addButton(READ_LABEL[mode], QDialogButtonBox.AcceptRole)
        self.go.setEnabled(False)
        bb.accepted.connect(self._do); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.pick.currentIndexChanged.connect(self._picked)
        self.read_btn.clicked.connect(self._read)
        if not self.found:
            self.warn.setText("No export is on the card yet.")
            self.read_btn.setEnabled(False)
        self._picked()

    def _picked(self):
        self.export, self.items = None, []
        self.t.setRowCount(0); self.sum.setText(""); self.go.setEnabled(False)
        e = self.pick.currentData()
        if not e:
            return
        self.warn.setText("" if self.mode == "backup" or (e["first"] <= 1 and e["count"] >= 100) else
                          f"This export holds {e['count']:,} presets, slots {e['first']}–{e['last']}. Is it every slot? "
                          "A slot that isn't in it will be recorded as empty.")
        if self.mode == "backup":
            self.sum.setText(f"{e['count']:,} presets will be copied to Patches › Iridium › Backups.")
            self.go.setEnabled(True)

    def _read(self):
        e = self.pick.currentData()
        if not e:
            return
        from sm.ui.jobs import Job, run_job
        self.read_btn.setEnabled(False); self.bar.show(); self.bar.setRange(0, e["count"])
        self.sum.setText("Reading the export…")

        def progress(i, n, name):
            self.bar.setRange(0, max(n, 1)); self.bar.setValue(i)
            self.sum.setText(f"Reading {i:,} of {n:,} — {name}")
        run_job(Job(I.read_folder, e["folder"], wants_progress=True), done=self._have, failed=self._failed,
                progress=progress)

    def _failed(self, msg):
        self.bar.hide(); self.read_btn.setEnabled(True)
        self.sum.setText(f"<span style='color:#9a3412'>The export couldn't be read: {msg}</span>")

    def _have(self, export):
        self.bar.hide(); self.read_btn.setEnabled(True)
        self.export = export
        rec = I.load(self.root)
        if self.mode in ("get", "init"):
            from ..library import songcopy
            self.items = I.to_keep(self.db, export if self.mode == "init" else I.follow_export(export, *self.moves),
                                   factory=self.mode == "init")
            self.t.setRowCount(0); self.ticks = []
            for i, x in enumerate(self.items):
                self.t.insertRow(i)
                cb = QCheckBox(); cb.setChecked(True); self.t.setCellWidget(i, 0, cb); self.ticks.append(cb)
                sid = "" if self.mode == "init" else songcopy.song_of(x["name"])
                _cell(self.t, i, 1, x["slot"]); _cell(self.t, i, 2, x["name"])
                _cell(self.t, i, 3, (f"{sid}'s song presets" + (f" (renamed from {x['was']})" if x.get("was") else ""))
                      if sid else
                      ("Sources › Factory" if self.mode == "init" else "Sources › User"))
        before = I.on_iridium(self.db, rec)
        changed = sum(1 for s_ in set(before) | set(export)
                      if (before.get(s_) or {}).get("hash") != (export.get(s_) or {}).get("hash"))
        bits = [f"<b>{len(export):,}</b> presets read."]
        if self.mode in ("get", "refresh"):
            bits.append(f"The slot list goes from {len(before):,} to <b>{len(export):,}</b> presets "
                        f"({changed:,} slot{'s' if changed != 1 else ''} change).")
        if self.mode == "get":
            bits.append(f"{len(self.items):,} the library hasn't got, to keep." if self.items else
                        "The library already has every one.")
        if self.mode == "init":
            bits.append(f"All {len(export):,} become the factory presets, each in its slot; "
                        f"{len(self.items):,} get a copy in Sources › Factory, which is what marks them F. "
                        "Song presets will go back on at the next Sync song presets.")
        self.sum.setText(" ".join(bits))
        self.go.setEnabled(bool(export))

    def _do(self):
        e = self.pick.currentData()
        if self.mode == "backup":
            from sm.ui.jobs import Job, run_job
            self.go.setEnabled(False); self.bar.show()

            def progress(i, n, name):
                self.bar.setRange(0, max(n, 1)); self.bar.setValue(i)
                self.sum.setText(f"Copying {i:,} of {n:,} — {name}")

            def done(res):
                dest, n = res
                self.said = f"Backed up {n:,} Iridium presets to {os.path.relpath(dest, self.root)}."
                self.accept()
            run_job(Job(I.backup, self.root, e["folder"], wants_progress=True), done=done, failed=self._failed,
                    progress=progress)
            return
        if self.export is None:
            return
        rec = I.load(self.root)
        if self.mode in ("get", "init"):
            keep = [x for x, cb in zip(self.items, self.ticks) if cb.isChecked()]
            label = (lambda sid: self.songs.label(sid)) if self.songs is not None else None
            self.kept = len(I.keep(self.root, keep, self.pack.text().strip() or "Iridium read", self.mode == "init",
                                   label))
        if self.mode == "init":
            I.set_factory(rec, self.export)
        else:
            I.set_whole(self.db, rec, self.export)
        I.save(self.root, rec)
        self.said = {"get": f"Read {len(self.export):,} Iridium presets; kept {self.kept:,}.",
                     "init": f"Marked {len(self.export):,} Iridium factory presets; copied {self.kept:,} into "
                             "Sources › Factory.",
                     "refresh": f"The Iridium's slot list now holds {len(self.export):,} presets."}[self.mode]
        self.accept()


class SyncDialog(QDialog):
    """Sync 7000s (spec 32.4): the Iridium's export of 7000-7999 against the library's song copies and the last sync,
    then the whole set written back packed from 7000."""

    def __init__(self, parent, db, root, card, songs=None, moves=({}, set())):
        super().__init__(parent)
        self.db, self.root, self.card, self.songs = db, root, card, songs
        self.moves = moves                               # 1.68.2: ZZ06 on the Iridium is ER01's once ZZ06 became ER01
        self.took_in = 0
        self.replaced = {}                               # {old hash: new hash} of song copies taken in
        self.setWindowTitle("Sync song presets")
        self.resize(860, 560)
        v = QVBoxLayout(self)
        self.head = QLabel(""); self.head.setWordWrap(True); self.head.setTextFormat(Qt.RichText)
        v.addWidget(self.head)
        self.t = _table(["Song preset", "On the Iridium", "In the app", "What happens"])
        v.addWidget(self.t, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.again = bb.addButton("Look again", QDialogButtonBox.ActionRole)
        self.go = bb.addButton("Write the set to the card", QDialogButtonBox.AcceptRole)
        self.empty = bb.addButton("There are no song presets yet", QDialogButtonBox.ActionRole)
        self.empty.clicked.connect(self._nothing)
        self.empty_ok = False
        self.same = bb.addButton("Nothing has changed on the Iridium since the last sync", QDialogButtonBox.ActionRole)
        self.same.clicked.connect(self._unchanged)
        self.same_ok = False                             # 1.68.3: the last set stands in for a new export
        self.again.clicked.connect(self._look); bb.accepted.connect(self._write); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._look()

    def _look(self):
        self.rec = I.load(self.root)
        folder = I.newest_export(self.card)
        if folder and I.stale_export(self.rec, self.card, folder):
            folder = ""                                  # read at the last sync: it says nothing about now
        last = I.last_set(self.card, self.rec) if not folder else ""
        self.same.setVisible(bool(last) and not self.same_ok)
        if not folder and self.same_ok and last:
            folder = last
        export = I.follow_export(I.read_export(folder), *self.moves) if folder else {}
        if not folder and not self.empty_ok:
            self.head.setText("No new export of the 7000s is on the card. The sync deletes and rewrites the whole "
                              "range, so it has to see what is there first." + _steps([
                f"On the Iridium: Load › Actions › Export, slots <b>{I.SONG_FIRST}</b> to <b>{I.SONG_LAST}</b>, "
                "presets only, into any folder on this card.",
                "Bring the card back and press Look again.",
                "(If 7000-7999 are empty on the Iridium, press There are no song presets yet.)"]
                + ([f"(If you haven't changed a song preset on the Iridium since the last sync, {self.rec.get('synced_at')}, "
                    "press Nothing has changed on the Iridium since the last sync - no export needed.)"] if last else [])))
            self.plan = []; self.t.setRowCount(0); self.go.setEnabled(False)
            return
        self.folder = folder
        self.empty.setVisible(not folder)
        self.plan = I.plan_sync(export, I.app_songs(self.db, self.root), self.rec["sync"])
        when = time.strftime("%d %b %Y %H:%M", time.localtime(os.path.getmtime(folder))) if folder else ""
        self.head.setText(("The Iridium is taken to hold what the last sync gave it "
                           f"({self.rec.get('synced_at')}): nothing has changed there since. " if folder and folder == last else
                           f"Export read: <b>{os.path.relpath(folder, self.card)}</b> ({when}), {len(export)} preset{'' if len(export) == 1 else 's'}. "
                           if folder else "The 7000s are empty: the set is the app's song copies. ")
                          + (f"Last sync {self.rec.get('synced_at')}." if self.rec.get("synced_at") else ""))
        self.t.setRowCount(0)
        self.choices = {}
        for i, c in enumerate(self.plan):
            self.t.insertRow(i)
            _cell(self.t, i, 0, c.name)
            _cell(self.t, i, 1, "yes" if c.iridium else "-")
            _cell(self.t, i, 2, "yes" if c.app else "-")
            if c.what in ("both", "gone on iridium"):
                box = QComboBox()
                opts = ([("Choose…", ""), ("Keep the Iridium's", "iridium"), ("Keep the app's", "app")]
                        if c.what == "both" else [("Leave it off the Iridium", "drop"), ("Put it back", "keep")])
                for text, val in opts:
                    box.addItem(f"{WHAT[c.what]}: {text}" if val else WHAT[c.what], val)
                box.setCurrentIndex(max(0, [v for _, v in opts].index(c.choice)) if c.choice in [v for _, v in opts] else 0)
                box.currentIndexChanged.connect(lambda _=0, c=c, b=box: (setattr(c, "choice", b.currentData()),
                                                                           self._ready()))
                self.t.setCellWidget(i, 3, box)
            else:
                was = (c.iridium or {}).get("was")
                _cell(self.t, i, 3, (f"{was} on the Iridium becomes {c.name}"
                                     + ("" if c.what == "in step" else f" - {WHAT[c.what]}")) if was else WHAT[c.what])
        self._ready()

    def _nothing(self):
        if QMessageBox.question(self, "Sync song presets", f"Slots {I.SONG_FIRST}-{I.SONG_LAST} on the Iridium are empty? "
                                "The set will then be the app's song copies alone.") == QMessageBox.Yes:
            self.empty_ok = True
            self._look()

    def _unchanged(self):
        if QMessageBox.question(self, "Sync song presets", "No song preset in 7000-7999 has been changed, added or "
                                f"deleted on the Iridium since the last sync ({self.rec.get('synced_at')})? The sync "
                                "then takes the Iridium to hold the set that sync wrote, and anything changed there "
                                "since would be lost.") == QMessageBox.Yes:
            self.same_ok = True
            self._look()

    def _ready(self):
        self.go.setEnabled(bool(self.plan) and not I.unresolved(self.plan))

    def _write(self):
        try:
            keep = I.result_set(self.plan)
        except ValueError as e:
            QMessageBox.warning(self, "Sync song presets", str(e)); return
        self.took_in = self._take_in()
        I.write_set(self.card, keep)
        last = I.SONG_FIRST + len(keep) - 1
        QMessageBox.information(self, "Sync song presets", f"The set is on the card: {len(keep)} song presets, "
                                f"{I.SONG_FIRST}-{last}." + _steps([
                                    f"On the Iridium: delete slots <b>{I.SONG_FIRST}</b> to <b>{I.SONG_LAST}</b>.",
                                    f"Load › Actions › Import, folder <b>{I.HOME} › {I.SYNC_DIR}</b>, select them all, "
                                    f"start at <b>{I.SONG_FIRST}</b>, overwrite existing entries <b>ticked</b>.",
                                    "That is all: the record already says the 7000s hold this set."]))
        I.after_sync(self.rec, keep, os.path.relpath(self.folder, self.card) if self.folder else "")
        I.save(self.root, self.rec)
        self.accept()

    def _take_in(self) -> int:
        """Each Iridium copy that wins becomes the song's copy in the library. An older copy of the same name goes
        to the library's trash through sm/deletion.py, so Undo can bring it back."""
        from sm import deletion as D
        from ..library import songcopy
        have = I.app_songs(self.db, self.root)
        old_paths = [have[c.name]["path"] for c in I.taken_in(self.plan) if c.name in have]
        if old_paths:
            sroot = os.path.dirname(self.root)
            plan = D.plan_files(sroot, "Patches", old_paths, what="an older song preset (Sync song presets)")
            rec = D.run(plan)
            D.remember(sroot, rec)
            for m in rec.moves:
                self.db.forget_under(m["rel"].replace("\\", "/"))
        n = 0
        for c in I.taken_in(self.plan):
            if c.name in have:
                self.replaced[have[c.name]["hash"]] = c.iridium["hash"]
            sid = songcopy.song_of(c.name)
            label = self.songs.label(sid) if (self.songs is not None and sid) else sid
            folder = songcopy.folder_for(self.root, I.SYNTH, sid, label)
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, songcopy.file_name(I.SYNTH, c.name))
            with open(path + ".tmp", "wb") as f:
                f.write(c.iridium["data"])
            os.replace(path + ".tmp", path)
            n += 1
        return n
