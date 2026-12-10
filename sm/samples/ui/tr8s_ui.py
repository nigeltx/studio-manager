"""The TR-8S in the main window (1.45): TARGETS › TR-8S by type, Send, Remove, Undo and setting a card up.

The card logic is in `sm/samples/tr8s/card.py`; this is only the window's side, the same split as the MPC's
and the Syntakt's. Like both of those and unlike the Deluge's card, a change here is not queued in the pending
tray: there are no preset paths to rewrite and no card health to recheck, so each Send or Remove says what it
will do, does it, and goes in the journal so Undo can put it back.

**Storage mode is a reboot, not a menu**, which is the one thing that makes this target feel different from
the MPC's. Nigel: *It has a storage mode by holding shift before i plug the usb cable into the computer*. So
the card is absent most of the time, and while it is present the TR-8S is a disk rather than an instrument —
it is not answering MIDI, so Patterns cannot send to it at the same time. The tree says which of those states
it is in rather than showing an empty list, which would read as a TR-8S with nothing on it.
"""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QMenu, QMessageBox, QTreeWidgetItem

from sm.samples import APP_NAME
from sm.samples.library import types as stypes
from sm.samples.settings import app_dir
from sm.samples.tr8s import card as tr8s

log = logging.getLogger("sm.samples.tr8s")

STORAGE = ("On the TR-8S: hold SHIFT while you plug the USB cable in. The card then appears on the PC. "
           "While it is there the TR-8S is a disk, not an instrument, so it will not answer MIDI.")


class Tr8sMixin:
    # ---------------------------------------------------------------- state
    def _tr8s_init(self):
        self.tr8s = None                      # tr8s.Tr8sCard while the card is mounted
        self.tr8s_state = "not looked for yet"
        self.tr8s_types = {}                  # card rel -> type name
        self.tr8s_loop = {}                   # card rel -> is_loop, for a file with no ID to go on

    def _tr8s_open(self, quiet=True):
        """Open the TR-8S's card if it is there. Absence is the ordinary case — storage mode is something
        Nigel has to choose — so this is quiet by default and never reports a fault for not finding one.

        Looked for on every refresh and not behind any other condition, which is the 1.42.2 lesson: the MPC
        was sought only when the Deluge's card or the Syntakt happened to be present, so with neither it never
        looked at all and the tree kept the words `_mpc_init` writes before anything has happened.
        """
        self.tr8s = None
        remembered = (self.settings.get("tr8s_card") or "").strip()
        tried = []
        for root in ([remembered] if remembered else []) + [c for c in tr8s.candidates() if c != remembered]:
            try:
                self.tr8s = tr8s.Tr8sCard.open(root)
                self.settings["tr8s_card"] = root
                self.settings.save()
                break
            except (OSError, ValueError) as e:
                log.info("TR-8S card %s: %s", root, e)
                tried.append(root)
        if self.tr8s is None:
            self.tr8s_state = ("card not found — hold SHIFT while plugging the USB cable in"
                               if remembered or tried else "no card set up yet — right-click to set one up")
        else:
            self._tr8s_match()
        if self.tr8s is None and not quiet:
            QMessageBox.information(self, APP_NAME, f"No TR-8S card found.\n\n{STORAGE}\n\nIf the card has "
                                                    "never been used with this app, right-click TR-8S in "
                                                    "TARGETS and choose Set up a card…")

    def _tr8s_match(self):
        """Group the card's files by the type of the library sample each one's ID names."""
        self.tr8s_types, self.tr8s_loop = {}, {}
        if not self.tr8s:
            return
        by_sid = self._lib_by_sid()           # library data, cached per library generation (see mpc_ui)
        # The folder a file sits in under SAMPLE IS a type name here, because that is how the app writes them.
        # Mapping it back is safe only because every type folder has a distinct last segment, which
        # `tests/samples/test_tr8s_card.py` freezes — on the MPC the same map is keyed on `DRUMS/KICK`.
        from sm.samples.importer import naming
        back = {v.split("/")[-1]: k for k, v in naming.TYPE_DIRS.items()}
        for f in self.tr8s.found:
            r = by_sid.get(f.sid) if not f.factory else None
            if r:
                self.tr8s_types[f.rel] = (r["types"] or [stypes.UNKNOWN])[0]
                self.tr8s_loop[f.rel] = False
                continue
            # Put there by hand, so it carries no ID and is typed the way the app types any unknown file: by
            # its name, then the folder above it.
            ty, lp, _why = stypes.guess(f.rel)
            self.tr8s_types[f.rel] = back.get(f.type_rel) or (ty or [stypes.UNKNOWN])[0]
            self.tr8s_loop[f.rel] = lp

    # ---------------------------------------------------------------- the tree
    def _tr8s_tree(self, targets):
        if self.tr8s:
            counts = {}
            for t in self.tr8s_types.values():
                counts[t] = counts.get(t, 0) + 1
            mine, theirs = len(self.tr8s.mine), len(self.tr8s.theirs)
            where = self.tr8s.facts.label or self.tr8s.root
            n = f"{mine:,} yours · {theirs:,} its own" if theirs else f"{mine:,} on the card"
            it = QTreeWidgetItem([f"TR-8S  ({n} · {where})"])
            it.setData(0, Qt.UserRole, ("tr8sroot", 1))
            it.setToolTip(0, "Everything under ROLAND\\TR-8S\\SAMPLE, by type. Samples put there by hand are "
                             "listed but never changed. Right-click for Send, Remove, Undo and Look for the "
                             "card again.")
            targets.addChild(self._bold(it))
            self._type_branch(it, counts, "tr8stype")
            it.setExpanded(True)
        else:
            it = QTreeWidgetItem([f"TR-8S  ({self.tr8s_state})"])
            it.setData(0, Qt.UserRole, ("tr8sroot", None))
            it.setForeground(0, Qt.gray)
            it.setToolTip(0, STORAGE)
            targets.addChild(it)

    def _tr8s_list(self, folders=None, title="TR-8S"):
        if not self.tr8s:
            return
        by_sid = self._lib_by_sid()
        rows = []
        for f in self.tr8s.found:
            tl = self.tr8s_types.get(f.rel, stypes.UNKNOWN)
            if folders is not None and tl not in folders:
                continue
            lib = by_sid.get(f.sid) if not f.factory else None
            rows.append({"where": "tr8s", "abs": self.tr8s.abs(f.rel), "rel": f.rel,
                         "name": os.path.splitext(f.name)[0], "file_name": f.name,
                         "pack": f.where, "audio": (lib or {}).get("audio"),
                         "librel": (lib or {}).get("rel") or "", "sid": f.sid,
                         "factory": f.factory,
                         "types": [tl], "is_loop": self.tr8s_loop.get(f.rel, False), "size": f.size,
                         "type_why": "the ID in its name" if lib else "its name",
                         "type_by_user": False})
        self._fill_rows(rows, title)

    # ---------------------------------------------------------------- the menu
    def _tr8s_tree_menu(self, d, pos):
        m = QMenu(self)
        acts = {}
        if not self.tr8s:
            acts[m.addAction("Look for the TR-8S card again")] = "open"
            acts[m.addAction("Set up a card…")] = "claim"
        else:
            sel = self._tr8s_chosen()
            a = m.addAction(f"Send {len(sel)} chosen sample{'' if len(sel) == 1 else 's'} to the TR-8S…" if sel
                            else "Send the chosen samples to the TR-8S…")
            a.setEnabled(bool(sel))
            acts[a] = "send"
            j = self._tr8s_journal_all()
            u = m.addAction(f"Undo the last TR-8S change ({j[-1].get('what', '')})" if j
                            else "Undo the last TR-8S change")
            u.setEnabled(bool(j))
            acts[u] = "undo"
            m.addSeparator()
            acts[m.addAction("Read the card again")] = "open"
        what = acts.get(m.exec(self.tree.viewport().mapToGlobal(pos)))
        if what == "open":
            self._tr8s_open(quiet=False)
            self._build_library_root()
        elif what == "claim":
            self._tr8s_claim()
        elif what == "send":
            self._tr8s_send(self._tr8s_chosen())
        elif what == "undo":
            self._tr8s_undo()

    def _tr8s_chosen(self) -> list:
        """The library samples picked in the middle list. A card row or a song copy is not something to send."""
        rows = [self._row_at(i.row()) for i in self.table.selectionModel().selectedRows()]
        return [r for r in rows if r and r.get("where") == "lib" and r.get("abs")]

    # ---------------------------------------------------------------- setting one up
    def _tr8s_claim(self):
        """Mark a drive as the TR-8S's card. Asked for every time. Unlike the MPC's, the drive has to carry
        Roland's own `ROLAND\\TR-8S\\SAMPLE` — the TR-8S formats its own card and that is what creates it — so
        a wrong drive is refused here rather than merely discouraged."""
        start = (self.settings.get("tr8s_card") or "")
        d = QFileDialog.getExistingDirectory(self, "Which drive is the TR-8S's card?", start)
        if not d:
            return
        if not tr8s.looks_like_tr8s(d):
            QMessageBox.warning(self, APP_NAME,
                                f"{d} has no ROLAND\\TR-8S\\SAMPLE folder, so it is not a card the TR-8S has "
                                "formatted.\n\nFormat the card on the TR-8S itself — a card formatted by "
                                "Windows is one the instrument will not read.")
            return
        try:
            tr8s.claim(d)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't set that card up: {e}")
            return
        self.settings["tr8s_card"] = d
        self.settings.save()
        self._tr8s_open(quiet=False)
        self._build_library_root()

    # ---------------------------------------------------------------- writing
    def _tr8s_send(self, lib_rows):
        """Copy the chosen library samples onto the card, under SAMPLE/<TYPE>/.

        Roland's 256-files-to-a-folder limit is checked before anything is written, because the instrument
        simply does not see the files past it — a send that quietly went over would look like it worked and
        leave samples that never appear on the machine.
        """
        if not (self.tr8s and lib_rows):
            return
        plan, full = [], {}
        for r in lib_rows:
            label = self.id_labels.get(r.get("audio")) or r.get("name") or "SAMPLE"
            type_name = (r.get("types") or [stypes.UNKNOWN])[0]
            folder = tr8s.type_folder(type_name)
            rel = self.tr8s.dest_for(type_name, label, os.path.splitext(r["abs"])[1] or ".wav")
            full[folder] = full.get(folder, self.tr8s.count_in(folder)) + 1
            plan.append((r, rel, folder))
        over = sorted(f for f, n in full.items() if n > tr8s.MAX_PER_FOLDER)
        if over:
            QMessageBox.warning(self, APP_NAME,
                                "The TR-8S reads at most {} files from a folder, and this would put more than "
                                "that in: {}.\n\nNothing has been sent. Remove some first, or send fewer."
                                .format(tr8s.MAX_PER_FOLDER, ", ".join(over)))
            return
        if QMessageBox.question(self, APP_NAME,
                                f"Send {len(plan)} sample{'' if len(plan) == 1 else 's'} to the TR-8S card?\n\n"
                                f"They go under {tr8s.SAMPLES}, one folder per type.") != QMessageBox.Yes:
            return
        done, problems = [], []
        for r, rel, _ in plan:
            try:
                done.append(self.tr8s.send(r["abs"], rel))
            except OSError as e:
                problems.append(f"{os.path.basename(rel)}: {e}")
        if done:
            self._tr8s_journal({"what": f"sent {len(done)}", "sent": done})
        self._tr8s_open()
        self._build_library_root()
        msg = f"Sent {len(done)} to the TR-8S."
        if problems:
            msg += "\n\nCouldn't send:\n" + "\n".join(problems[:8])
        QMessageBox.information(self, APP_NAME, msg)

    def _tr8s_remove(self, card_rows):
        """Take samples off the card. Nothing is deleted: they move to our own Trash, which sits outside
        SAMPLE so the TR-8S never offers it as a folder of sounds."""
        if not (self.tr8s and card_rows):
            return
        if QMessageBox.question(self, APP_NAME,
                                f"Remove {len(card_rows)} from the TR-8S card?\n\nThey move to the app's own "
                                "Trash on the card and can be put back with Undo.") != QMessageBox.Yes:
            return
        moved, problems = [], []
        for r in card_rows:
            try:
                moved.append(self.tr8s.remove(r["rel"]))
            except (OSError, ValueError) as e:
                problems.append(f"{r.get('file_name', r['rel'])}: {e}")
        if moved:
            self._tr8s_journal({"what": f"removed {len(moved)}", "trashed": moved})
        self._tr8s_open()
        self._build_library_root()
        if problems:
            QMessageBox.warning(self, APP_NAME, "Couldn't remove:\n" + "\n".join(problems[:8]))

    def _tr8s_undo(self):
        """Put back what the last change did. A send is undone by removing what it wrote; a removal by putting
        the files back, and never over something that is there again — the newer file wins, as everywhere."""
        j = self._tr8s_journal_all()
        if not (self.tr8s and j):
            return
        last = j[-1]
        back, kept = 0, 0
        for rel in last.get("trashed", []):
            if self.tr8s.put_back(rel):
                back += 1
            else:
                kept += 1
        for rel in last.get("sent", []):
            try:
                self.tr8s.remove(rel)
                back += 1
            except (OSError, ValueError):
                kept += 1
        self._tr8s_journal_pop()
        self._tr8s_open()
        self._build_library_root()
        msg = f"Undid: {last.get('what', 'the last change')} — {back} put back."
        if kept:
            msg += f"\n\n{kept} were left alone: something is there again under that name, and the newer file wins."
        QMessageBox.information(self, APP_NAME, msg)

    # ---------------------------------------------------------------- the journal
    def _tr8s_journal_path(self) -> str:
        return os.path.join(app_dir(), "tr8s-journal.json")

    def _tr8s_journal_all(self) -> list:
        import json
        try:
            with open(self._tr8s_journal_path(), encoding="utf-8") as f:
                return json.load(f) or []
        except (OSError, ValueError):
            return []

    def _tr8s_journal(self, entry: dict):
        import json
        import time
        j = self._tr8s_journal_all()
        entry["when"] = time.strftime("%Y-%m-%d %H:%M")
        j.append(entry)
        try:
            os.makedirs(app_dir(), exist_ok=True)
            with open(self._tr8s_journal_path(), "w", encoding="utf-8") as f:
                json.dump(j[-50:], f, indent=1)
        except OSError as e:
            log.warning("couldn't write the TR-8S journal: %s", e)

    def _tr8s_journal_pop(self):
        import json
        j = self._tr8s_journal_all()
        if not j:
            return
        try:
            with open(self._tr8s_journal_path(), "w", encoding="utf-8") as f:
                json.dump(j[:-1], f, indent=1)
        except OSError as e:
            log.warning("couldn't write the TR-8S journal: %s", e)
