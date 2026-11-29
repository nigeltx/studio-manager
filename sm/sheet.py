"""The song sheet (spec 4.5): the card as a one- or two-page PDF in Nigel's Kindle format (3:4 page, about
7.4 × 9.9 in, slim margins, about 12 pt text), for the music stand with the PC off. Drawn with Qt's own PDF writer,
so the installed app needs nothing extra."""
from __future__ import annotations

import html
import os
import time

from sm import deluge, genres
from sm import song as S

PAGE_IN = (7.4, 9.87)


def _e(t) -> str:
    return html.escape(str(t if t is not None else ""))


def build_html(card, studio) -> str:
    d = card.d
    rows, warns = card.run_sheet()
    key = card.key_text()
    facts = " · ".join(x for x in [genres.genre_for(S.split_id(card.sid)[0]) or card.genre,
                                    f"{d.get('bpm')} BPM" if d.get("bpm") else "", key,
                                    f"swing {d.get('swing')}" if d.get("swing") not in (None, 50) else "",
                                    f"Syntakt {genres.kit_label(card.kit)}" if card.kit else "",
                                    S.STATUS_LABELS.get(card.status, card.status)] if x)
    h = [f"<h1>{_e(card.sid)} {_e(card.name)}</h1><p class='facts'>{_e(facts)}</p>",
         f"<p class='setup'><b>To play:</b> {_e(card.setup_line())}</p>"]
    h.append("<h2>Run sheet</h2><table width='100%' cellpadding='3' cellspacing='0'><tr><th width='17%'>Where</th><th width='7%'>Bar</th><th width='28%'>Change</th><th width='26%'>Program</th><th>Sent by</th></tr>")
    for r in rows:
        h.append(f"<tr><td>{_e(r['where'])}</td><td>{r['bar'] or ''}</td>"
                 f"<td>{_e(genres.synth_label(r['synth']))} → {_e(r['name'])}</td><td>{_e(r['program'])}</td>"
                 f"<td>{_e(r['sent_by'])}</td></tr>")
    h.append("</table>")
    for w in warns + deluge.program_checks(card):
        h.append(f"<p class='warn'>{_e(w)}</p>")
    arr = card.arrangement()
    if arr:
        h.append("<h2>Arrangement</h2><table width='100%' cellpadding='3' cellspacing='0'><tr><th>Section</th><th>Bars</th><th>From bar</th><th>Plays</th></tr>")
        bar = 1
        for sec, bars in arr:
            who = ", ".join(f"{genres.synth_label(s['synth'])} {card.copy_name(s) or s.get('name', '')}"
                            for s in card.sounds() if sec in s.get("plays_in", []))
            h.append(f"<tr><td>{_e(card.section_label(sec))}</td><td>{_e(bars)}</td><td>{bar}</td><td>{_e(who)}</td></tr>")
            try:
                bar += int(bars)
            except (TypeError, ValueError):
                pass
        h.append("</table>")
    h.append("<h2>Sounds</h2><table width='100%' cellpadding='3' cellspacing='0'><tr><th>Synth</th><th>Name</th><th>Patch</th><th>Role</th><th>Slot</th></tr>")
    for s in card.sounds():
        origin = studio.label_for(s.get("origin", "")) if s.get("origin") else ("the song's own" if s.get("synth") == "deluge" else "")
        h.append(f"<tr><td>{_e(genres.synth_label(s.get('synth')))}</td><td>{_e(card.copy_name(s) or s.get('name', ''))}</td>"
                 f"<td>{_e(origin)}</td><td>{_e(s.get('role', ''))}</td>"
                 f"<td>{_e(S.slot_text(s.get('synth'), s.get('slot')))}</td></tr>")
    h.append("</table>")
    if card.samples():
        h.append("<h2>Samples</h2><p class='small'>" + "; ".join(
            _e(studio.label_for(x["id"]) if x.get("id") else os.path.basename(x.get("path", "")) + " (not in the library)")
            for x in card.samples()) + "</p>")
    mix = d.get("mix") or {}
    notes = [("CQ-18T scene", mix.get("cq_scene")), ("Mix", mix.get("notes")), ("Notes", d.get("notes"))]
    if any(v for _, v in notes):
        h.append("<h2>Notes</h2>")
        for k, v in notes:
            if v:
                h.append(f"<p><b>{_e(k)}:</b> {_e(v)}</p>")
    h.append(f"<p class='foot'>Song sheet · {_e(card.sid)} · {time.strftime('%d %B %Y')} · Studio Manager</p>")
    css = ("body{font-family:'Segoe UI','Inter',sans-serif;font-size:12pt;color:#14161a}"
           "h1{font-size:20pt;margin:0} h2{font-size:12.5pt;color:#1d4ed8;margin-top:14pt;margin-bottom:3pt}"
           ".facts{color:#4f535b} .setup{background:#d8f0e4;padding:4pt}"
           "th{background:#e4e5e8;text-align:left;font-size:10.5pt}"
           "td{font-size:10.5pt;border-bottom:1px solid #c9cbd0} th,td{padding:2pt 4pt}"
           ".warn{color:#9a3412} .small{font-size:10pt} .foot{color:#6b6f77;font-size:9pt;margin-top:12pt}")
    return f"<html><head><style>{css}</style></head><body>{''.join(h)}</body></html>"


def write_pdf(card, studio, path: str | None = None) -> str:
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
    path = path or os.path.join(card.folder, "Sheets", f"{card.sid} song sheet.pdf")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    w = QPdfWriter(path)
    w.setTitle(f"{card.sid} {card.name} - song sheet")
    w.setCreator("Studio Manager")
    size = QPageSize(QSizeF(*PAGE_IN), QPageSize.Unit.Inch, "KindleScribe")
    w.setPageLayout(QPageLayout(size, QPageLayout.Orientation.Portrait, QMarginsF(0.32, 0.36, 0.32, 0.45),
                                QPageLayout.Unit.Inch))
    doc = QTextDocument()
    doc.setHtml(build_html(card, studio))
    f = doc.defaultFont()
    f.setPointSizeF(12)
    doc.setDefaultFont(f)
    doc.print_(w)
    del w
    _fix_info(path)
    return path


def _fix_info(path: str):
    """Qt 6.8.1 ends the PDF's info dictionary with "2" instead of ">>"; readers recover, but strict ones complain.
    Put the ">>" back in the same number of bytes, so every offset in the file stays right."""
    bad, good = b"/Trapped /False\n2\nendobj", b"/Trapped/False\n>>\nendobj"
    try:
        with open(path, "rb") as f:
            data = f.read()
        if bad in data[:2000]:
            with open(path, "wb") as f:
                f.write(data.replace(bad, good, 1))
    except OSError:
        pass
