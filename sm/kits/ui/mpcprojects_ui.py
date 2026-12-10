"""Kits › Check MPC projects… — the window side (1.41). A mixin of the Kits MainWindow.

**It reads, and that is all it does.** There is no button on this dialog that writes anything, because the
thing it finds cannot be fixed from a PC: a project keeps its own copy of the drum program, so the only way
to bring one up to date is to load the kit into the project again on the MPC itself. And the projects live
on the drive the app is forbidden to write to, which settles it twice over.

So the dialog's whole job is to be specific enough to act on — which project, which kit, which voices, and
the sample name behind each finding so a misread classifier can be seen for what it is.
"""
from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from sm.ui import style
from sm.ui.jobs import Job, run_job
from sm.kits.library import mpcprojects as PJ

COLUMNS = ("Project", "What it says", "Voices out")


class MpcProjectsDialog(QDialog):
    """A project, its kits under it, and each drifting voice under those.

    A tree rather than a table because the finding is three deep and a flat list would repeat the project's
    name on every row — his HT01 would take seven lines to say one thing.
    """

    def __init__(self, parent, projects: list[PJ.Project]):
        super().__init__(parent)
        self.setWindowTitle("MPC projects")
        self.projects = projects
        self.resize(940, 540)

        lay = QVBoxLayout(self)
        drifted = [p for p in projects if p.drifted]
        lay.addWidget(style.title(QLabel(self._headline(projects, drifted))))
        lay.addWidget(style.muted(QLabel(
            "A project keeps its own copy of each drum program, so normalizing a kit on the card does not "
            "reach a project already saved — the rows go on firing the map that was copied in. Nothing here "
            "can be fixed from the PC: load the kit into the project again on the MPC.")))

        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(COLUMNS))
        self.tree.setHeaderLabels(COLUMNS)
        self.tree.setSelectionMode(QAbstractItemView.NoSelection)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.setRootIsDecorated(True)
        lay.addWidget(self.tree, 1)
        self._fill()

        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)

    @staticmethod
    def _headline(projects, drifted) -> str:
        if not projects:
            return "No projects found"
        if not drifted:
            return f"{style.plural(len(projects), 'project')} — every embedded kit matches the standard"
        return (f"{style.plural(len(projects), 'project')} — "
                f"{len(drifted)} to re-load on the MPC")

    def _fill(self):
        for pr in self.projects:
            top = QTreeWidgetItem([pr.name, pr.state, ""])
            top.setToolTip(0, pr.path)
            self.tree.addTopLevelItem(top)
            for kit in pr.kits:
                if kit.problem:
                    what = kit.problem
                elif kit.drift:
                    what = f"{len(kit.drift)} of {len(kit.checked)} voices answer the wrong note"
                else:
                    what = "matches the standard"
                k = QTreeWidgetItem([kit.name, what, kit.voices])
                top.addChild(k)
                for voice, pad, sample, answers, wants in kit.drift:
                    # The sample is the point of this line: it is how a misread pad is caught by eye.
                    k.addChild(QTreeWidgetItem(
                        [f"    {voice}", f"pad {pad} — {sample}", f"answers {answers}, wants {wants}"]))
            if pr.drifted:
                top.setExpanded(True)
                for i in range(top.childCount()):
                    top.child(i).setExpanded(True)
        for c in range(len(COLUMNS) - 1):
            self.tree.resizeColumnToContents(c)


class MpcProjectsMixin:
    """`check_projects()` on the Kits MainWindow."""

    def check_projects(self):
        """Kits › Check MPC projects… — walk for projects, open each one, show what is out.

        On `sm/ui/jobs.py` from the first line, with a real total: this opens every project, and one of
        Nigel's is 4 MB of JSON. Doing it inline is the 1.28.1 bug class, and it has now been shipped twice
        (1.28.1 in Read kits, 1.34.2 in MPC genres), so it is not a thing to weigh each time.
        """
        found = PJ.places()
        if not found:
            QMessageBox.information(
                self, "MPC projects",
                "No MPC drive found.\n\n"
                "Projects live in MPC Documents\\Projects. Connect the MPC in controller mode, or put its "
                "card in the PC, and try again.")
            return
        prog = self._mpc_progress("Reading the MPC's projects…")

        def failed(msg):
            prog.close()
            QMessageBox.warning(self, "MPC projects", f"Could not read the projects.\n\n{msg}")

        def done(projects):
            prog.close()
            if not projects:
                QMessageBox.information(
                    self, "MPC projects",
                    "No projects found in " + " or ".join(label for label, _f in found) + ".")
                return
            MpcProjectsDialog(self, projects).exec()

        run_job(Job(lambda progress=None: PJ.check_all(found, progress), wants_progress=True),
                done=done, failed=failed, progress=self._mpc_step(prog))
