"""The MPC in the main window (1.31): TARGETS › MPC by type, Send, Remove, Undo and setting a card up.

The card logic is in `sm/samples/mpc/card.py`; this is only the window's side.

Unlike the Deluge's card, an MPC change is not queued in the pending tray. There is nothing
to queue against: no preset paths to rewrite, no index to keep consistent, no card health to recheck. Each Send
or Remove says what it will do, does it, and goes in the MPC journal so Undo can put it back.

Three presses on the instrument come first every time — MENU › the Controller Mode icon › Controller Mode — and
the tree says so when the card is not there, rather than showing an empty list that looks like an MPC with
nothing on it.
"""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QMenu, QMessageBox, QTreeWidgetItem

from sm.ui import look
from sm.samples import APP_NAME
from sm.samples.library import types as stypes
from sm.samples.mpc import card as mpc
from sm.samples.settings import app_dir

log = logging.getLogger("sm.samples.mpc")

CONTROLLER = "On the MPC: MENU › the Controller Mode icon › Controller Mode. The card then appears on the PC."


class MpcMixin:
    # ---------------------------------------------------------------- state
    def _mpc_init(self):
        self.mpc = None                    # mpc.MpcCard while the card is there
        self.mpc_state = "not looked for yet"
        self.mpc_types = {}                # card rel → type list
        self.mpc_guess = {}                # card rel → (is_loop, why) for a file with no ID to go on

    def _mpc_open(self, quiet=True):
        """Open the MPC's card if it is there. Quietly does nothing when it is not — the card comes and goes with
        the cable, so absence is the normal state, not an error."""
        self.mpc = None
        remembered = (self.settings.get("mpc_card") or "").strip()
        tried = []
        for root in ([remembered] if remembered else []) + [c for c in mpc.candidates() if c != remembered]:
            if not root or not mpc.is_ours(root):
                tried.append(root)
                continue
            try:
                self.mpc = mpc.MpcCard.open(root)
                self.settings["mpc_card"] = root
                self.settings.save()
                break
            except (OSError, ValueError) as e:
                log.info("MPC card %s: %s", root, e)
                tried.append(root)
        if self.mpc is None:
            self.mpc_state = ("card not found — put it in the MPC and switch to controller mode"
                              if remembered or tried else "no card set up yet — right-click to set one up")
        else:
            self._mpc_match()
        self._build_library_root()
        if self.mpc is None and not quiet:
            QMessageBox.information(self, APP_NAME, f"No MPC card found.\n\n{CONTROLLER}\n\nIf the card has never "
                                                    "been used with this app, right-click MPC in TARGETS and choose "
                                                    "Set up a card…")

    def _lib_by_sid(self) -> dict:
        """sample ID -> the few library facts the MPC side needs: its type, audio identity and library path.

        Read off the database row by column, not through `_lib_rows`. Two reasons, and 1.31.0 was bitten by the
        first: a `sqlite3.Row` has no `.get()` and its `types` is a packed string, so a row cannot be treated as
        a plain dict — and `_lib_rows` calls `info_from_row` for every row it converts, which is fine for a list
        of a few hundred and not for fifty thousand on every refresh.

        **Cached per library generation** (1.45). This is library data, not the MPC's - every device target
        wants the same map - but it was re-queried on every call, and
        `_mpc_list` calls it every time one of its tree nodes is clicked. A `limit=10 ** 6` query against
        Nigel's 88,564 sounds, on the UI thread, once per click: `logs/frozen.txt` caught it on 10 Dec 2026.
        `_rows_gen` counts the times the library's rows change, so nothing here can go stale without it moving.
        """
        gen = getattr(self, "_rows_gen", 0)
        got = getattr(self, "_by_sid_cache", None)
        if got and got[0] == gen:
            return got[1]
        out = {}
        for r in self.libdb.query(listed=True, limit=10 ** 6):
            sid = r["sid"]
            if not sid:
                continue
            types = stypes.unpack(r["types"]) or [stypes.UNKNOWN]
            out[sid] = {"types": types, "audio": r["audio"], "rel": r["rel"], "name": r["name"],
                        "sid_name": r["sid_name"]}
        self._by_sid_cache = (gen, out)
        return out

    def _mpc_match(self):
        """Group the card's files by the type of the library sample each one's ID names."""
        self.mpc_types, self.mpc_guess = {}, {}
        if not self.mpc:
            return
        by_sid = self._lib_by_sid()
        # A file the app put there carries its ID, so its type comes from the library. Everything else — the
        # MPC's own factory content — is typed the way the rest of the app types an unknown file: by its name
        # and the folders above it. Akai's names suit that well (RnB-Kik-Deep1, RnB-Snr-Deep2).
        from sm.samples.importer import naming
        back = {v: k for k, v in naming.TYPE_DIRS.items()}
        for f in self.mpc.found:
            r = by_sid.get(f.sid) if not f.factory else None
            if r:
                self.mpc_types[f.rel] = (r["types"] or [stypes.UNKNOWN])[0]
                continue
            ty, lp, why = stypes.guess(f.rel)
            self.mpc_types[f.rel] = back.get(f.type_rel) or (ty or [stypes.UNKNOWN])[0]
            self.mpc_guess[f.rel] = (lp, why)

    # ---------------------------------------------------------------- the tree
    def _mpc_tree(self, targets):
        if self.mpc:
            counts = {}
            for t in self.mpc_types.values():
                counts[t] = counts.get(t, 0) + 1
            mine, theirs = len(self.mpc.mine), len(self.mpc.theirs)
            where = self.mpc.facts.label or self.mpc.root
            n = f"{mine:,} yours · {theirs:,} the MPC's" if theirs else f"{mine:,} on the card"
            it = QTreeWidgetItem([f"MPC  ({n} · {where})"])
            it.setData(0, Qt.UserRole, ("mpcroot", 1))
            it.setToolTip(0, "Everything on the MPC's card, by type — what the app has sent, and the MPC's own "
                             "factory samples, which are listed but never changed. Right-click for Send, Remove, "
                             "Undo and Look for the card again.")
            targets.addChild(self._bold(it))
            self._type_branch(it, counts, "mpctype")
            it.setExpanded(True)
        else:
            it = QTreeWidgetItem([f"MPC  ({self.mpc_state})"])
            it.setData(0, Qt.UserRole, ("mpcroot", None))
            it.setForeground(0, look.q("muted"))
            it.setToolTip(0, CONTROLLER)
            targets.addChild(it)

    def _mpc_list(self, folders=None, title="MPC"):
        if not self.mpc:
            return
        # 1.46.1: `labels = self.libdb.id_labels()` sat here, fetched and never read. It is SELECT * FROM
        # sid — one row per sample that has an ID, 88,564 of them on Nigel's library — built into a dict on
        # every click of an MPC tree node and thrown away. Same class as the 1.45 freezes, found by the
        # dead-code sweep rather than by a log. `by_sid` is the one that is actually used, and it is cached.
        by_sid = self._lib_by_sid()
        rows = []
        for f in self.mpc.found:
            tl = self.mpc_types.get(f.rel, stypes.UNKNOWN)
            if folders is not None and tl not in folders:
                continue
            lib = by_sid.get(f.sid) if not f.factory else None
            rows.append({"where": "mpc", "abs": self.mpc.abs(f.rel), "rel": f.rel,
                         "name": os.path.splitext(f.name)[0], "file_name": f.name,
                         "pack": f.where, "audio": (lib or {}).get("audio"),
                         "librel": (lib or {}).get("rel") or "", "sid": f.sid,
                         "factory": f.factory,          # _origin turns this into the Factory lock
                         "types": [tl], "is_loop": self.mpc_guess.get(f.rel, (False, ""))[0], "size": f.size,
                         "type_why": "the ID in its name" if lib else
                                     (self.mpc_guess.get(f.rel, (False, "its name"))[1] or "its name"),
                         "type_by_user": False})
        self._fill_rows(rows, title)

    # ---------------------------------------------------------------- the menu
    def _mpc_tree_menu(self, d, pos):
        m = QMenu(self)
        acts = {}
        if not self.mpc:
            acts[m.addAction("Look for the MPC card again")] = "open"
            acts[m.addAction("Set up a card…")] = "claim"
            # Reading needs no card: most of Akai's content is on the internal drive, which is never written to.
            acts[m.addAction("Get the MPC's own samples into the library…")] = "import"
        else:
            sel = self._mpc_chosen()
            a = m.addAction(f"Send {len(sel)} chosen sample{'' if len(sel) == 1 else 's'} to the MPC…" if sel
                            else "Send the chosen samples to the MPC…")
            a.setEnabled(bool(sel))
            acts[a] = "send"
            j = mpc.load_journal(app_dir())
            u = m.addAction(f"Undo the last MPC change ({j[-1].get('what', '')})" if j else "Undo the last MPC change")
            u.setEnabled(bool(j))
            acts[u] = "undo"
            m.addSeparator()
            acts[m.addAction("Get the MPC's own samples into the library…")] = "import"
            acts[m.addAction("Read the card again")] = "open"
        what = acts.get(m.exec(self.tree.viewport().mapToGlobal(pos)))
        if what == "open":
            self._mpc_open(quiet=False)
        elif what == "claim":
            self._mpc_claim()
        elif what == "send":
            self._mpc_send(self._mpc_chosen())
        elif what == "undo":
            self._mpc_undo()
        elif what == "import":
            self._mpc_import()

    def _mpc_chosen(self) -> list:
        """The library samples picked in the middle list. A card row or a song copy is not something to send."""
        rows = [self._row_at(i.row()) for i in self.table.selectionModel().selectedRows()]
        return [r for r in rows if r and r.get("where") == "lib" and r.get("abs")]

    def _mpc_import(self):
        """Get from the MPC… — read the instrument's own samples into the library (1.32)."""
        from sm.samples.ui.mpc_import import ImportDialog
        root = self.settings.get("library_root") or ""
        if not root or not os.path.isdir(root):
            QMessageBox.information(self, APP_NAME, "Set the library folder first.")
            return
        kits = ""
        if self.hooks and hasattr(self.hooks, "kits_root"):
            kits = self.hooks.kits_root() or ""
        if ImportDialog(self, root, self.mpc, kits_root=kits).exec() == QDialog.Accepted:
            self._scan_library()

    # ---------------------------------------------------------------- setting a card up
    def _mpc_claim(self):
        """Mark a drive as the MPC's card. Asked for every time, never done on the app's own initiative — a drive
        letter in controller mode is not proof of which device is on the end of it."""
        start = (self.settings.get("mpc_card") or "")
        root = QFileDialog.getExistingDirectory(self, "Which drive is the MPC's SD card?", start)
        if not root:
            return
        if mpc.is_ours(root):
            QMessageBox.information(self, APP_NAME, f"{root} is already set up.")
        else:
            hint = "" if mpc.looks_like_mpc(root) else ("\n\nNote: this drive has none of an MPC's own folders on "
                                                        "it, so check it really is the card before going on.")
            if QMessageBox.question(self, APP_NAME,
                                    f"Set {root} up as the MPC's card?\n\nThe app writes a marker there and will "
                                    f"only ever write inside a folder called {mpc.HOME}, so nothing of the MPC's "
                                    f"own is touched.{hint}",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
            try:
                mpc.claim(root)
            except OSError as e:
                QMessageBox.warning(self, APP_NAME, f"Couldn't set that drive up: {e}")
                return
        self.settings["mpc_card"] = root
        self.settings.save()
        self._mpc_open(quiet=False)

    # ---------------------------------------------------------------- sending
    def _mpc_send(self, rows):
        rows = [r for r in (rows or []) if r.get("abs") and os.path.isfile(r["abs"])]
        if not self.mpc or not rows:
            QMessageBox.information(self, APP_NAME, "Choose samples in the library first, then send them.")
            return
        labels = self.libdb.id_labels()
        plan, already, imported = [], 0, 0
        on_card = self.mpc.by_sid()
        # The round-trip guard (1.32). A sample read off the MPC is already on the instrument under Akai's own
        # name, which carries no ID — so without this the app would write a second copy of the same audio onto
        # the same card. The record is the only thing that knows.
        from sm.samples.mpc import getmpc
        theirs = getmpc.load_record(self.settings.get("library_root") or "").audios()
        for r in rows:
            if r.get("audio") and r["audio"] in theirs:
                imported += 1
                continue
            label = labels.get(r.get("audio")) or os.path.splitext(os.path.basename(r["abs"]))[0]
            sid = mpc.sid_of(label)
            if sid and sid in on_card:
                already += 1
                continue
            tl = (r.get("types") or [stypes.UNKNOWN])[0]
            plan.append((r["abs"], self.mpc.dest_for(tl, label)))
        if not plan:
            QMessageBox.information(self, APP_NAME,
                                    f"All {already + imported:,} of those are already on the MPC."
                                    + (f"\n\n{imported:,} of them came from the MPC in the first place."
                                       if imported else ""))
            return
        extra = f"\n\n{already:,} already on the card and left alone." if already else ""
        if imported:
            extra += (f"\n\n{imported:,} came from the MPC in the first place, so they are on it already "
                      "under Akai's own names and are not sent back.")
        if QMessageBox.question(self, APP_NAME,
                                f"Send {len(plan):,} sample{'' if len(plan) == 1 else 's'} to the MPC?\n\n"
                                f"They go to {mpc.SAMPLES}\\ on the card, sorted by type and named after their "
                                f"IDs.{extra}",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
            return
        sent, problems = [], []
        for local, rel in plan:
            try:
                sent.append(self.mpc.send(local, rel))
            except OSError as e:
                problems.append(f"{os.path.basename(local)}: {e}")
        if sent:
            mpc.add_journal(app_dir(), {"action": "send", "rels": sent,
                                        "what": f"sent {len(sent):,}"})
        self.mpc.scan()
        self._mpc_match()
        self._build_library_root()
        msg = f"{len(sent):,} sent to the MPC."
        if problems:
            msg += "\n\nThese didn't go:\n• " + "\n• ".join(problems[:10])
        msg += "\n\nThe MPC reads the card as it browses, so they are there to load now."
        QMessageBox.information(self, APP_NAME, msg)

    # ---------------------------------------------------------------- removing and undo
    def _mpc_remove(self, rows):
        rows = [r for r in (rows or []) if r.get("where") == "mpc" and r.get("rel")]
        locked = [r for r in rows if r.get("factory")]
        rels = [r["rel"] for r in rows if not r.get("factory")]
        if not self.mpc:
            return
        if not rels:
            QMessageBox.information(self, APP_NAME,
                                    "Those are the MPC's own samples. The app lists them so you can see what is "
                                    "on the card, but never changes them — only what it sent can be removed.")
            return
        if QMessageBox.question(self, APP_NAME,
                                f"Remove {len(rels):,} sample{'' if len(rels) == 1 else 's'} from the MPC?\n\n"
                                f"Nothing is deleted — they move to {mpc.TRASH}\\ on the card, and Undo puts them "
                                "back.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        gone, problems = [], []
        if locked:
            problems.append(f"{len(locked):,} of the MPC's own left alone")
        for rel in rels:
            try:
                gone.append(self.mpc.remove(rel))
            except OSError as e:
                problems.append(f"{rel}: {e}")
        if gone:
            mpc.add_journal(app_dir(), {"action": "remove", "trashed": gone,
                                        "what": f"removed {len(gone):,}"})
        self.mpc.scan()
        self._mpc_match()
        self._build_library_root()
        if problems:
            QMessageBox.warning(self, APP_NAME, "Some didn't move:\n• " + "\n• ".join(problems[:10]))

    def _mpc_undo(self):
        if not self.mpc:
            QMessageBox.information(self, APP_NAME, f"The MPC card isn't there.\n\n{CONTROLLER}")
            return
        last = mpc.load_journal(app_dir())
        if not last:
            return
        entry = last[-1]
        problems = []
        if entry.get("action") == "send":
            for rel in entry.get("rels", []):
                try:
                    self.mpc.remove(rel)
                except OSError as e:
                    problems.append(f"{rel}: {e}")
        elif entry.get("action") == "remove":
            for trashed in entry.get("trashed", []):
                try:
                    self.mpc.put_back(trashed)
                except (OSError, FileExistsError) as e:
                    problems.append(str(e))
        mpc.pop_journal(app_dir())
        self.mpc.scan()
        self._mpc_match()
        self._build_library_root()
        if problems:
            QMessageBox.warning(self, APP_NAME, "Some of it was left as it was:\n• " + "\n• ".join(problems[:10]))
