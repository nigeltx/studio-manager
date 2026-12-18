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

APP = "Patches"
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
        """Synths ▾ › Iridium."""
        sub.addAction("Sync 7000s…", self.iridium_sync)
        sounds = [r for r in self.selected_rows() if r["synth"] == I.SYNTH and r["kind"] == "sound"]
        a = sub.addAction(f"Send {len(sounds)} selected to the Iridium…" if sounds
                          else "Send to the Iridium… (select Iridium patches)", lambda: self.iridium_send(sounds))
        a.setEnabled(bool(sounds))
        sub.addAction("Imported…", self.iridium_imported)
        sub.addAction("Get from the card…", self.iridium_get)
        sub.addAction("Restore factory slots…", lambda: self.iridium_restore())
        sub.addSeparator()
        sub.addAction("Show the loaded patch (USB)", self.iridium_loaded)
        sub.addAction("Clear To Iridium on the card", self.iridium_clear_outgoing)
        sub.addAction("Set up a transfer card…", self.iridium_setup_card)
        sub.addSeparator()
        rec = I.load(self.db.setting("library_root")) if self.db.setting("library_root") else {"slots": {}, "sync": {}}
        when = rec.get("synced_at")
        info = sub.addAction(f"7000s synced {when}: {len(rec['sync'])} song patches" if when else "7000s not synced yet")
        info.setEnabled(False)

    def iridium_row_menu(self, m, sounds):
        """The list's right-click, for Iridium patches."""
        ir = [r for r in sounds if r["synth"] == I.SYNTH]
        if not ir:
            return
        m.addSeparator()
        m.addAction(f"Send to the Iridium… ({len(ir)})" if len(ir) > 1 else "Send to the Iridium…",
                    lambda: self.iridium_send(ir))
        if len(ir) == 1:
            m.addAction("Mark on the Iridium…", lambda: self.iridium_mark(ir[0]))
            slots = [s for s in self.db.slots_of(ir[0]["hash"]) if s["synth"] == I.SYNTH]
            if slots:
                m.addAction("Not on the Iridium any more…", lambda: self.iridium_not_there(ir[0], slots))
                fac = [s for s in slots if s["slot"] in I.factory_slots(self.db)]
                if fac:
                    m.addAction("Restore its factory slot…", lambda: self.iridium_restore([s["slot"] for s in fac]))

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
        ImportedDialog(self, self.db, root).exec()
        self.iridium_apply(); self.fill_tree(); self.refresh()

    def iridium_clear_outgoing(self):
        card = self.iridium_card()
        if card:
            n = I.clear_outgoing(card)
            self.status_lbl.setText(f"Moved {n} file{'s' if n != 1 else ''} from To Iridium to the card's {I.TRASH}.")

    # ---------------------------------------------------------------- marks by hand
    def iridium_mark(self, r):
        root = self.iridium_root()
        if not root:
            return
        n, ok = QInputDialog.getInt(self, "Mark on the Iridium", f"Which slot is {r['name']} in on the Iridium?",
                                    1, 1, I.LAST_SLOT)
        if not ok:
            return
        rec = I.load(root)
        fac = I.factory_slots(self.db).get(n)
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
        fac = I.factory_slots(self.db)
        if not fac:
            QMessageBox.information(self, APP, "No factory patches are in the library: put Waldorf's factory set in "
                                               "Patches › Iridium › Sources › Factory and Rescan.")
            return
        if not slots:
            text, ok = QInputDialog.getText(self, "Restore factory slots",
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
                                + f"\n\nFactory patches are in slots 1-{max(fac)}.")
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
        QMessageBox.information(self, "Restore factory slots",
                                "Waldorf's own file is on the card for " + ", ".join(
                                    f"{s} {n}" for s, n, _ in done) + "." + _steps(steps)
                                + "The record now shows the factory patch in each slot again.")

    # ---------------------------------------------------------------- get from the card
    def iridium_get(self):
        root = self.iridium_root()
        if not root:
            return
        card = self.iridium_card()
        if not card:
            return
        GetDialog(self, self.db, root, card).exec()
        Scanner(self.db.path, [(root, "library")]).run()
        self.iridium_apply(); self.fill_tree(); self.refresh()

    # ---------------------------------------------------------------- sync
    def iridium_sync(self):
        root = self.iridium_root()
        if not root:
            return
        card = self.iridium_card()
        if not card:
            return
        dlg = SyncDialog(self, self.db, root, card, songs=self.songs)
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
                                + ("" if hits else "<br><br>No patch of that name is in the library."))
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
            f"Song patches live in {I.SONG_FIRST}-{I.SONG_LAST} and are kept there by Sync 7000s, so start "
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
        self.t = _table(["Slot", "File", "Patch"])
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
            self.warn.setText("Overwrite would replace factory patches in " + ", ".join(map(str, locked))
                              + ". Start somewhere else, or untick Overwrite.")
            self.go.setEnabled(False)
            return
        if songs:
            bits.append(f"{len(songs)} would land in the song range {I.SONG_FIRST}-{I.SONG_LAST}, which Sync 7000s "
                        "rewrites.")
        if over:
            bits.append("Overwrite replaces " + ", ".join(map(str, over)) + ".")
        self.warn.setText(" ".join(bits))
        self.go.setEnabled(bool(self.plan))

    def _write(self):
        if any(I.in_song_range(p["slot"]) for p in self.plan) and QMessageBox.question(
                self, "Send", "Some land in the song range, which the next Sync 7000s writes over. Send anyway?"
        ) != QMessageBox.Yes:
            return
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
        self.t = _table(["Slot", "Patch"])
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
            QMessageBox.warning(self, APP, "Two patches can't be in one slot."); return
        fac = I.factory_slots(self.db)
        for s, n in zip(self.rec["sent"], slots):
            if fac.get(n, (None,))[0] == s["hash"]:
                I.unmark(self.rec, n)
            else:
                I.mark(self.rec, n, s["hash"], s["name"], "imported")
        self.rec["sent"] = []
        I.save(self.root, self.rec)
        self.accept()

    def _forget(self):
        self.rec["sent"] = []
        I.save(self.root, self.rec)
        self.reject()


class GetDialog(QDialog):
    """Get from the card: patches on the card that the library hasn't got, kept in Sources › User (or as a song's copy
    when the name is a song's), and - for a file named by slot, as Export names them - the slot recorded."""

    def __init__(self, parent, db, root, card):
        super().__init__(parent)
        self.db, self.root, self.card = db, root, card
        self.setWindowTitle("Get from the card")
        self.resize(820, 520)
        v = QVBoxLayout(self)
        known = {r["hash"] for r in db.q("SELECT hash FROM patch WHERE synth=?", (I.SYNTH,))}
        self.found = I.card_patches(card)
        from ..library.songcopy import song_of
        self.t = _table(["Keep", "Slot", "Patch", "What", "File"])
        self.ticks = []
        for i, x in enumerate(self.found):
            new = bool(x["hash"]) and x["hash"] not in known
            what = (x["problem"] or ("new - " + ("a song's copy" if song_of(x["name"]) else "Sources › User")
                                     if new else "in the library"))
            self.t.insertRow(i)
            cb = QCheckBox(); cb.setChecked(new and not x["problem"]); cb.setEnabled(new and not x["problem"])
            self.t.setCellWidget(i, 0, cb); self.ticks.append(cb)
            _cell(self.t, i, 1, x["slot"] or ""); _cell(self.t, i, 2, x["name"]); _cell(self.t, i, 3, what)
            _cell(self.t, i, 4, x["rel"])
        v.addWidget(QLabel(f"{len(self.found)} patch file{'s' if len(self.found) != 1 else ''} on {card}, outside "
                           f"the app's own folders."))
        v.addWidget(self.t, 1)
        self.slots = QCheckBox("Record the slots of files named by slot, as Export names them (01300-Name.qpat). "
                               f"{I.SONG_FIRST}-{I.SONG_LAST} are left to Sync 7000s.")
        self.slots.setChecked(any(x["slot"] and not I.in_song_range(x["slot"]) for x in self.found))
        v.addWidget(self.slots)
        h = QHBoxLayout(); h.addWidget(QLabel("Pack name in Sources › User:"))
        self.pack = QLineEdit(f"Iridium card {time.strftime('%Y-%m-%d')}"); h.addWidget(self.pack, 1)
        v.addLayout(h)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        bb.addButton("Keep", QDialogButtonBox.AcceptRole)
        bb.accepted.connect(self._keep); bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _keep(self):
        from ..library import songcopy
        kept = 0
        for x, cb in zip(self.found, self.ticks):
            if not cb.isChecked():
                continue
            sid = songcopy.song_of(x["name"])
            folder = (songcopy.folder_for(self.root, I.SYNTH, sid, getattr(self.parent().songs, "label", lambda s: s)(sid)
                                          if self.parent().songs is not None else sid)
                      if sid else I.user_pack_dir(self.root, self.pack.text().strip() or "Iridium card"))
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, songcopy.file_name(I.SYNTH, x["name"]))
            k = 2
            while os.path.exists(path):
                path = os.path.join(folder, songcopy.file_name(I.SYNTH, f"{x['name']} ({k})")); k += 1
            with open(path, "wb") as f:
                f.write(x["data"])
            kept += 1
        recorded = 0
        if self.slots.isChecked():
            rec = I.load(self.root)
            fac = I.factory_slots(self.db)
            for x in self.found:
                # the 7000s belong to Sync 7000s, which knows an old export from a new one; this does not
                if x["slot"] and x["hash"] and not I.in_song_range(x["slot"]):
                    if fac.get(x["slot"], (None,))[0] == x["hash"]:
                        I.unmark(rec, x["slot"])
                    else:
                        I.mark(rec, x["slot"], x["hash"], x["name"], "export")
                    recorded += 1
            I.save(self.root, rec)
        self.parent().status_lbl.setText(f"Kept {kept} patch{'es' if kept != 1 else ''} from the card"
                                         + (f"; recorded {recorded} slot{'s' if recorded != 1 else ''}" if recorded else ""))
        self.accept()


class SyncDialog(QDialog):
    """Sync 7000s (spec 32.4): the Iridium's export of 7000-7999 against the library's song copies and the last sync,
    then the whole set written back packed from 7000."""

    def __init__(self, parent, db, root, card, songs=None):
        super().__init__(parent)
        self.db, self.root, self.card, self.songs = db, root, card, songs
        self.took_in = 0
        self.replaced = {}                               # {old hash: new hash} of song copies taken in
        self.setWindowTitle("Sync 7000s")
        self.resize(860, 560)
        v = QVBoxLayout(self)
        self.head = QLabel(""); self.head.setWordWrap(True); self.head.setTextFormat(Qt.RichText)
        v.addWidget(self.head)
        self.t = _table(["Song patch", "On the Iridium", "In the app", "What happens"])
        v.addWidget(self.t, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.again = bb.addButton("Look again", QDialogButtonBox.ActionRole)
        self.go = bb.addButton("Write the set to the card", QDialogButtonBox.AcceptRole)
        self.empty = bb.addButton("There is nothing in the 7000s", QDialogButtonBox.ActionRole)
        self.empty.clicked.connect(self._nothing)
        self.empty_ok = False
        self.again.clicked.connect(self._look); bb.accepted.connect(self._write); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._look()

    def _look(self):
        self.rec = I.load(self.root)
        folder = I.newest_export(self.card)
        if folder and I.stale_export(self.rec, self.card, folder):
            folder = ""                                  # read at the last sync: it says nothing about now
        export = I.read_export(folder) if folder else {}
        if not folder and not self.empty_ok:
            self.head.setText("No new export of the 7000s is on the card. The sync deletes and rewrites the whole "
                              "range, so it has to see what is there first." + _steps([
                f"On the Iridium: Load › Actions › Export, slots <b>{I.SONG_FIRST}</b> to <b>{I.SONG_LAST}</b>, "
                "patches only, into any folder on this card.",
                "Bring the card back and press Look again.",
                "(If 7000-7999 are empty on the Iridium, press There is nothing in the 7000s.)"]))
            self.plan = []; self.t.setRowCount(0); self.go.setEnabled(False)
            return
        self.folder = folder
        self.empty.setVisible(not folder)
        self.plan = I.plan_sync(export, I.app_songs(self.db, self.root), self.rec["sync"])
        when = time.strftime("%d %b %Y %H:%M", time.localtime(os.path.getmtime(folder))) if folder else ""
        self.head.setText((f"Export read: <b>{os.path.relpath(folder, self.card)}</b> ({when}), {len(export)} patches. "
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
                _cell(self.t, i, 3, WHAT[c.what])
        self._ready()

    def _nothing(self):
        if QMessageBox.question(self, "Sync 7000s", f"Slots {I.SONG_FIRST}-{I.SONG_LAST} on the Iridium are empty? "
                                "The set will then be the app's song copies alone.") == QMessageBox.Yes:
            self.empty_ok = True
            self._look()

    def _ready(self):
        self.go.setEnabled(bool(self.plan) and not I.unresolved(self.plan))

    def _write(self):
        try:
            keep = I.result_set(self.plan)
        except ValueError as e:
            QMessageBox.warning(self, "Sync 7000s", str(e)); return
        self.took_in = self._take_in()
        I.write_set(self.card, keep)
        last = I.SONG_FIRST + len(keep) - 1
        QMessageBox.information(self, "Sync 7000s", f"The set is on the card: {len(keep)} song patches, "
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
            plan = D.plan_files(sroot, "Patches", old_paths, what="an older song copy (Sync 7000s)")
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
