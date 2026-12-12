"""The song sheet (spec 4.5): the card as a one- or two-page PDF in Nigel's Kindle format (3:4 page, about
7.4 × 9.9 in, slim margins, about 12 pt text), for the music stand with the PC off. Drawn with Qt's own PDF writer,
so the installed app needs nothing extra."""
from __future__ import annotations

import html
import os
import time

from sm import genres
from sm import song as S

PAGE_IN = (7.4, 9.87)


def _e(t) -> str:
    return html.escape(str(t if t is not None else ""))


def _kit_text(card) -> str:
    """The MPC kit for the facts line: its name when the MPC has been read, else the bare ID (1.48).

    The ID alone is what a card held before the project was read, and it is still worth printing - the name
    is nicer to read at a music stand, but "TPMP019" is enough to find the kit on the instrument.
    """
    kit = ((card.d.get("mpc") or {}).get("kit") or {})
    return kit.get("name") or kit.get("id") or card.kit or ""


def build_html(card, studio) -> str:
    d = card.d
    key = card.key_text()
    facts = " · ".join(x for x in [genres.genre_for(S.split_id(card.sid)[0]) or card.genre,
                                    f"{d.get('bpm')} BPM" if d.get("bpm") else "", key,
                                    f"swing {d.get('swing')}" if d.get("swing") not in (None, 50) else "",
                                    f"MPC kit {_kit_text(card)}" if _kit_text(card) else "",
                                    S.STATUS_LABELS.get(card.status, card.status)] if x)
    h = [f"<h1>{_e(card.sid)} {_e(card.name)}</h1><p class='facts'>{_e(facts)}</p>",
         f"<p class='setup'><b>To play:</b> {_e(card.setup_line())}</p>"]
    if d.get("master"):                                    # 1.1.5: the finished recording
        h.append(f"<p class='setup'><b>Master:</b> {_e(d['master'])} (in the song's Recordings folder)</p>")
    arr = card.arrangement()
    if arr:
        h.append("<h2>Arrangement</h2><table width='100%' cellpadding='3' cellspacing='0'><tr><th>Section</th><th>Bars</th><th>From bar</th><th>Plays</th></tr>")
        bar = 1
        for sec, bars in arr:
            who = ", ".join(f"{genres.synth_label(s['synth'])} {studio.name_of(s)}"
                            for s in card.sounds() if sec in s.get("plays_in", []))
            h.append(f"<tr><td>{_e(card.section_label(sec))}</td><td>{_e(bars)}</td><td>{bar}</td><td>{_e(who)}</td></tr>")
            try:
                bar += int(bars)
            except (TypeError, ValueError):
                pass
        h.append("</table>")
    h.append("<h2>Sounds</h2><table width='100%' cellpadding='3' cellspacing='0'><tr><th>Synth</th><th>Name</th><th>Patch</th><th>Role</th><th>Slot</th><th>Program</th></tr>")
    for s in card.sounds():
        sl = studio.slot_of(s) if genres.SYNTHS.get(s.get("synth"), {}).get("copies") else None
        origin = studio.label_for(s.get("origin", "")) if s.get("origin") else ("the song's own" if s.get("synth") == "deluge" else "")
        h.append(f"<tr><td>{_e(genres.synth_label(s.get('synth')))}</td><td>{_e(studio.name_of(s))}</td>"
                 f"<td>{_e(origin)}</td><td>{_e(s.get('role', ''))}</td>"
                 f"<td>{_e(S.slot_text(s.get('synth'), sl) if sl else '')}</td>"
                 f"<td>{_e(S.program_text(s.get('synth'), sl) if sl else '')}</td></tr>")
    h.append("</table>")
    if card.patterns():                                   # 1.1: the patterns the song uses, song copies first
        h.append("<h2>Patterns</h2><table width='100%' cellpadding='3' cellspacing='0'><tr><th>Pattern</th><th>Part</th>"
                 "<th>Bars</th><th>On the Deluge</th></tr>")
        for x in card.patterns():
            pid = x.get("id", "")
            p = studio.pattern(pid)
            clip = x.get("clip") or {}
            # 1.47: the sheet says the same three things the card does — a clip matched to the library, a clip
            # that matches nothing, and a pattern on the card the song does not play.
            if not pid and clip:
                name, part, bars = f"Clip {clip.get('n', '?')}", (clip.get("kind") or "").title(), clip.get("bars", "")
                near = x.get("near") or {}
                np = studio.pattern(near.get("id", "")) if near else None
                what = (f"closest to {np.label} ({near['score']:.0%})" if np else "not in the library")
                where = f"in the song, section {clip.get('section', 0)} — {what}"
            else:
                folder = card.label if S.is_copy_id(pid) else (p.genre.title() if p else "")
                name, part, bars = (p.label if p else pid), (p.part.title() if p else ""), (p.bars if p else "")
                where = ("PATTERNS … / " + folder) if folder else ""
                if clip:
                    where = f"in the song, section {clip.get('section', 0)}" + (f" · {where}" if where else "")
                if clip.get("how") == "same notes":
                    where = f"{where} · same notes" if where else "same notes"
            if x.get("not_in_song"):
                where = (where + " · not in the song") if where else "not in the song"
            h.append(f"<tr><td>{_e(name)}</td><td>{_e(part)}</td>"
                     f"<td>{_e(bars)}</td><td>{_e(where)}</td></tr>")
        h.append("</table>")
    # 1.48: what the song's MPC project loads. The part name is his own, so it leads the row; `edited` is
    # printed because a preset name on a sheet is wrong, not approximate, once the sound has moved off it.
    mpc = d.get("mpc") or {}
    insts = mpc.get("instruments") or []
    if insts:
        h.append("<h2>On the MPC</h2><table width='100%' cellpadding='3' cellspacing='0'>"
                 "<tr><th>Part</th><th>Instrument</th><th>Preset</th></tr>")
        for x in insts:
            preset = x.get("preset") or ""
            if preset and x.get("edited"):
                preset += " (edited)"
            h.append(f"<tr><td>{_e(x.get('track', ''))}</td><td>{_e(x.get('instrument', ''))}</td>"
                     f"<td>{_e(preset)}</td></tr>")
        h.append("</table>")
        if mpc.get("project"):
            h.append(f"<p class='small'>Project {_e(mpc['project'])}</p>")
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
