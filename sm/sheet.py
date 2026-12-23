"""The song sheet (spec 4.5): the card as a one- or two-page PDF in Nigel's Kindle format (3:4 page, about
7.4 × 9.9 in, slim margins, about 12 pt text), for the music stand with the PC off. Drawn with Qt's own PDF writer,
so the installed app needs nothing extra."""
from __future__ import annotations

import html
import os
import re
import time

from sm import cliplist
from sm import genres
from sm import grid as G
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


COLUMNS = 7                          # as many sections as fit the page side by side and can still be read


def arrangement_html(card) -> list[str]:
    """The song card's grid, printed (1.70, spec 34.2): equal columns, in bands when the song has many sections."""
    g = G.of(card)
    if not g:
        return []
    lets, secs = G.letters(g), g["sections"]
    out = [f"<h2>Arrangement</h2><p class='small'>{_e(G.summary(card))}</p>"]
    for at in range(0, len(secs), COLUMNS):
        band = secs[at:at + COLUMNS]
        wide = 84 // COLUMNS
        if at:
            out.append("<p class='small'></p>")
        out.append("<table width='100%' cellpadding='2' cellspacing='2'><tr><td class='g' width='16%'></td>" + "".join(
            f"<td class='g' align='center' width='{wide}%'><b>{_e(G.label(g, s).replace('Transition ', 'T'))}</b>"
            + (f"<br/>{s['from']}–{s['to']}" if g["view"] != "song" else "") + "</td>" for s in band)
            + f"<td class='g' width='{wide * (COLUMNS - len(band))}%'></td>" * (len(band) < COLUMNS) + "</tr>")
        for t in g["tracks"]:
            row = [f"<tr><td class='g'><b>{_e(G.track_label(t))}</b></td>"]
            for s in band:
                what = G.cell(g, s, t, lets)
                colour = ("#f6e7c1" if s["kind"] == "transition" and (what or not s["filled"]) else
                          "#e4e5e8" if what else "")
                row.append(f"<td class='g' align='center'{f' bgcolor={chr(34)}{colour}{chr(34)}' if colour else ''}>"
                           f"{_e(what)}</td>")
            out.append("".join(row) + "<td class='g'></td>" * (len(band) < COLUMNS) + "</tr>")
        out.append("</table>")
    return out


def build_html(card, studio, effects=None, cq_new_page: bool = False) -> str:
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
    h += arrangement_html(card)
    arr = [] if G.of(card) else card.arrangement()         # typed before 1.70, for a song with no grid yet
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
    h.append("<h2>Sounds</h2><table width='100%' cellpadding='3' cellspacing='0'><tr><th>Synth</th><th>Name</th><th>Preset</th><th>Role</th><th>Slot</th><th>Program</th></tr>")
    for s in card.sounds():
        sl = studio.slot_of(s) if genres.SYNTHS.get(s.get("synth"), {}).get("copies") else None
        origin = studio.label_for(s.get("origin", "")) if s.get("origin") else ("the song's own" if s.get("synth") == "deluge" else "")
        h.append(f"<tr><td>{_e(genres.synth_label(s.get('synth')))}</td><td>{_e(studio.name_of(s))}</td>"
                 f"<td>{_e(origin)}</td><td>{_e(s.get('role', ''))}</td>"
                 f"<td>{_e(S.slot_text(s.get('synth'), sl) if sl else '')}</td>"
                 f"<td>{_e(S.program_text(s.get('synth'), sl) if sl else '')}</td></tr>")
    h.append("</table>")
    if card.patterns():                                   # 1.70.1: the card's own list, clip by clip
        h.append("<h2>Patterns</h2><table width='100%' cellpadding='3' cellspacing='0'><tr><th>Clip</th>"
                 "<th>Plays in</th><th>Bars</th><th>Pattern</th></tr>")
        h += [f"<tr><td>{_e(r.clip)}</td><td>{_e(r.plays)}</td><td>{_e(r.bars)}</td><td>{_e(r.pattern)}</td></tr>"
              for r in cliplist.rows(card, studio)]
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
    # 1.62: the CQ scene is printed on the Effects page from the CQ's setting; an old card's typed one stays here
    # only when there is no Effects page to carry it
    notes = [("CQ-18T scene", None if effects is not None else mix.get("cq_scene")), ("Mix", mix.get("notes")),
             ("Notes", d.get("notes"))]
    if any(v for _, v in notes):
        h.append("<h2>Notes</h2>")
        for k, v in notes:
            if v:
                h.append(f"<p><b>{_e(k)}:</b> {_e(v)}</p>")
    h.append(f"<p class='foot'>Song sheet · {_e(card.sid)} · {time.strftime('%d %B %Y')} · Studio Manager</p>")
    if effects is not None:
        h.append(effects_page(card, effects, cq_new_page))
    css = ("body{font-family:'Segoe UI','Inter',sans-serif;font-size:12pt;color:#14161a}"
           "h1{font-size:20pt;margin:0} h2{font-size:12.5pt;color:#1d4ed8;margin-top:14pt;margin-bottom:3pt}"
           ".facts{color:#4f535b} .setup{background:#d8f0e4;padding:4pt}"
           "th{background:#e4e5e8;text-align:left;font-size:10.5pt}"
           "td{font-size:10.5pt;border-bottom:1px solid #c9cbd0} th,td{padding:2pt 4pt}"
           ".g{font-size:8.5pt;border:none;padding:2pt} .warn{color:#9a3412} .small{font-size:10pt} .foot{color:#6b6f77;font-size:9pt;margin-top:12pt}"
           ".fx td{font-size:9.5pt;border-bottom:none;padding:0pt 3pt} .fx th{font-size:9.5pt}"
           ".dev{font-size:10.5pt;font-weight:bold} .src{color:#4f535b;font-size:9.5pt}"
           ".grp{color:#6b6f77;font-size:9.5pt;font-weight:bold} .was{color:#6b6f77}"
           ".cq td{font-size:9.5pt;padding:1pt 3pt} .cq th{font-size:9.5pt;padding:1pt 3pt}")
    return f"<html><head><style>{css}</style></head><body>{''.join(h)}</body></html>"


# ------------------------------------------------------------------------------------ the Effects page (1.62)
BOX = "□"                      # a value nobody has noted yet: room to write it down at the pedal


def _val(s, base, key, kind_default):
    """A value as the sheet prints it: bold with the studio default after it in grey when it differs."""
    v = s.get(key)
    b = base.get(key)
    if not v:
        return BOX
    if s.kind != "default" and v != b:
        return f"<b>{_e(v)}</b> <span class='was'>({_e(b or BOX)})</span>"
    return _e(v)


def _source_line(lib, s) -> str:
    if s.kind == "default":
        return "Studio default"
    n = len(lib.differs(s))
    what = {"song": "Song copy", "factory": f"{s.label} · factory preset"}.get(s.kind, f"{s.label} · your own")
    bit = f"{what} · {n} change{'' if n == 1 else 's'}"
    if lib.default_moved(s):
        bit += " · ⚠ the default has changed since"
    return bit


def _pairs(cs):
    """Left and right controls side by side on one line ("Feedback L · R   11:00 · 11:00"), so a stereo pedal
    does not take twice the page. -> [(name, [keys])]."""
    out, used = [], set()
    keys = {c["key"]: c for c in cs}
    for c in cs:
        k = c["key"]
        if k in used:
            continue
        if k.endswith(" L") and (k[:-2] + " R") in keys:
            used.update({k, k[:-2] + " R"})
            out.append((c["name"][:-2] + " L · R", [k, k[:-2] + " R"]))
        else:
            used.add(k)
            out.append((c["name"], [k]))
    return out


WIDE = "predelay"                # a pedal with pages of its own (the Mercury X) takes the page's width, a line to a page


def _wide(dev) -> bool:
    return any(c["group"] == WIDE for c in dev.controls)


def _pedal(lib, card, dev) -> str:
    from sm.effects import devices as DV
    s = lib.for_song(card.d.get("effects"), dev.code, card.sid)
    head = (f"<p class='dev'>{_e(dev.name.upper())} · {_e(dev.role)}</p>"
            f"<p class='src'>{_e(_source_line(lib, s))}</p>")
    shown = DV.shown(dev, s.values)
    groups = [(g, [c for c in shown if c["group"] == g]) for g in DV.GROUP_ORDER]
    groups = [(g, cs) for g, cs in groups if cs]
    if not _wide(dev):
        return head + _groups(lib, dev, s, groups)
    base, rows = lib.defaults[dev.code], []
    for g, cs in groups:                                     # a line for each of its pages, like the CQ's FX units
        bits = []
        for c in cs:
            v, was = s.get(c["key"]), base.get(c["key"])
            bit = f"{_e(c['name'])} {_e(v) or BOX}"
            if s.kind != "default" and v != was:
                bit = f"{_e(c['name'])} <b>{_e(v) or BOX}</b>" + (f" <span class='was'>({_e(was)})</span>" if was else "")
            bits.append(re.sub(r" (?![^<]*>)", "&nbsp;", bit))       # a name never parts from its value
        rows.append(f"<tr><td width='15%'><b>{_e(DV.GROUPS[g])}</b></td><td>{' · '.join(bits)}</td></tr>")
    return head + "<table class='fx' width='100%' cellspacing='0'>" + "".join(rows) + "</table>"


def _groups(lib, dev, s, groups) -> str:
    from sm.effects import devices as DV
    base = lib.defaults[dev.code]
    out = ["<table class='fx' width='100%' cellspacing='0'>"]
    for g, cs in groups:
        if g != "panel":
            out.append(f"<tr><td colspan='3' class='grp'>{_e(DV.GROUPS[g].lower())}</td></tr>")
        for name, keys in _pairs(cs):
            if dev.code == "SL" and keys == ["X"]:            # the same position means a different thing per mode
                name = f"X ({DV.SLOER_X[s.get('Mode')]})" if s.get("Mode") in DV.SLOER_X else "X"
            vals = [s.get(k) for k in keys]
            if len(keys) == 2 and vals[0] and vals[0] == vals[1] and base.get(keys[0]) == base.get(keys[1]):
                keys = keys[:1]                               # the two sides agree: print it once
            val = " · ".join(_e(s.get(k)) or BOX for k in keys)
            differ = s.kind != "default" and any(s.get(k) != base.get(k) for k in keys)
            if differ:
                val = f"<b>{val}</b>"
            was = (" · ".join(_e(base.get(k)) or BOX for k in keys)) if differ else ""
            out.append(f"<tr><td width='54%'>{_e(name)}</td><td align='right'>{val}</td>"
                       f"<td align='right' class='was'>{was}</td></tr>")
    out.append("</table>")
    return "".join(out)


def _cq(lib, card, dev) -> str:
    from sm.effects import devices as DV
    s = lib.for_song(card.d.get("effects"), dev.code, card.sid)
    base = lib.defaults[dev.code]
    scene = s.get("Scene") or (card.d.get("mix") or {}).get("cq_scene", "")
    h = [f"<p class='dev'>CQ-18T · mixer</p><p class='src'>{_e(_source_line(lib, s))}"
         f"{' · Scene ' + _e(scene) if scene else ''}</p>",
         "<table class='cq' width='100%' cellspacing='0' cellpadding='1'><tr><th>Channel</th>"
         + "".join(f"<th>{_e(c)}</th>" for c in DV.CQ_COLUMNS) + "</tr>"]
    for ch in DV.CQ_CHANNELS:
        h.append(f"<tr><td>{_e(ch)}&nbsp;&nbsp;</td>" + "".join(
            f"<td>{_val(s, base, DV.cq_key(ch, col), 'number')}</td>" for col in DV.CQ_COLUMNS) + "</tr>")
    h.append("</table>")
    outs = " · ".join(f"{o} {_val(s, base, o, 'number')}" for o in ("OUT 1+2", "OUT 3+4", "OUT 5+6", "Main LR"))
    h.append(f"<p class='small'><b>Outputs</b> {outs}</p>")
    rows = []
    for n in (1, 2, 3, 4):
        u = f"FX {n}"
        model = s.get(f"{u} · Model")
        if model == DV.NOT_USED:
            rows.append(f"<tr><td><b>{u}</b></td><td>Not used</td></tr>")
            continue
        bits = [f"{_val(s, base, f'{u} · Model', 'switch')}"]
        for c in DV.shown(dev, s.values):
            if c["group"] == f"fx{n}" and c["key"] != f"{u} · Model":
                bits.append(f"{_e(c['name'])} {_val(s, base, c['key'], c['kind'])}")
        rows.append(f"<tr><td><b>{u}</b></td><td>{' · '.join(bits)}</td></tr>")
    h.append("<p class='grp'>FX units</p><table class='fx' width='100%' cellspacing='0'>" + "".join(rows)
             + "</table>")
    return "".join(h)


CQ_START, CQ_END = "CQ-18T · mixer", "FX units"


def effects_page(card, lib, cq_new_page: bool = False) -> str:
    """Every device, every setting, on a page of its own (spec 30.7): the pedals side by side across the top,
    three to a row, the mixer below. The text is 9.5 pt at the smallest; a page that will not hold it runs on."""
    pedals = [d for d in lib.devices if d.code != "CQ" and not _wide(d)]
    h = ["<div style='page-break-before:always'></div>",
         f"<h1>{_e(card.sid)} {_e(card.name)} — Effects</h1>",
         f"<p class='src'>Bold differs from the studio default, shown after it in grey. {BOX} = not noted yet.</p>"]
    for i in range(0, len(pedals), 3):
        h.append("<table width='100%' cellspacing='3' cellpadding='2'><tr>")
        for dev in pedals[i:i + 3]:
            h.append(f"<td width='33%' valign='top' style='border:1px solid #c9cbd0'>{_pedal(lib, card, dev)}</td>")
        h.append("</tr></table>")
    for dev in lib.devices:                                  # 1.72: the Mercury X, never cut across two pages
        if _wide(dev):
            h.append("<div style='page-break-before:always'></div><table width='100%' cellspacing='3' cellpadding='2'><tr><td style='border:1px solid #c9cbd0'>"
                     f"{_pedal(lib, card, dev)}</td></tr></table>")
    cq = lib.device("CQ")
    if cq is not None:
        if cq_new_page:                    # the mixer's table is never split from its heading (write_pdf decides)
            h.append("<div style='page-break-before:always'></div>")
        h.append(_cq(lib, card, cq))
    return "".join(h)


def write_pdf(card, studio, path: str | None = None, effects=None) -> str:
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
    def make(cq_new_page):
        doc = QTextDocument()
        f = doc.defaultFont()
        f.setPointSizeF(12)
        doc.setDefaultFont(f)
        doc.setHtml(build_html(card, studio, effects, cq_new_page))
        return doc
    cq_new_page = effects is not None and _splits(make(False), w)   # 1.62: never split the mixer's table
    doc = make(cq_new_page)
    doc.print_(w)
    del w
    _fix_info(path)
    return path


def _page_of(doc, text, page_h):
    """The page a line of text lands on, laid out a page at a time. -> 0-based, or None."""
    b = doc.begin()
    while b.isValid():
        if text in b.text():
            return int(doc.documentLayout().blockBoundingRect(b).top() // page_h)
        b = b.next()
    return None


def _splits(doc, writer) -> bool:
    """Would the mixer's block start on one page and end on another, once laid out on the writer's page?"""
    from PySide6.QtCore import QSizeF
    from PySide6.QtGui import QPageLayout
    r = writer.pageLayout().paintRect(QPageLayout.Unit.Inch)
    dpi = 96.0                         # what print_ lays a document out at before scaling it to the printer
    doc.setPageSize(QSizeF(r.width() * dpi, r.height() * dpi))
    f = doc.rootFrame().frameFormat()
    f.setMargin(2 / 2.54 * dpi)        # 1.72: print_ puts 2 cm of its own round every page, so count it here too
    doc.rootFrame().setFrameFormat(f)
    h = r.height() * dpi
    a, b = _page_of(doc, CQ_START, h), _page_of(doc, CQ_END, h)
    return a is not None and b is not None and a != b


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
