"""The printed mapping card (1.20) — Nigel, 3 December 2026: *printing the mappings is important*.

The same grid as the mapping card in his Kindle format, the grid on a page of its own, for the desk with
the PC off: voices
down the left, a column per standard, each cell in that standard's own terms, and the voices a standard cannot
express shown as such with their reason listed under the grid rather than left blank and unexplained.
"""
from __future__ import annotations

import html
import os
import time

from sm.patterns import model as m
from sm.patterns import standards as S
from sm.sheet import PAGE_IN, _fix_info


def _first_sentence(t: str) -> str:
    """The printed card wants the gist, not the whole note — and a cut in the middle of a word reads as a bug."""
    t = (t or "").strip()
    if len(t) <= 150:
        return t
    cut = t.rfind(". ", 0, 150)
    return (t[:cut + 1] if cut > 40 else t[:t.rfind(" ", 0, 150)] + " …")


def _e(t) -> str:
    return html.escape(str(t if t is not None else ""))


def build_html(std: dict, pattern=None) -> str:
    names = S.names(std)
    used = m.voices_of(pattern) if pattern is not None else []
    wide = max(8, (100 - 22) // max(1, len(names)))        # even columns, or the headers run together
    head = "".join(f'<th width="{wide}%">{_e(n)}</th>' for n in names)
    rows = []
    for voice, label in S.VOICES:
        mark = ' class="used"' if voice in used else ""
        cells = []
        for n in names:
            one = std[n]
            at = S.place(one, voice)
            if at is None:
                if voice in used:
                    txt = "lost" if voice in S.CRITICAL else "left out"
                    cells.append(f'<td class="gap">{txt}</td>')
                else:
                    cells.append('<td class="none">—</td>')
            else:
                shared = "<span class='sh'> shared</span>" if S.shared(one, voice) else ""
                # 1.74: with a fourth machine the long cells squeezed the voice names to a letter or two a line
                cells.append(f"<td>{_e(S.text(one, voice)).replace(' · ', '<br/>')}{shared}</td>")
        rows.append(f'<tr{mark}><th class="voice">{_e(label)}</th>' + "".join(cells) + "</tr>")
    why = []
    for n in names:
        gaps = [(v, S.why_not(std[n], v)) for v, _l in S.VOICES if S.place(std[n], v) is None]
        gaps = [(v, w) for v, w in gaps if w]
        if gaps:
            why.append(f"<p><b>{_e(n)}</b> — " + "; ".join(
                f"<i>{_e(S.VOICE_LABELS.get(v, v).lower())}</i>: {_e(w)}" for v, w in gaps) + "</p>")
    about = "".join(f'<p><b>{_e(n)}</b> · {_e(std[n].get("device") or "")} · '
                    f'{_e(std[n].get("positions") or "")} places. {_e(_first_sentence(std[n].get("about") or ""))}</p>'
                    for n in names)
    who = (f'<p class="sub">Marked rows are the voices used by <b>{_e(pattern.label)}</b>.</p>'
           if pattern is not None else "")
    return f"""<html><head><style>
body {{ font-family: sans-serif; font-size: 11pt; }}
h1 {{ font-size: 17pt; margin: 0 0 2pt 0; }}
p.sub {{ color: #555555; margin: 0 0 8pt 0; font-size: 10pt; }}
h2 {{ font-size: 11pt; margin: 9pt 0 2pt 0; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ border: 1px solid #a0a0a0; padding: 2pt 4pt; text-align: left; font-size: 9pt; }}
th {{ background: #f0f0f0; font-weight: 600; }}
th.voice {{ width: 22%; }}
td {{ white-space: nowrap; }}
tr.used th.voice {{ font-weight: 700; }}
td.none {{ color: #a0a0a0; }}
td.gap {{ background: #fbe6d6; color: #7c2d12; font-weight: 600; }}
span.sh {{ color: #737373; font-size: 8pt; }}
p {{ margin: 1pt 0; font-size: 9pt; }}
</style></head><body>
<h1>Drum mapping standards</h1>
<p class="sub">Studio Manager · {_e(time.strftime('%d %B %Y'))} · where each voice lands on each device</p>
{who}
<table><tr><th class="voice">Voice</th>{head}</tr>{''.join(rows)}</table>
<h2>What each standard is</h2>{about}
<h2>What a standard cannot express</h2>{''.join(why) or '<p>Nothing: every standard places every voice.</p>'}
</body></html>"""


def write(std: dict, root: str = "", pattern=None, path: str | None = None) -> str:
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
    if not path:
        folder = os.path.join(root, "Patterns") if root else os.path.expanduser("~")
        path = os.path.join(folder, "Drum mapping standards.pdf")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    w = QPdfWriter(path)
    w.setTitle("Drum mapping standards")
    w.setCreator("Studio Manager")
    size = QPageSize(QSizeF(*PAGE_IN), QPageSize.Unit.Inch, "KindleScribe")
    w.setPageLayout(QPageLayout(size, QPageLayout.Orientation.Portrait, QMarginsF(0.32, 0.36, 0.32, 0.45),
                                QPageLayout.Unit.Inch))
    doc = QTextDocument()
    doc.setHtml(build_html(std, pattern))
    f = doc.defaultFont()
    f.setPointSizeF(11)
    doc.setDefaultFont(f)
    doc.print_(w)
    del w
    _fix_info(path)
    return path


def open_it(path: str) -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))
