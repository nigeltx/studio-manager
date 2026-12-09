"""MPC kits — the window side of normalizing, reverting and checking (1.33).

A mixin of the Kits MainWindow, the way `syntakt_ui` and `mpc_ui` are mixins in Samples. One dialog is the
whole feature, because the three things Nigel asked for are three columns of one list rather than three
screens: every drum program the app can see, what state it is in, and what can be done about it.

Nothing is written until he presses Normalize, and the plan is built by reading only — so opening the dialog
on a card is always safe, including on a card that has never been touched.

**Where it looks.** The marked MPC card, which `sm/samples/mpc/card.py` identifies by the app's own marker
rather than by a drive letter, plus one named folder on the MPC's internal drive. The internal drive is
otherwise off limits and stays that way: `Expansions` is the single exception Nigel granted (8 December 2026),
existing programs there may be rewritten, and nothing may be created or deleted. `Features`, `MPC Documents`,
`Synths` and `Splice` are not reachable from here at all.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from sm.ui import style
from sm.ui.jobs import Job, run_job
from sm.kits.library import mpcnorm as N, mpcrecord as R

COLUMNS = ("Pack", "Kit", "Where", "State", "Voices", "Silent")

# The one folder on the internal drive the app may write to, and the ones it may not. Spelled out rather
# than implied, because the whole drive is otherwise out of bounds and a typo here would be expensive.
INTERNAL_OK = "Expansions"
INTERNAL_NEVER = ("Features", "MPC Documents", "Synths", "Splice")


def places(settings=None) -> list[tuple[str, str]]:
    """[(label, folder)] the app may read programs from and write them back to.

    The card first, because that is the one the app owns. The internal drive's Expansions folder only when
    Nigel has pointed the setting at it — it is never discovered by guessing a drive letter, since guessing
    wrong here means writing into somebody else's instrument.
    """
    out = []
    try:
        from sm.samples.mpc import card as mpccard
        for root in mpccard.candidates():
            if mpccard.is_ours(root):
                out.append(("MPC card", root))
                break
    except Exception:                                       # Samples not built yet, or no drive
        pass
    folder = ((settings or {}).get("mpc_expansions") or "").strip()
    if folder and os.path.isdir(folder):
        if os.path.basename(os.path.normpath(folder)).lower() != INTERNAL_OK.lower():
            folder = os.path.join(folder, INTERNAL_OK)
        if os.path.isdir(folder):
            out.append(("Internal drive", folder))
    return out


def survey(found_places: list[tuple[str, str]], record: R.Record) -> list[dict]:
    """One row per drum program across every place: its plan, its state, and what to offer.

    Reading only. The plan is built even for a program that is already normalized, because that is what
    makes "Normalize again" able to say whether this version would place more voices than the last one did.
    """
    rows = []
    for label, root in found_places:
        for plan in N.plan_folder(root):
            state, why = record.state_of(plan.path, plan.pack, plan.name)
            entry = record.get(plan.pack, plan.name) or {}
            rows.append({
                "plan": plan, "where": label, "state": state, "why": why, "entry": entry,
                "path": plan.path, "pack": plan.pack, "name": plan.name,
            })
    rows.sort(key=lambda r: (r["where"], r["pack"].lower(), r["name"].lower()))
    return rows


class MpcKitsDialog(QDialog):
    """The list, and the three things that can be done to a row."""

    def __init__(self, parent, rows: list[dict], record: R.Record):
        super().__init__(parent)
        self.setWindowTitle("MPC kits")
        self.rows, self.record = rows, record
        self.resize(1040, 560)

        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("MPC kits")))
        n_ok = sum(1 for r in rows if r["state"] == R.OK)
        n_lost = sum(1 for r in rows if r["state"] == R.LOST)
        n_new = sum(1 for r in rows if r["state"] == R.UNKNOWN)
        head = (f"{len(rows):,} drum programs — {n_ok:,} normalized, {n_new:,} not yet"
                + (f", {n_lost:,} overwritten since" if n_lost else ""))
        v.addWidget(style.muted(QLabel(head)))
        v.addWidget(style.muted(QLabel(
            "Normalizing rewrites only which note each pad answers, so the kit sounds exactly as it does now. "
            "A voice the kit hasn't got is parked on an empty pad, so that row stays silent rather than firing "
            "the wrong drum. The original is kept in the library and Revert puts it back.")))

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        style.table(self.table)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.addWidget(self.table, 1)
        self._fill()

        row = QHBoxLayout()
        self.note = style.muted(QLabel(""))
        row.addWidget(self.note, 1)
        self.norm_btn = QPushButton("Normalize")
        self.norm_btn.setToolTip("Write the app's note map into the selected kits, keeping each original first")
        self.norm_btn.clicked.connect(self.accept)
        self.revert_btn = QPushButton("Revert")
        self.revert_btn.setToolTip("Put Akai's original back over the selected kits")
        self.revert_btn.clicked.connect(self._revert)
        close = QPushButton("Close"); close.clicked.connect(self.reject)
        for b in (self.revert_btn, self.norm_btn, close):
            row.addWidget(b)
        close.setDefault(True)
        v.addLayout(row)
        self.table.itemSelectionChanged.connect(self._selection)
        self._selection()

    # ------------------------------------------------------------------ the list
    def _fill(self):
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            plan = r["plan"]
            voices = "—" if not plan.ok else f"{plan.filled} of {len(N.notes_of_standard())}"
            silent = "—" if not plan.ok else (", ".join(plan.missing) or "none")
            state = R.STATE_LABEL.get(r["state"], r["state"])
            if plan.problem:
                state, silent = "Can't — " + plan.problem, "—"
            elif r["entry"].get("by") == "hand":
                state += " (by hand)"
            cells = (r["pack"], r["name"], r["where"], state, voices, silent)
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
                it.setData(Qt.UserRole, i)
                # No colour on the state: the app's own rule is that the words say it (style.pill, 1.9), and
                # "Overwritten — normalize again" says it plainly enough without a red cell.
                it.setToolTip(r["why"] if c == 3 else text)
                self.table.setItem(i, c, it)
        self.table.resizeColumnsToContents()

    def picked(self) -> list[dict]:
        seen, out = set(), []
        for it in self.table.selectedItems():
            i = it.data(Qt.UserRole)
            if i not in seen:
                seen.add(i)
                out.append(self.rows[i])
        return out

    def _selection(self):
        picked = self.picked()
        can_norm = [r for r in picked if r["plan"].ok]
        can_revert = [r for r in picked if self.record.original_for(r["pack"], r["name"])]
        self.norm_btn.setEnabled(bool(can_norm))
        self.revert_btn.setEnabled(bool(can_revert))
        if not picked:
            self.note.setText("Select the kits to work on.")
        else:
            refused = len(picked) - len(can_norm)
            bits = [f"{len(can_norm)} to normalize"]
            if refused:
                bits.append(f"{refused} the app can't (no kick)")
            if can_revert:
                bits.append(f"{len(can_revert)} can be reverted")
            self.note.setText(" · ".join(bits))

    def _revert(self):
        picked = [r for r in self.picked() if self.record.original_for(r["pack"], r["name"])]
        if not picked:
            return
        ask = QMessageBox.question(
            self, "Revert",
            f"Put Akai's original back over {len(picked)} kit{'s' if len(picked) != 1 else ''}?\n\n"
            "The app's note map goes, so a pattern will play whatever Akai put on each pad again.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ask != QMessageBox.Yes:
            return
        done, failed = 0, []
        for r in picked:
            try:
                self.record.revert(r["path"], r["pack"], r["name"])
                done += 1
            except (OSError, FileNotFoundError) as e:
                failed.append(f"{r['name']}: {e}")
        self.record.save()
        msg = f"{done} reverted."
        if failed:
            msg += "\n\nNot reverted:\n" + "\n".join(failed[:8])
        QMessageBox.information(self, "Revert", msg)
        self.done(2)                                        # the window rescans and reopens


class MpcNormMixin:
    """Mixed into the Kits MainWindow."""

    def mpc_kits(self):
        """MPC kits… — survey every place, then show the dialog."""
        found = places(getattr(self, "settings", None) or
                       (self.hooks.settings() if self.hooks and hasattr(self.hooks, "settings") else {}))
        if not found:
            QMessageBox.information(
                self, "MPC kits",
                "No MPC found.\n\n"
                "Put the SD card in the PC, or on the MPC press MENU, the Controller Mode icon, then "
                "Controller Mode. The card has to be one this app has claimed — Samples ▸ TARGETS ▸ MPC "
                "claims it the first time you send to it.\n\n"
                "To include the kits on the MPC's internal drive, point Settings ▸ MPC Expansions at its "
                "Expansions folder.")
            return

        self.statusBar().showMessage("Reading the MPC's drum programs…")
        record = R.Record(self.root)
        self._adopt_by_hand(found, record)

        def work(progress=None):
            return survey(found, record)

        def failed(msg):
            self.statusBar().clearMessage()
            QMessageBox.warning(self, "MPC kits", f"Could not read the MPC.\n\n{msg}")

        def done(rows):
            self.statusBar().clearMessage()
            if not rows:
                QMessageBox.information(self, "MPC kits",
                                        "No drum programs found in " +
                                        " or ".join(label for label, _r in found) + ".")
                return
            dlg = MpcKitsDialog(self, rows, record)
            out = dlg.exec()
            if out == 2:                                    # reverted — read it all again
                self.mpc_kits()
                return
            if out != QDialog.Accepted:
                return
            self._normalize_mpc([r for r in dlg.picked() if r["plan"].ok], record)

        run_job(Job(work), done=done, failed=failed)

    def _adopt_by_hand(self, found: list[tuple[str, str]], record: R.Record) -> int:
        """Take the 8 December 2026 by-hand run into the record, once.

        That run kept its originals on the card, under `Samples\\_Studio Manager\\MPC originals`, which is
        exactly the arrangement Nigel decided against — a backup on the card dies with the card. So this
        copies them into the library as it adopts them, and from then on the card copy is only a spare.

        It is not in `sm/migrations.py` on purpose: those run at start-up, before any library is read, and
        must not depend on a card being in the slot. This one needs the card, so it belongs where the card is
        already in hand.
        """
        legacy = []
        for _label, root in found:
            drive = os.path.splitdrive(root)[0] + os.sep
            cand = os.path.join(drive, "Samples", "_Studio Manager", R.ORIGINALS)
            if os.path.isdir(cand):
                legacy.append(cand)
        if not legacy:
            return 0
        wanted = {}
        for cand in legacy:
            for pack in sorted(os.listdir(cand)):
                pdir = os.path.join(cand, pack)
                if not os.path.isdir(pdir):
                    continue
                for name in sorted(os.listdir(pdir)):
                    if not N.is_program(name):
                        continue
                    key = R.key_of(pack, name)
                    if key in record.entries:
                        continue
                    for _label, root in found:                   # where does the live program sit?
                        for here, _dirs, files in os.walk(root):
                            if name in files:
                                wanted[key] = os.path.join(here, name)
                                break
                        if key in wanted:
                            break
        if not wanted:
            return 0
        ask = QMessageBox.question(
            self, "MPC kits",
            f"{len(wanted):,} kits on this MPC were normalized by hand, before the app could do it.\n\n"
            "Take them into the app's record, so it can tell you if an update undoes one? The originals kept "
            "on the card are copied into the library at the same time.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ask != QMessageBox.Yes:
            return 0
        taken, skipped = R.adopt(self.root, legacy[0], wanted, where="card")
        record.load()
        QMessageBox.information(self, "MPC kits",
                                f"{taken:,} taken into the record"
                                + (f", {skipped:,} skipped (no original kept)" if skipped else "") + ".")
        return taken

    def _normalize_mpc(self, rows: list[dict], record: R.Record):
        """Keep each original, write each plan, record it. On the shared job helper, because 450 programs at
        a few hundred kilobytes each is seconds of work and 1.28.1 is the lesson about doing that on the UI
        thread."""
        if not rows:
            return
        self.statusBar().showMessage(f"Normalizing {len(rows)} kits…")

        def work(progress=None):
            done, failed = [], []
            for i, r in enumerate(rows):
                if progress:
                    progress(i, len(rows), r["name"])
                try:
                    kept = record.keep_original(r["path"], r["pack"])
                    r["plan"].write()
                    record.put(r["plan"], r["path"], where=r["where"], original=kept)
                    done.append(r["name"])
                except (OSError, ValueError, N.Unreadable) as e:
                    failed.append(f"{r['name']}: {e}")
            record.save()
            return done, failed

        def progress(i, n, name):
            self.statusBar().showMessage(f"Normalizing {i + 1} of {n} — {name}")

        def failed_all(msg):
            self.statusBar().clearMessage()
            QMessageBox.warning(self, "MPC kits", f"Normalizing stopped.\n\n{msg}")

        def done(res):
            ok, bad = res
            self.statusBar().clearMessage()
            msg = f"{len(ok)} kit{'s' if len(ok) != 1 else ''} normalized."
            if ok:
                msg += ("\n\nThe originals are kept in the library, under "
                        f"{R.ORIGINALS}, and Revert puts any of them back.")
            if bad:
                msg += "\n\nNot written:\n" + "\n".join(bad[:8])
            QMessageBox.information(self, "MPC kits", msg)

        run_job(Job(work, wants_progress=True), done=done, failed=failed_all, progress=progress)
