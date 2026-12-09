"""MPC genres — the window side of mapping Akai's kits onto Nigel's own genres (1.34, 1.35).

A mixin of the Kits MainWindow, like `mpcnorm_ui`. One dialog, two kinds of row:

* **a word** — the genre Akai put at the front of a kit's name (`HipHop-Kit-F9 Belmont Kit 98`), 28 of them
  across 372 of Nigel's kits
* **a pack** — for kits whose name carries no genre word at all. 82 of his are Sample From Mars' Classic
  Drum Machines, named by MACHINE (`Kit-SFM 808 Classy 124`), so the pack is the only thing left to go on.
  Word first, pack second, so a pack holding both kinds gives each its own answer.

Nothing is minted and nothing is renamed — that is step 3 and step 4, and the whole point of doing this
first is that **a correction before the mint is free** (Nigel, 9 Dec 2026: *Genres first, then one rename
pass*). So this dialog writes exactly one file, `Kits/_Studio Manager/mpc-genres.json`, and touches nothing
on the card.

**It can also add the genres the mapping needs**, through `Studio.save_genres` rather than by writing
`genres.json` itself: that is the one path that checks the list against the IDs already in use, applies it
everywhere, saves it and journals the change. Every code in `mpcgenres.NEEDED` **locks the moment an ID uses
one**, which is why all fourteen were agreed with Nigel before this was built, and why the button names them
and asks first.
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

COLUMNS = ("From", "Word or pack", "Kits", "Your genre")

NO_GENRE = "— no genre —"
UNDECIDED = "— not decided —"

WORD, PACK = "Word", "Pack"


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
    """Every genre word and every wordless pack on the card, with the genre Nigel says each means."""

    def __init__(self, parent, kits_root: str, counts: dict, spelled: dict, none: dict, table: dict,
                 packs: dict, pack_names: dict, add_missing=None):
        super().__init__(parent)
        self.setWindowTitle("MPC genres")
        self.kits_root = kits_root
        self.counts, self.spelled, self.table = counts, dict(spelled), dict(table)
        self.none, self.packs, self.pack_names = dict(none), dict(packs), dict(pack_names)
        self._add_missing = add_missing
        self.resize(760, 580)

        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("What Akai's kits mean in your scheme"), big=True))
        self.sub = style.muted(QLabel(""))
        self.sub.setWordWrap(True)
        v.addWidget(self.sub)

        self.table_view = QTableWidget(0, len(COLUMNS), self)
        self.table_view.setHorizontalHeaderLabels(COLUMNS)
        style.table(self.table_view)
        self.table_view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for col, width in ((0, 60), (1, 230), (2, 60)):      # the last stretches; remember_columns wins later
            self.table_view.setColumnWidth(col, width)
        v.addWidget(self.table_view, 1)

        self.note = style.muted(QLabel(""))
        self.note.setWordWrap(True)
        v.addWidget(self.note)

        row = QHBoxLayout()
        self.add_btn = QPushButton("Add the genres these kits need…")
        self.add_btn.setToolTip("Adds the genres this mapping needs that your list hasn't got yet. "
                                "A genre code is locked once an ID uses it, so it asks first and names them.")
        self.add_btn.clicked.connect(self._add_genres)
        row.addWidget(self.add_btn)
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

    def _rows(self) -> list:
        """(kind, key, label, kits, current) — words biggest first, then the wordless packs."""
        out = []
        for key in sorted(self.counts, key=lambda k: (-self.counts[k], k)):
            out.append((WORD, key, self.spelled.get(key, key), self.counts[key],
                        self.table.get(key, None) if key in self.table else None))
        for pid in sorted(self.none, key=lambda p: (-self.none[p], p)):
            out.append((PACK, pid, self.pack_names.get(pid, pid), self.none[pid],
                        self.packs.get(pid, None) if pid in self.packs else None))
        return out

    def _fill(self):
        self.table_view.setRowCount(0)
        choices = self._choices()
        self.boxes: dict = {}
        for kind, key, label, kits, want in self._rows():
            r = self.table_view.rowCount()
            self.table_view.insertRow(r)
            self.table_view.setItem(r, 0, QTableWidgetItem(kind))
            it = QTableWidgetItem(label)
            if kind == PACK:
                it.setToolTip("These kits carry no genre word of their own, so the pack is what they go by.")
            self.table_view.setItem(r, 1, it)
            n = QTableWidgetItem(f"{kits:,}")
            n.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table_view.setItem(r, 2, n)
            box = QComboBox()
            for text, value in choices:
                box.addItem(text, value)
            box.setCurrentIndex(next((i for i, (_t, v) in enumerate(choices) if v == want), 0))
            box.currentIndexChanged.connect(self._changed)
            self.table_view.setCellWidget(r, 3, box)
            self.boxes[(kind, key)] = box
        style.remember_columns(self.table_view, "kits.mpcgenres")
        self._changed()

    def _picked(self) -> tuple:
        """({word: code}, {pack: code}) as the combos say now, leaving out the undecided."""
        words, packs = {}, {}
        for (kind, key), box in self.boxes.items():
            value = box.currentData()
            if value is None:
                continue
            (words if kind == WORD else packs)[key] = value
        return words, packs

    def _kits(self, kind, key) -> int:
        return self.counts[key] if kind == WORD else self.none[key]

    def _changed(self, *_a):
        words, packs = self._picked()
        done = {(WORD, k) for k in words} | {(PACK, k) for k in packs}
        left = [(kind, key) for kind, key, _l, _n, _w in self._rows() if (kind, key) not in done]
        named = sum(self._kits(WORD, k) for k, v in words.items() if v) + \
            sum(self._kits(PACK, k) for k, v in packs.items() if v)
        plain = sum(self._kits(WORD, k) for k, v in words.items() if not v) + \
            sum(self._kits(PACK, k) for k, v in packs.items() if not v)
        bits = [f"{named:,} kits would take a genre"]
        if plain:
            bits.append(f"{plain:,} deliberately none")
        if left:
            bits.append(f"{sum(self._kits(*x) for x in left):,} still undecided "
                        f"({style.plural(len(left), 'row')})")
        self.note.setText(" · ".join(bits) + ". Nothing is renamed and no ID is minted by saving this.")

        total = sum(self.counts.values()) + sum(self.none.values())
        head = (f"{style.plural(len(self.counts), 'word')} and "
                f"{style.plural(len(self.none), 'pack')} with no word, {total:,} kits in all"
                + (f" — {len(left)} still to decide" if left else " — all decided"))
        self.sub.setText(head + ".")
        self.add_btn.setVisible(bool(G.missing_genres(genres.SUBS)) and self._add_missing is not None)

    # ------------------------------------------------------------------ actions
    def _add_genres(self):
        missing = G.missing_genres(genres.SUBS)
        if not missing or self._add_missing is None:
            return
        names = "\n".join(f"    {fam} › {sub}   ({c})" for c, (fam, sub) in sorted(missing.items()))
        ask = QMessageBox.question(
            self, "Add genres",
            f"Add {style.plural(len(missing), 'genre')} to your list?\n\n{names}\n\n"
            "A genre code is locked once an ID uses it, so these letters are permanent.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ask != QMessageBox.Yes:
            return
        problems = self._add_missing(missing)
        if problems:
            QMessageBox.warning(self, "Add genres",
                                "Your genre list was not changed:\n\n" + "\n".join(problems[:8]))
            return
        # Both tables were filtered against the genre list as it stood, so every default naming one of these
        # was dropped as pointing at a genre that did not exist. Now it does: re-derive before refilling, or
        # the rows the genres were added FOR would still arrive undecided.
        self.table = G.table_for(self.kits_root, genres.SUBS)
        self.packs = G.packs_table_for(self.kits_root, genres.SUBS)
        self._fill()

    def _save(self):
        words, packs = self._picked()
        G.save(self.kits_root, words, self.spelled, packs=packs)
        self.table, self.packs = words, packs
        done = {(WORD, k) for k in words} | {(PACK, k) for k in packs}
        left = [1 for kind, key, _l, _n, _w in self._rows() if (kind, key) not in done]
        said = f"{style.plural(len(words), 'word')} and {style.plural(len(packs), 'pack')} saved"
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
                                    "The genres come from the kits in the normalization record, and it is "
                                    "empty.\n\nNormalize some kits in MPC kits… first.")
            return
        # On the shared job helper, not the UI thread. 1.34.2: this walked the card inline, so the window
        # stopped answering Windows while it did - `sm.stuck` logged it and wrote frozen.txt on Nigel's PC.
        # That is the 1.28.1 bug class, and Kits is where it was found the first time.
        self.statusBar().showMessage("Reading the MPC's packs…")

        def work(progress=None):
            return G.survey(record.entries, seps_for(found))

        def failed(msg):
            self.statusBar().clearMessage()
            QMessageBox.warning(self, "MPC genres", f"Could not read the MPC.\n\n{msg}")

        def done(out):
            self.statusBar().clearMessage()
            counts, spelled, none = out
            if not counts and not none:
                QMessageBox.information(self, "MPC genres",
                                        "None of the kits in the record carry a genre word or a pack, so "
                                        "there is nothing to map.")
                return
            names = {k.rpartition("/")[0]: (e.get("pack") or k.rpartition("/")[0])
                     for k, e in record.entries.items()}
            d = MpcGenresDialog(self, self.root, counts, spelled, none,
                                G.table_for(self.root, genres.SUBS),
                                G.packs_table_for(self.root, genres.SUBS), names,
                                add_missing=self._add_missing_genres)
            d.exec()

        run_job(Job(work), done=done, failed=failed)

    def _add_missing_genres(self, missing: dict) -> list:
        """Add the missing genres through Studio's own genre path. -> problems (none means done).

        `missing` is `{code: (genre, sub-genre)}`. Never writes `genres.json` here: `Studio.save_genres` is
        what checks the list against the IDs already in use, applies it everywhere, saves it and journals the
        change. Writing the file directly would also lose the race with Settings › Genres…, which holds the
        list in memory while it is open — the `ui.json` trap of 9 Dec 2026.
        """
        if not (self.hooks and hasattr(self.hooks, "add_genres")):
            return ["This window cannot change the genre list on its own — "
                    "add them in Settings › Genres… instead."]
        return self.hooks.add_genres(missing) or []
