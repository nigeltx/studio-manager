"""MPC genres — the window side of mapping Akai's genre words onto Nigel's own genres (1.34).

A mixin of the Kits MainWindow, like `mpcnorm_ui`. One dialog: every genre word Akai actually used on this
card, how many kits carry it, and which of Nigel's genres it means. Nothing is minted and nothing is
renamed — that is step 3 and step 4, and the whole point of doing this first is that **a correction before
the mint is free** (Nigel, 9 Dec 2026: *Genres first, then one rename pass*).

So this dialog writes exactly one file, `Kits\\_Studio Manager\\mpc-genres.json`, and touches nothing on the
card.

**It can also add the Rap family**, through `Studio.save_genres` rather than by writing `genres.json` itself:
that is the one path that checks the list, applies it everywhere in the app, saves it and journals the
change. 165 of Nigel's kits are hip-hop genres his scheme had no family for, and the nine codes agreed on
9 December (`RB RT RH RR RD RJ RP RN RY`, family letter R) **lock the moment an ID uses one** — which is
why they were settled before this was built, and why the button says so.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from sm import genres, marker
from sm.ui import style
from sm.ui.jobs import Job, run_job
from sm.kits.library import mpcgenres as G, mpcnorm as N, mpcrecord as R

COLUMNS = ("Akai's word", "Kits", "Your genre")

NO_GENRE = "— no genre —"
UNDECIDED = "— not decided —"


def seps_for(found: list) -> dict:
    """`{pack identifier: separator}` from each pack's own `Expansion.xml`.

    Akai declares the separator, so `HipHop-Kit-F9 Belmont Kit 98` is read rather than guessed. Every one of
    Nigel's 20 packs declares `-`, but a pack that declares something else has to work too.

    1.34.2, twice over. It called `pack.genre_sep()` — `genre_sep` is a PROPERTY, so that raised
    `TypeError: 'str' object is not callable` the moment the dialog was opened on a real card. And it got
    there through `plan_folder`, which visits every program on the card to resolve its pack; the separators
    live in the manifests, one per pack, so walking for `Expansion.xml` is the same answer for a fraction of
    the work. 20 manifests instead of 454 programs.
    """
    out: dict = {}
    for _label, root in found:
        for here, dirs, _files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith("[")
                       and not any(d.endswith(x) for x in N.DATA_FOLDERS)
                       and d.lower() not in marker.SKIP]
            pack = N.pack_at(here)
            if pack is not None:
                out.setdefault(pack.pid, pack.genre_sep)
    return out


class MpcGenresDialog(QDialog):
    """Every genre word on the card, with the genre Nigel says it means."""

    def __init__(self, parent, kits_root: str, counts: dict, spelled: dict, none: int, table: dict,
                 add_rap=None):
        super().__init__(parent)
        self.setWindowTitle("MPC genres")
        self.kits_root = kits_root
        self.counts, self.spelled, self.table = counts, dict(spelled), dict(table)
        self._add_rap = add_rap
        self.resize(720, 560)

        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("What Akai's genre words mean in your scheme"), big=True))
        self.none = none
        self.sub = style.muted(QLabel(""))
        self.sub.setWordWrap(True)
        v.addWidget(self.sub)

        self.table_view = QTableWidget(0, len(COLUMNS), self)
        self.table_view.setHorizontalHeaderLabels(COLUMNS)
        style.table(self.table_view)
        self.table_view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.addWidget(self.table_view, 1)

        self.note = style.muted(QLabel(""))
        self.note.setWordWrap(True)
        v.addWidget(self.note)

        row = QHBoxLayout()
        self.rap_btn = QPushButton("Add the Rap family…")
        self.rap_btn.setToolTip("Adds Rap (R) with Boom Bap, Trap, Hip Hop, RnB, Drill, Jersey, Phonk, "
                                "Neo Soul and Hyphy to your genres, so the hip-hop kits have somewhere to go. "
                                "A genre code is locked once an ID uses it.")
        self.rap_btn.clicked.connect(self._rap)
        row.addWidget(self.rap_btn)
        row.addStretch(1)
        save = QPushButton("Save")
        save.setDefault(True)
        save.clicked.connect(self._save)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row.addWidget(save)
        row.addWidget(close)
        v.addLayout(row)

        self._fill()

    # ------------------------------------------------------------------ the list
    def _choices(self) -> list:
        """(label, value) for the genre column: undecided, no genre, then every genre in the app's order."""
        out = [(UNDECIDED, None), (NO_GENRE, G.NONE)]
        for code in genres.SUBS:
            out.append((f"{genres.name_of(code)}  ({code})", code))
        return out

    def _fill(self):
        self.table_view.setRowCount(0)
        order = sorted(self.counts, key=lambda k: (-self.counts[k], k))
        choices = self._choices()
        self.boxes: dict = {}
        for key in order:
            r = self.table_view.rowCount()
            self.table_view.insertRow(r)
            self.table_view.setItem(r, 0, QTableWidgetItem(self.spelled.get(key, key)))
            n = QTableWidgetItem(f"{self.counts[key]:,}")
            n.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table_view.setItem(r, 1, n)
            box = QComboBox()
            for label, value in choices:
                box.addItem(label, value)
            want = self.table.get(key, None) if key in self.table else None
            at = next((i for i, (_l, v) in enumerate(choices) if v == want), 0)
            box.setCurrentIndex(at)
            box.currentIndexChanged.connect(self._changed)
            self.table_view.setCellWidget(r, 2, box)
            self.boxes[key] = box
        style.remember_columns(self.table_view, "kits.mpcgenres")
        self._changed()

    def _picked(self) -> dict:
        """What the combos say now: `{norm(word): code}`, leaving out the ones still undecided."""
        out = {}
        for key, box in self.boxes.items():
            value = box.currentData()
            if value is not None:
                out[key] = value
        return out

    def _changed(self, *_a):
        picked = self._picked()
        left = [k for k in self.counts if k not in picked]
        named = sum(self.counts[k] for k, v in picked.items() if v)
        plain = sum(self.counts[k] for k, v in picked.items() if not v)
        bits = [f"{named:,} kits would take a genre", f"{plain:,} deliberately none"]
        if left:
            bits.append(f"{sum(self.counts[k] for k in left):,} still undecided "
                        f"({style.plural(len(left), 'word')})")
        self.note.setText(" · ".join(bits) + ". Nothing is renamed and no ID is minted by saving this.")
        # The heading counts what is left, so it has to be rebuilt whenever a combo moves or the Rap family
        # arrives - otherwise it says "25 still to decide" under a list showing 16, which is the sort of
        # stale number that gets believed.
        head = (f"{style.plural(len(self.counts), 'word')} across {sum(self.counts.values()):,} kits"
                + (f", {len(left)} still to decide" if left else ", all decided"))
        if self.none:
            head += (f". {self.none:,} kits carry no genre word at all — those keep no genre and are not "
                     "renamed")
        self.sub.setText(head + ".")
        missing = G.rap_missing(genres.SUBS)
        self.rap_btn.setVisible(bool(missing) and self._add_rap is not None)

    # ------------------------------------------------------------------ actions
    def _rap(self):
        missing = G.rap_missing(genres.SUBS)
        if not missing or self._add_rap is None:
            return
        names = ", ".join(f"{n} ({c})" for c, n in missing.items())
        ask = QMessageBox.question(
            self, "Add the Rap family",
            f"Add {style.plural(len(missing), 'genre')} to your list?\n\n{names}\n\n"
            "A genre code is locked once an ID uses it, so these letters are permanent.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ask != QMessageBox.Yes:
            return
        problems = self._add_rap(missing)
        if problems:
            QMessageBox.warning(self, "Add the Rap family",
                                "Your genre list was not changed:\n\n" + "\n".join(problems[:8]))
            return
        # The table was filtered against the genre list as it stood, so every hip-hop default was dropped as
        # naming a genre that did not exist. Now it does: re-derive before refilling, or the nine words the
        # family was added FOR would still arrive undecided.
        self.table = G.table_for(self.kits_root, genres.SUBS)
        self._fill()                                        # the combos gain the nine new genres

    def _save(self):
        picked = self._picked()
        G.save(self.kits_root, picked, self.spelled)
        self.table = picked
        left = [k for k in self.counts if k not in picked]
        said = f"{style.plural(len(picked), 'word')} saved"
        if left:
            said += f", {len(left)} left undecided"
        QMessageBox.information(self, "MPC genres", said + ".\n\nNothing was renamed and no ID was minted.")
        self.accept()


class MpcGenresMixin:
    """`MainWindow.mpc_genres()` — the toolbar action."""

    def mpc_genres(self):
        from sm.kits.ui.mpcnorm_ui import places
        found = places()
        if not found:
            QMessageBox.information(self, "MPC genres", "No MPC found.\n\nPlug the card in, or set it up in "
                                                        "MPC kits… first.")
            return
        record = R.Record(self.root)
        if not record.entries:
            QMessageBox.information(self, "MPC genres",
                                    "The genre words come from the kits in the normalization record, and it "
                                    "is empty.\n\nNormalize some kits in MPC kits… first.")
            return
        # On the shared job helper, not the UI thread. 1.34.2: this walked the card inline, so the window
        # stopped answering Windows while it did - `sm.stuck` logged it and wrote frozen.txt on Nigel's PC.
        # That is the 1.28.1 bug class, and Kits is where it was found the first time.
        self.statusBar().showMessage("Reading the MPC's packs\u2026")

        def work(progress=None):
            return G.survey(record.entries, seps_for(found))

        def failed(msg):
            self.statusBar().clearMessage()
            QMessageBox.warning(self, "MPC genres", f"Could not read the MPC.\n\n{msg}")

        def done(out):
            self.statusBar().clearMessage()
            counts, spelled, none = out
            if not counts:
                QMessageBox.information(self, "MPC genres",
                                        "None of the kits in the record carry a genre word, so there is "
                                        "nothing to map.")
                return
            d = MpcGenresDialog(self, self.root, counts, spelled, none,
                                G.table_for(self.root, genres.SUBS), add_rap=self._add_rap_family)
            d.exec()

        run_job(Job(work), done=done, failed=failed)

    def _add_rap_family(self, missing: dict) -> list:
        """Add the missing Rap sub-genres through Studio's own genre path. -> problems (none means done).

        Never writes `genres.json` here: `Studio.save_genres` is what checks the list against the IDs already
        in use, applies it everywhere, saves it and journals the change. Writing the file directly would also
        lose the race with Settings › Genres…, which holds the list in memory.
        """
        if not (self.hooks and hasattr(self.hooks, "add_genres")):
            return ["This window cannot change the genre list on its own — "
                    "add them in Settings › Genres… instead."]
        return self.hooks.add_genres(G.RAP_FAMILY, missing) or []
