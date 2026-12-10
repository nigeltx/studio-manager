"""MPC kits — the window side of normalizing, reverting and checking (1.33).

A mixin of the Kits MainWindow, the way `syntakt_ui` and `mpc_ui` are mixins in Samples. One dialog is the
whole feature, because the three things Nigel asked for are three columns of one list rather than three
screens: every drum program the app can see, what state it is in, and what can be done about it.

Nothing is written until he presses Normalize, and the plan is built by reading only — so opening the dialog
on a card is always safe, including on a card that has never been touched.

**Where it looks.** The marked MPC card, and nothing else. `sm/samples/mpc/card.py` identifies it by the
app's own marker rather than by a drive letter.

1.33 could also write to one named folder on the MPC's internal drive - `Expansions`, the single exception
Nigel granted on 8 December 2026. **That exception was withdrawn on 9 December**, in his words: *remove the
exception for writing to the internal drive. I just moved all the expansions from there to the SD Card.*
So the internal drive is now never written to at all, by anything, and there is no setting that could point
at it. Reading is untouched - Samples' Get from the MPC still imports from any folder, because reading is
not writing.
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

def places() -> list[tuple[str, str]]:
    """[(label, folder)] the app may read programs from and write them back to: the marked card, and only it.

    1.33.5: the internal drive is gone from this list and there is no setting that could put it back. It
    carried one writable folder until Nigel moved every expansion onto the card and withdrew the exception,
    and a capability nothing needs is better removed than left switched off - a setting pointing at a drive
    the app must not write to is a loaded gun with the safety on.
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
    return out


def survey(found_places: list[tuple[str, str]], record: R.Record) -> list[dict]:
    """One row per drum program across every place: its plan, its state, and what to offer.

    Reading only. The plan is built even for a program that is already normalized, because that is what
    makes "Normalize again" able to say whether this version would place more voices than the last one did.
    """
    rows = []
    for label, root in found_places:
        for plan in N.plan_folder(root):
            state, why = record.state_of(plan.path, plan.pack_id, plan.name)
            entry = record.get(plan.pack_id, plan.name) or {}
            rows.append({
                "plan": plan, "where": label, "state": state, "why": why, "entry": entry,
                "path": plan.path, "pack": plan.pack, "pack_id": plan.pack_id,
                "genre": plan.genre, "name": plan.name,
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
        can_revert = [r for r in picked if self.record.original_for(r["pack_id"], r["name"])]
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
        picked = [r for r in self.picked() if self.record.original_for(r["pack_id"], r["name"])]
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
                # 1.33.9: the IDENTIFIER, not the title. `original_for` above is given `pack_id`, so the
                # button enabled correctly and then every revert raised FileNotFoundError - Revert has
                # been dead since the 1.33.6 re-key, in the one feature that makes normalizing reversible.
                self.record.revert(r["path"], r["pack_id"], r["name"])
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
        found = places()
        if not found:
            QMessageBox.information(
                self, "MPC kits",
                "No MPC card found.\n\n"
                "Put the SD card in the PC, or on the MPC press MENU, the Controller Mode icon, then "
                "Controller Mode.\n\n"
                "The card also has to be one this app has set up: in Samples, right-click MPC under TARGETS "
                "and choose Set up a card…")
            return

        self.statusBar().showMessage("Reading the MPC's drum programs…")
        record = R.Record(self.root)
        # the rebuild comes FIRST (1.33.7). Adopting first adds an entry per kept original under the new
        # keys, which doubled Nigel's record to 1,108 before the rebuild had even looked at it.
        if not self._rekey_record(found, record):
            return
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

    def _rekey_record(self, found, record) -> bool:
        """Re-key a record written before 1.33.6. Returns False only if Nigel cancels.

        The old key was `<parent folder>/<file name>`, which filed 74 of Nigel's kits under a pack called
        "Drums" and let two packs collide on one entry; and because the internal drive's label was part of
        it, moving the expansions onto the card made 90 kits look new and they were normalized twice. His
        record held 655 entries for 432 kits.

        This has to happen before the survey, or every entry would read as never normalized and the window
        would offer to normalize all 432 again. It is asked for rather than silent, because it rewrites the
        bookkeeping the whole feature rests on.
        """
        stale = [k for k, e in record.entries.items() if not e.get("pack_id")]
        if not stale:
            return True
        # 1.33.9. A rebuild can only help an entry whose program it can still find AND whose key names
        # the wrong pack, so that is what is tested - against the disk, not against the shape of a key.
        # "This entry has no pack_id" offered the rebuild for ever on thirteen of Nigel's: ten are
        # programs inside Akai demo projects, which `plan_folder` skips by design from 1.33.6 and no
        # rebuild will ever reach, and three came from `adopt`, whose keys were right all along.
        # `program_paths` opens nothing, so this is a directory walk plus one `Expansion.xml` lookup per
        # stale entry - not a pass over 432 programs.
        here: dict = {}
        try:
            for _label, root in found:
                for name, path in N.program_paths(root).items():
                    here.setdefault(name, path)
            seen_here = [k for k in stale if k.rpartition("/")[2] in here]
            worth = [k for k in seen_here
                     if k.rpartition("/")[0] != R.pack_id_for(here[k.rpartition("/")[2]])]
        except OSError:
            seen_here, worth = [], stale                    # cannot tell - ask rather than skip silently
        # Where the disk confirms the key is already right, the entry only lacks the field: fill it in so
        # the card is not walked for it on every open. Only for entries whose program was actually found -
        # an absent one proves nothing, and writing a pack identifier nobody confirmed is how the record
        # went wrong in the first place. The key stays the authority; it is what every lookup uses.
        fixed = [k for k in seen_here if k not in worth]
        if fixed:
            for k in fixed:
                record.entries[k]["pack_id"] = k.rpartition("/")[0]
            record.save()
        if not worth:
            return True
        self.statusBar().showMessage("Checking the MPC kit record…")
        try:
            seen = []
            for _label, root in found:
                for plan in N.plan_folder(root):
                    seen.append((plan.pack_id, plan.pack, plan.name, N.sha1(plan.path)))
        except OSError as e:
            self.statusBar().clearMessage()
            QMessageBox.warning(self, "MPC kits", f"Could not read the MPC.\n\n{e}")
            return False
        self.statusBar().clearMessage()
        plan = R.rekey(record, seen)
        kits = len({n for _p, _t, n, _s in seen})
        lines = [f"This record was written before the kit identities were fixed, so it has "
                 f"{len(record.entries)} entries for {kits} kits on the card.",
                 "",
                 f"• {len(plan['moves'])} matched by content and will be re-filed under their real pack",
                 f"• {len(plan['orphans'])} superseded entries will be dropped",
                 f"• {len(plan['fresh'])} kits are not in the record at all and stay that way"]
        if plan["absent"]:
            lines += ["", f"• {len(plan['absent'])} entries are for kits that are not on this card — another "
                          "card, or a drive that is not plugged in. They are left alone."]
        if plan["vague"]:
            lines += ["", f"{len(plan['vague'])} could be either of two older entries. Those are left exactly "
                          "as they are, and I will name them when this is done."]
        lines += ["", "Every kept original is copied, never moved, so Akai's untouched files stay where they "
                      "are as well as being re-filed. Nothing on the MPC is touched."]
        if QMessageBox.question(self, "Rebuild the MPC kit record", "\n".join(lines),
                                QMessageBox.Ok | QMessageBox.Cancel) != QMessageBox.Ok:
            return False
        out = R.apply_rekey(record, plan)
        record.save(drop=out["retire"])
        said = f"Record rebuilt: {out['kept']} kits, {out['dropped']} superseded entries dropped"
        if out["copied"]:
            said += f", {len(out['copied'])} originals re-filed"
        if out["failed"]:
            said += f" — {len(out['failed'])} originals could not be copied"
        self.statusBar().showMessage(said, 10000)
        if plan["vague"]:
            told = "\n".join(f"    {name}   —   {title}" for _k, name, title, _olds in plan["vague"][:12])
            more = "" if len(plan["vague"]) <= 12 else f"\n    …and {len(plan['vague']) - 12} more"
            QMessageBox.information(
                self, "Kits the rebuild could not pin down",
                f"{len(plan['vague'])} of these could be either of two older records, so both were left "
                "exactly as they are and nothing was thrown away. They are still normalized on the MPC; it "
                "is only the bookkeeping that has two candidates.\n\n" + told + more +
                "\n\nNormalizing one again will file it correctly.")
        return True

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
        # Where the live programs are. 1.33.8: this used a raw `os.walk`, which walks the app's OWN folder
        # too — so for a kit whose pack folder had been renamed it found the BACKUP inside
        # `Samples\_Studio Manager\MPC originals` and adopted that as the live program, keyed off the
        # originals folder. 411 of Nigel's kits were recorded twice that way. `plan_folder` already skips
        # `marker.SKIP`, `_[TrackData]` and `_[ProjectData]`, and it resolves each program's real pack.
        live: dict[str, str] = {}
        for _label, root in found:
            for plan in N.plan_folder(root):
                live.setdefault(plan.name, plan.path)
        wanted = {}
        for cand in legacy:
            for pack in sorted(os.listdir(cand)):
                pdir = os.path.join(cand, pack)
                if not os.path.isdir(pdir):
                    continue
                for name in sorted(os.listdir(pdir)):
                    if N.is_program(name) and name in live:
                        wanted[R.key_of(pack, name)] = live[name]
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
                    kept = record.keep_original(r["path"], r["pack"], r.get("pack_id", ""))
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
