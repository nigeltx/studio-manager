# Studio Manager

Windows GUI app (Python 3.12 + PySide6): one app for the studio's songs, patterns, patches, kits and samples.
Six sections on a rail — SONGS, PATTERNS, PRESETS, KITS, SAMPLES, EFFECTS (1.62) — with ⚙ Settings, History and
? Help (the updater) at its foot.

**The word on screen is "preset", never "patch"** (1.68, Nigel: *change the word patch to preset universally because
it is confusing*). It is a word for what he SEES: the section's internal key is still `patches`, the package is
`sm/patches`, the database `patches.db`, and the Drive folder is still `Studio\Patches` — where a message means
that folder it says Patches (Studio › Patches, the Patches folder, Patches › Iridium › Backups). Any new on-screen
text says preset. `Patch Manager` stays, as the old app's name.

**Nigel owns this app and does not code or debug.** He says what he wants; Claude builds, tests, releases and
copies to Drive. So: plain modules, a test for every core behaviour, no clever metaprogramming, and when
something is proven at the bench, write the proof down here.

The design is the spec PDF in Google Drive at Studio → Software → Studio Manager →
`Studio_Manager_Spec_vX.Y.pdf`; its number matches the app's major.minor, and its build sources are in the
claude.ai Music Studio project at `claude/studio-manager-spec/vX.Y/`.

**[HISTORY.md](HISTORY.md) says how the app got here** — what Nigel asked for, when, and why things are the
way they are. This file says how it works now. Read the history when a decision looks arbitrary; read the
freeze story in it before adding any instrumentation.

**Instruments are packages** (1.69, spec 33; Nigel, 18 Dec 2026: *make the app modular and flexible enough to add
and remove synths and effects without gutting the app*, *it should include things like the deluge and mpc*, *one
self-contained module per synth is really good*). `sm/instruments/` holds one package per instrument — `take5`,
`sub37`, `deluge`, `iridium`, `mpc` — whose `__init__.py` is its **description** (`base.Instrument`: plain fields,
each defaulting to "not this", and hooks such as `slot_text`, `program_for`, `place`, `rename`, `single_file`,
`driver` that import the instrument's own code lazily). `sm/instruments/__init__.py` is the **registry** (`all`,
`keys(role)`, `with_role`, `get`, `label`, `find`, `kit_codes`), in toolbar order; `RETIRED` keeps a removed
instrument's label and ID codes for ever (the Syntakt rule). **Nothing outside `sm/instruments` may name an
instrument's key in quotes more than it did on 18 Dec 2026**: `tests/test_instruments.py` holds that file by file
in `ALLOWED`, which only goes down. 1.69 moved the TABLES (Presets' order, file types, labels, folders, aliases,
factory banks, audition, reads, drivers, port words, tags-first, rebuilt, song copies and renaming, the card's
channel/clip/slot text/program changes, Change genre's rename-inside, kit codes and folders) onto the
descriptions; the code still lives in the sections and moves into each package in a 1.69.x step — the Iridium
first (done in 1.69.1: `sm/instruments/iridium/` holds `qpat.py`, `card.py`, `window.py`, `midici.py`, and Presets'
window reaches it only through description hooks — `menu`, `read`, `row_menu`, `apply`, `presence`, `window_mixin`,
`slots_as_list`, `onsynth_tip`, `copy_note`, `presence_tips`), the Deluge last — each lowering `ALLOWED`. **The registry imports its packages with a plain `from . import …` in `_load`, never `importlib`** — the Windows
build bundles only imports it can see, and 1.69.0 never shipped: its installed app raised ModuleNotFoundError at
once, which a windowed build shows as a dialog nobody can press, so the clean PC just hung. `packaging/sm.spec`
also collects `sm.instruments` (with the repo on `sys.path`, or `collect_submodules` silently finds nothing).
**Build the installer locally and run `--selftest` before blaming Windows**: `pyinstaller packaging/sm.spec` works
in the Linux container and reproduced this in seconds. **A new instrument is a new package added to `PACKAGES`**; a
table that still needs one entry per instrument is a bug the registry exists to prevent (1.49's `KeyError:
'iridium'`). **Effects devices can be retired** (`effects.devices.retired` / `set_retired`,
`Effects\_Studio Manager\retired-devices.json`, Settings › Effects — devices… › Retire / Bring back): a retired
device leaves `Library.devices` (the card, the Effects list, the sheet) and stays in `Library.all_devices`, which
`songcopies` uses so its song copies still move with a genre change; nothing on Drive is touched.

---

## The model

**Song IDs** — genre code + two digits (`PG04`), from `Songs\_Studio Manager\ids.json`. `studio.next_id` also
checks every song folder and the Deluge's song names, and never reuses a number a series has had. Songs from
before genres keep their IDs (PS01 → series PS).

**Genre codes** — two capitals: the first is the genre, the second the sub-genre within it, so Psy › Chill is
`PC`. A sub-genre's letter only has to be unlike the others in its own genre (Techno has Melodic M and
Minimal N). `sm/genres.py` holds `FAMILIES` (letter → genre), `SUBS` (code → sub-genre) and `GENRES`
(code → "Psy Chill"); `folder_parts()` gives `("Psy", "Chill")`, and `read()` splits a pre-1.12 genres.json on
the way in. The list lives in `Songs\_Studio Manager\genres.json`, is edited in Settings › Genres…, and a code
that IDs use is locked. `genres.apply()` refreshes the tables built from it (`LISTENERS`); `DEFAULT_GENRES` is only the start, not the
list. Each genre also has a short name (`SHORTS`, genres.json `"short"`), which was the kit pattern's name on
the Syntakt and is now just a short label.

**Drum mapping standards** — `sm/patterns/standards.py` (1.20). A pattern's drum rows are named *voices*
(kick, chat, tomm) and a **standard** says where each voice lives on a device: `rows` (a Deluge kit, from the
bottom), `notes` (GM), `pads` (an MPC drum program). Built in: **DRUMS-3** (1.57; since 1.58 what the
library is WRITTEN in as well as the kits and the default send) and **MPC** (1.33-1.56's kits). **DRUMS-2,
the library's layout from 28 Nov 2026 to 1.57, is retired in 1.58** — see the DRUMS-3 paragraph below.
**1.50 took TRIG off DRUMS-2 and retired DRUMS-1 and GM1** (Nigel, 12 Dec 2026: *remove the TRIG row, I'm
never going to use it*, *why are we keeping drums-1?*, *get rid of gm, i'm never going to use it*). Three
things about it are load-bearing:
**DRUMS-1 was RETIRED rather than having TRIG taken out of it.** Its TRIG sat at row 8 of 13, so removing the
row would shift Perc / FX 1–3 and the kick click down one and misread the very files DRUMS-1 existed to read
— a DRUMS-1 that cannot read a DRUMS-1 file is worse than none. Its row order is frozen in
`standards.D1_ROWS` / `D1_VOICES`, **TRIG included**, and read by one thing: `model.convert_d1_to_d2`.
**GM1 went from the registry but its note map did not.** `standards.GM_ACCEPTS` is General MIDI's note →
voice table, and `midifile.py` is its only reader. GM note numbers are what the drum notes in ANY MIDI file
MEAN, not a device Nigel chose, so the import needs it whatever the registry holds — and until 1.50 it read
the table off the GM1 standard with a `.get("GM1", {})` default, so retiring GM1 would have left it EMPTY and
every imported drum file landing nowhere, in silence.
**Both names stay recognised for ever** (`standards.RETIRED`, `retired()`), the same rule as `marker.OLD` and
`trash.OLD`. A retired name in a `.pmpat`'s `standards` claim is a WARNING and the claim is pruned; an
*unknown* name is still an error, because unknown means a typo and retired means recognised.
A pre-1.50 file is **brought across on the way in, never refused** — `model.bring_forward` for a `.pmpat` and
`set_from_dict` → `convert_d1_to_d2` for a `.pmset`. Refusing was the first thing tried and it would have
made every Archive revision, every pattern restored from a library's trash, every old file under Imported or
User, and the `PC01.pmset` that ships for the self-test unreadable — and made the migration a condition of
opening the app rather than a tidy-up. **The rows are remapped before the TRIG notes are dropped**, because
DRUMS-1's TRIG is row 8 and the remap is what identifies it.
**A pattern's hash does not move.** TRIG was never part of what a pattern plays, so all nineteen of Nigel's
hash the same before and after the migration — which is what stops this becoming 1.33.4, where a standard
changing shape orphaned every card file written in it. **Check that property before changing a standard's
shape again.**
`migrations._patterns_trig` → `library.drop_trig_rows` is the one-time strip. It matches on the row NAME
(`"trig"`), not an index, so one rule covers DRUMS-2's row 15 and DRUMS-1's row 8; it edits the raw JSON so
every other field survives; and it **leaves Archive folders alone**, because those are the revisions
`deluge.match()` names a card file by and rewriting them would change the hashes that recognise them.
`model.trigger_rows` reads `standards.WAS_TRIGGER_ROW` so an unmigrated file still matches a clip — without
it, 1.48.1's fix would silently undo itself and his whole drum library would read as "not in the library"
again. **`D1_TO_D2` maps TRIG to `""` and its notes are DROPPED**: until 1.50 anything DRUMS-2 could not
place fell back to the kick, which is right for the kick click and would have turned all 219 TRIG notes in
his library into kick hits.
**1.46 dropped the `tracks` kind** (a track and a note, for a machine with one voice per track): the Syntakt
was its only device and Send demo its only writer, both gone in 1.26, so for three releases such a standard
could be created and then do nothing. Re-add it with its writer, not before.
**The Roland TR-8S came and went on 10 Dec 2026** — mapped as a `notes` standard with `base` 35
in 1.44, removed in 1.46 when Nigel settled on the MPC as his only drum machine. Its notes were all
Roland's factory numbers, which are General MIDI's own; what mapping it proved is why it went, and
HISTORY.md holds that.

**The MPC is a `notes` standard, not a `pads` one** (1.24). Akai's current default is *chromatic C1* — pad A01
is note 36 and the pads run chromatically up — so on a modern MPC a pad and a note are the same thing, and the
MPC needs no new write path. **`MPC Factory` went in 1.33.2.** It placed the six voices Akai's factory kits
agree on (kick, snare, closed and open hat on A01–A04, clap A05, a cymbal A08) and left the other twelve
unplaced, which was the only honest way to promise that a stock kit plays untouched (Nigel, 3 Dec 2026: *just
play it without having to touch the MPC*). 1.33 normalized all 441 kits so every voice has a note, which
leaves a guess at six pads nothing to do; `standards.OLD_NAMES` keeps the name readable. `DEFAULT_SENDS` is `["DRUMS-3"]` since 1.57 (before that `["MPC"]` from 1.33.1 — GM1 in 1.22 on the wrong
belief that MPC pads answered GM note numbers, MPC Factory in 1.24, DRUMS-2 in 1.25 once Nigel chose to align
his kits to it instead, and the MPC standard once 1.33 aligned all 441 of them to its notes (named
`MPC DRUMS-2` until 1.33.2 — Nigel: *MPC Drums-2 can then just become MPC, because drums 2 is the standard**)).
A DRUMS-2 send needs a fifteen-row Deluge MIDI kit laid out by hand; an MPC send is rows in note order from
35, which a plain Deluge MIDI kit already is. The others stay in the registry, unticked. Nigel's own live in `Patterns\_Studio Manager\standards.json` and **win for a name they both hold**, so
a built-in can be corrected without a release. `VOICES` is the union of every standard's voices, wider than any
one layout, because an MPC drum program holds 128 pads. Three rules that are the point: a standard may be
**unable to express** a voice and says why (`cant`); two voices may **share** one place (DRUMS-2's three
Perc / FX voices did, until it was retired) and that is a place, not a gap; and **a pattern keeps voices, not positions** —
the row index in a note is only an index into that pattern's own standard, so `standards` on a .pmpat is the
list of others it is good for, checked when it was saved. `model.LAYOUTS` and `OLD_TO_NOW` are built
from the registry (`rebuild_from_standards()` after an edit). The translation happens at exactly one seam since 1.26:
`model.deluge_xml(p, to)` / `translated_rows` for the Deluge. (`demo.track_of` was a second seam until 1.26.) A voice the
target can't express is **named on the plan's line**, and one that is `standards.CRITICAL` (the kick) blocks
the send. `sm/patterns/ui/mapping.py` is the card and `sm/patterns/mapsheet.py` prints it. `library.write_song_feedback` / `load_song_verdicts` and
`db.verdict` are the keep-or-delete cycle (see the model above).

**DRUMS-3 is the kits' standard since 1.57** (Nigel, 12 Dec 2026: *Migrate to the drums-3 standard*). Sixteen
voices on MPC bank A, pad = note − 35: kick, snare, closed hat, open hat / rim, clap, ride, crash / shaker,
low, mid, high tom / Perc-FX 1-4, notes 36-51, with `perc4` a voice of its own. **Kick 2 plays pad B01, note 52** (1.57.1, Nigel: *rumble on second
kick*), the bank-B mirror of the kick — so **B01 is kept for the second kick on every kit and left EMPTY on
one that has none**, and leftovers start on B02 at the earliest; otherwise a rumble would play whatever
leftover landed there. `mpcmove.SEND_NOTES` is bank A plus that pad, and the Deluge's DRUMS-3 kit has
seventeen rows. **Vocal and TRIG are `cant`**, so a send names them rather than moving them. **The kit's SOUNDS are moved, not its note map**
(`sm/kits/library/mpcmove.py`): the note-map version failed his tap test, because what he plays is A01-A16.
The map is set back to Akai's chromatic default, so **a chromatic map proves nothing** — Akai's untouched kit
has it too — and `mpcmove.is_drums3_layout` asks where the sounds are (chromatic AND a plan that would move
nothing). `looks_normalized`, `map_from_file` and `mpcrecord.state_of` all go through it. **Record entries
carry their `standard`**; one without is MPC and is read by MPC's notes (`mpcnorm.mpc_notes`), so kits from
1.33-1.56 do not read as lost before they are converted. A saved send of `["MPC"]` is moved to DRUMS-3 once
by `migrations._drums3_send`, which records that it ran so a deliberate MPC tick is never undone. The bulk
conversion of a card runs outside the app, from `tools/drums3`, importing `mpcmove` so the two cannot drift.
**What moves with a pad**, all proved against a parse of the written file: in JSON `drum.instruments[i]`,
`padGroup.value{i}`, `programPads.pads.value{i}` (colour), `customQLinks[].targetData[].instrumentIndex`
(< 128 is a pad, 257 the whole program), and `muteTargets` / `simultPlayTargets` — **1-BASED pad numbers,
0 for none**; in MPC-V XML the `<Instrument number>`, `<PadGroupMap>`, the colours as escaped JSON inside
`<ProgramPads-v2.10>`, and `<QLinkAssignments>` with a 0-based `<Pad>`. A pad with no sound whose only job
is to mute others is a **stop pad** and is carried with the leftovers. Bank B mirrors bank A for a second
kick, snare or hat; the rest follows straight after the last mirrored pad. "RS" as a whole word is a
rimshot. When a name places nothing, Akai's `<genre>-<type>-` word decides (`Kik`, `Snr`).

**The library is WRITTEN in DRUMS-3 since 1.58, and DRUMS-2 is retired** (Nigel, 12 Dec 2026: *Review
Studio Manager for all references to DRUMS-2 and make sure that they are now DRUMS-3*, then *Full switch*
and, for its Vocal notes, *Drop them*). `standards.WRITTEN_IN` is DRUMS-3. Five things carry it:
**DRUMS-3 is a NOTES standard with ROWS.** The kits read its `places` as MPC notes (36 up), and
`standards.row_names` gives any notes standard with a `base` its rows by `row_for` — kick 0 … Perc/FX 4 15,
the rumble 16 — so `model.LAYOUTS` holds every Deluge kit standard, not only `rows` ones. **Anything that
wants a row from DRUMS-3 must ask `row_for`, never `place`**: `place` gives the note, and that mistake was
in the MIDI import (`midifile`) and the Deluge kit verdict (`delugekit.check`) the day this landed.
**An old file is brought across on the way in, never refused** — the DRUMS-1 rule of 1.50, applied again.
`standards.OLD_ROWS` freezes DRUMS-1's and DRUMS-2's rows (`D2_ROWS`), `model.OLD_TO_NOW` maps them, and
`bring_forward` (a .pmpat) / `convert_old_set` (a .pmset) use it. **A kit .pmpat with NO layout is DRUMS-2**
(`standards.UNSAID`), because every one was written before 1.58; a DRUMS-3 name in such a file (perc4) is
left alone, so a forgotten layout costs nothing. DRUMS-2's row names ARE voices, so a converted file keeps
its names and only Vocal and TRIG go. `check_pattern` runs the same conversion first and names what it drops.
**The hash moves, because the row INDEX moves** (the snare is row 2 in DRUMS-2, row 1 in DRUMS-3), so
three things keep what was already written recognisable: `migrations._patterns_drums3` →
`library.to_drums3` rewrites every kit .pmpat outside Archive and writes each one's DRUMS-2 hash to
`Patterns\_Studio Manager\drums2-hashes.json` BEFORE the file changes (the only record of a pattern whose
Vocal went); `library._remember_drums2` adds every pattern's DRUMS-2 hash to `old_hashes` at each scan, so
a pre-1.58 card file reads as **"old"** — the app's own, needing a resend — never as Nigel's; and
`DB.rekey` moves a MIDI drum import's ID and genre from its DRUMS-2 hash to its new one (`hash_in_old_rows`).
A file sent in DRUMS-3 since 1.57 needs none of this: its hash IS the converted pattern's own.
**DRUMS-2 is still READ, never sent.** Every Deluge song saved before 1.57 holds its drum clips in DRUMS-2's
rows, so `standards.FROZEN` keeps it as a readable standard outside the registry: `model.readable_standard`
finds it, `song_hashes` and `standard_of` measure against it, `rows_back` inverts it, and `Studio.pattern_notes`
holds a drum pattern's positions in it too so an edited old clip still reads as near its pattern. It is
never listed, ticked or sent: `mapping.chosen_standards` skips a retired name and `migrations._drums2_send`
moves a saved DRUMS-2 tick to DRUMS-3. A user `standards.json` holding an edited DRUMS-2 is ignored on load.
`content_hash` is untouched, as ever.

**The Syntakt is a card standard played through a Deluge kit** (1.64, Nigel, 16 Dec 2026: *I'm using the
syntakt as a substitute for the mpc at the moment. I indeed need the mapping kept in the app*). `track_notes`,
no `base`, `channel` 10, `deluge_kit` "Syntakt": each voice's place is the Syntakt's trigger note (track − 1).
**Nothing is ever sent in it**: patterns go in DRUMS-3, and `sm/kits/library/drumkits.py` (Kits › Deluge drum
kits…) writes `KITS/SYNTAKT.XML` — DRUMS-3's seventeen rows, each sending that voice's Syntakt note — or
`KITS/Mpc.XML` for the MPC. The FOLDING (three toms on one track, ride and crash on another) lives in the kit,
which is why a pattern needs no second file; giving it a base would fold every sent pattern's rows instead.
`mapping.reach` calls it `"kit"`. The write reuses `send.apply` / `record` / `undo_plan`; its history is
`Kits\_Studio Manager\deluge-kits.json`. Its rows are his, settled in chat; `tests/kits/test_drumkits.py`
holds them as `NIGELS`.

**The Tonverk is two tracks played through a Deluge kit** (1.74, Nigel, 1 Jan 2027: *This will be my new drum machine*).
A Tonverk kit is a Subtracks instrument: eight sounds on ONE track, on notes 60 62 64 65 67 69 71 72, always. DRUMS-3 is
split over two tracks on channels 10 and 11, and **both answer the same eight notes**, so a place in the `Tonverk` standard
is the SOUND counted over both tracks (0-15), never a note; `standards.sends` gives the track and note, and
`drumkits.row_channels` the channel (the second track is always the next one up). Comparing its places with notes is a bug.
Proven on his Tonverk (`tests/kits/test_tonverk_kit.py` `PROVEN`). The rumble shares Perc/FX 4. Like the Syntakt it has no
`base` and is never sent in. What its card and its .eldrum / .tvpst files hold is in the claude.ai project,
`claude/tonverk/plan-and-facts-2027-01-01.md`; the Kits and Samples halves are not built yet.

**Every send writes a Deluge kit, and `base` is the whole path to an external drum machine.** A Deluge kit row
can be a `<midiOutput channel note>` row, so the Deluge sequences and the MPC makes the sound. That is what a
`notes` standard's **`base`** is for (1.20, Nigel: *I may have gm kits on my gear*): `standards.row_for` turns a
note into a kit row by `note - base`, which is why `is_deluge_kit()` accepts a notes standard that has one and
`reach()` calls it sendable. So a standard's notes never leave the app as notes — the ROW leaves, and the kit
loaded on the Deluge decides the note. Sparse rows are correct, not junk: General MIDI's perc is note 75, so
it would be kit row 40 of a kit ascending from 35, and the empty rows between simply do not play. **Read this before reasoning
about what a send "sends"** — three wrong answers in a row on 8 Dec 2026 came from reading the `places` tables
as note output instead of reading `row_for`. A standard with no `base` is `reach()` "card": describable and
printable, and `translated_rows` raises rather than writing it.

**Pattern IDs** — genre + part code + three digits (`PCBS014`); parts are DR BS CH LD PR AR FX. Kept in
`Patterns\_Studio Manager\ids.json`. Patterns live under `AI\Claude\<Genre>\<Sub-genre>\<Part>` and the Deluge
path matches. **A SONG's pattern is named after the song instead** — `PT02 DR`, `PT02 DR2` … in
`Patterns\Songs\<song>\` (`library.next_song_ids`, `copy_id`), because the registry mints per GENRE and a
song's pattern belongs to one song. Both shapes stay: the library still has its own patterns.

**A request is made FOR A SONG since 1.51** (Nigel, 12 Dec 2026: *I want to move away from generic
genre-based patterns to song-specific patterns*). `request.build`'s `song` field carries the card's id,
label, key, scale, bpm and `sketch`, read by `patchlinks.PatternHooks.song_facts`. With a song the request
names it, asks for the files in the song's folder, points at that folder's feedback.json, and **takes the
key, scale and tempo off the card** — a pattern in a key the song is not in is a misfit `studio.misfits`
would then report. What is TYPED still wins and is not captioned as the song's; the Request dialog greys
out genre, key and scale while a song is picked, because the card already says all three. `song_ids` mints
the song-shaped IDs. With no song it is the library request it always was.
**The song's facts are SHOWN, not just obeyed, and the sections ARE the request** (1.59, Nigel, 12 Dec
2026: *The genre, bpm, and key should inherit from the song. Sections should be pickable. Number of versions
can be removed because that will come from what is selected in sections. The chorus will always default as
the main pattern, with variations usually built off of that*). Picking a song fills genre, key, scale and
tempo from its card (`song_facts` carries `genre` now) and locks them; picking no song puts back what a
library request had. Greyed-out alone was the 1.51 behaviour and it left the fields showing whatever they
opened on, so the dialog and the request disagreed. **There is no count**: one pattern per ticked section,
one ID each. `tests/test_song_patterns.py` also walks every mode and part and asserts no request says DRUMS-2.

**A request is NEW or REPLACE, and there are no variations** (1.60, Nigel, 13 Dec 2026: *We need to remove
the variation functionality because all requests will be new ... The request type should be either new or
replace. If replace, the drop down should show the existing patterns for that song and the request should be
populated with the selected pattern's section*). 1.59 ticked Chorus by default and made every other ticked
section a variation of it, so a request for an Intro quietly asked for a second Chorus too, and a request
with nothing ticked named no section. **Nothing is ticked to start with, and a song request needs a
section** (Copy is off until one is). **NEW**: one pattern per ticked section, each on its own, `from` left
empty. **REPLACE**: `dialog.pick` lists the patterns of the song picked (a library pattern's when no song),
and the one picked fills part, length, style and section and locks them; the request keeps its ID and
section and tells Claude to **overwrite the file and keep no Archive copy** (his choice — unlike a take-back,
which archives). "Replace with Claude…" on a pattern opens on it and its song.
**A song request is ONE part of ONE section, and a section has no letter** (1.61, Nigel, 13 Dec 2026: *It's
too difficult to keep track of variations on requests. I just want the request to nail a section, then
update the section either by a request or by the deluge section changing. So no more A, B, C*; *I can only
request one part at a time*). 1.60's letters (`Intro A`, `Intro B`) lasted one day. A section's ID is
`library.section_id` — `IM02 DR Intro` — and it never moves on, so `next_song_ids` with a section returns
that one ID whether or not the file exists. **New and Replace stayed as a check, not a label** (*just to
make sure I don't do something stupid*): `library.section_exists` (live files at the TOP of the song folder
only — trash and Archive are not sections the song has) makes **New refuse a part the section already has**
and tell him to Replace, and Replace only lists what is there. The dialog's sections are one combo, not
ticks. **Replace warns before writing over work done on the Deluge** (*the app should warn me*):
`MainWindow._deluge_edits` names a pattern that was TAKEN IN (`from_deluge`, which the take-back writes) and
one whose clip on the song's card is "closest to" it but not taken in yet; the dialog shows it under the ID
and Copy asks again. **The Deluge side of "update the section" is the 1.56 take-back, unchanged** — it
archives and keeps the ID, unlike Replace, which keeps no copy.
**Remove a section** (Patterns › a song pattern or SOURCES › the song, right-click): every part's pattern for
the section goes through `sm/deletion.py` (Undo works), **no verdict is filed** — taking a section out says
nothing about whether its patterns were good — and `hooks.remove_section` → `song.remove_section` takes the
card's lines for those IDs and the section's arrangement entries. **The Deluge's clips stay** (his choice),
so a line for an unmatched clip stays too: the next Read Deluge would only put it back.
**`migrations._unletter_sections` → `library.unletter_sections`** did the one-time tidy, *keep the latest*:
per song, part and section the newest file (then the highest letter) becomes the plain ID, its feedback.json
entry and card lines (a clip's `near` too) follow it, and the others go to the library's trash through
`sm/deletion.py`. Only a word from `model.SECTIONS` plus one or two capitals counts as lettered
(`library.plain_section`), so a section of his own called `Groove A` is never touched; a plain ID already
taken leaves that group alone — **unless it holds the same notes as one of the lettered files**, which is
what IM02's 1.60 rename left (1.61.1, *I still have a ton of duplicate patterns in Glass Choir*): it wrote
the lettered files BESIDE the old ones, so the folder held four patterns twice and 1.61.0 skipped every
group. 1.61.1 writes the latest over such a leftover (its notes are in the trash with the lettered twin) and
then **removes duplicates**: any two top-level files in a song folder with the same notes are one pattern,
the plain section ID kept (`IM02 DR Intro` over `IM02 DR`). Same notes is the whole test, never a name.
It runs again as `migrations._song_duplicates`, because a PC that ran 1.61.0 has the first step marked
done. `tests/data/glass_choir` is his real folder. The renamed patterns' old files stay on the Deluge's card
until they are sent again. `library.section_of` still reads a 1.60 ID with its letter.
**A reused ID must not erase the old pattern's reason** (1.60, and more true since 1.61, where a section's ID
is the same for every pattern it ever has). `write_song_feedback` dropped a gone entry whose ID
was live again, which was right for Undo and wrong once IDs are reused: the new Intro would wipe the only
record of why the old one went. So a gone entry now carries the pattern's `hash`; a live pattern with that
hash is the old one back (Undo, entry dropped), anything else is a new pattern under the old name, and the
entry is kept as `"<ID> (gone <decided>)"`. An entry without a hash (written before 1.60) is kept — a
duplicated line costs nothing, a lost reason costs a repeated pattern. The request's thrown-away line says an
ID there may be reused.
**`Pattern.label` no longer repeats the name when the ID already holds it** — `IM02 DR Intro`, not
`IM02 DR Intro Intro` (*The section names are duplicated, such as intro intro*).
**The "Also suits" ticks are gone** (*I don't know what the MPC checkbox does*): DRUMS-3 is the MPC's own pad
layout, so asking a DRUMS-3 pattern to suit MPC as well asked nothing. A `.pmpat` may still carry
`standards`, and `check_pattern` still checks it.

**Sections are the app's own word** (1.52). `model.SECTIONS` is the vocabulary and `Pattern.section` the
field — a song card carries `section_names` and an `arrangement`, and a `.pmset` numbered its own sections;
that field held a SET's section id, and sets were retired in 1.50, which is what made it free. **The section
goes in the file NAME as well as the file**, because the Deluge's own file list is where he picks a pattern,
and nothing there opens a `.pmpat` to say which of four drum patterns is the break. 1.52-1.59's variations
(a new pattern with `from` pointing at a parent) are retired; files that carry a `from` still read.

**A pattern is KEPT or DELETED after he has tried it** (1.53, Nigel, 12 Dec 2026: *save it to the deluge,
try it out, then either keep it or delete it*, and *give feedback such as: too busy, not enough percussion*;
he judges it on the instrument, not here — *No not listen in the app, i would first copy it to the deluge to
audition*). `db.verdict` / `set_verdict` holds "kept" or "gone" with his own words, keyed by pattern ID like
`meta`; `library.write_song_feedback` copies it into `Patterns\Songs\<song>\feedback.json` and
`load_song_verdicts` reads it back at every scan.
**1.51 and 1.52 told Claude to read that file and nothing wrote one** — `write_feedback` only ever wrote a
genre-and-part folder and the window's `_write_feedback` returned early for any source but "claude", so the
request pointed at a file that never existed. That is what 1.53 is.
**The file is the copy that counts**, as tags.json is in Samples: a gone pattern's entry is the ONLY record
of it, because the file itself is in the library's trash which every scanner skips. So `gone` is **merged**
from what the file already holds rather than rebuilt from the live patterns — otherwise the first write on a
second PC, or after a lost database, would erase every reason he has ever given.
**The record is written BEFORE the file moves**, the same ordering `migrations._syntakt_sound_lines` keeps,
which is what `write_song_feedback`'s **`going`** is for: at that moment the file is still on the disk and
would read as live, and the entry has to land under `gone` straight away because that is the line the next
request reads.
**The write never drops a gone verdict, even for a pattern whose file is right there.** A caller that forgot
`going` would otherwise destroy the one record of why a pattern went, silently. Fail-safe costs a duplicated
line for one write. **Clearing a stale verdict belongs to the SCAN**, because only there is the disk the
truth — a pattern whose file is present has not been thrown away — and that is what makes **Undo need no
code of its own**: the file comes back, the scan sees it, the verdict goes. During a delete the file is also
present, which is why the write must not make that judgement.
**Every delete path leaves a record**, not just the inspector's button: `_delete_patterns` files whatever is
in Your notes for any song pattern it takes, so the right-click route cannot lose the reason, and puts the
verdict back if the confirmation is called off.
**"Waiting on a verdict" is a song pattern that is ON the Deluge and unjudged** (`search` states `waiting`
and `kept`). Being on the card is what makes a verdict due, because that is his workflow; one he has not
sent yet is not waiting on him, and `notondeluge` already finds those. The library's own patterns are never
waiting — they are not auditioned and thrown away, they are the library.
**The request names them inline as well as pointing at the file** (`request.verdict_lines`): "read the
feedback.json" is a step that can be done loosely, a line in the request itself cannot be missed.

**A song's NAME is read-only, and renaming it moves four sets of folders** (1.54, Nigel, 12 Dec 2026: *the
song name in the app should be read only with an edit button. When I change the name, a confirmation should
be shown because it will rename all references to that id/song in the app and on the deluge*).
`sm/songrename.py` is `sm/regenre.py`'s sibling and the split is the point: **regenre moves the ID, which is
in the file NAMES; songrename moves the NAME, which is in the folder names.** A rename touches the song's
folder, every library's song-copy folder, one card field — and nothing inside the folder, because those files
are named after the ID.
**"And on the deluge" was not a slip.** `send.target_path` puts a song's pattern in
`PATTERNS/RHYTHMIC/KIT/<the song's whole label>/`, not under its bare ID, so a rename that stops at Drive
leaves the instrument showing the song under its old name and the next send fills a second folder beside it.
**Change genre had this bug from 1.15 to 1.53** — it moved the ID everywhere on Drive and never touched the
card at all.
`sm/patterns/songmove.py` is the card half, in Patterns because the card is theirs. It builds **`send.Plan`
rename lines and nothing else**, so the journal, History and Undo all work on it unchanged and the card does
not gain a fourth thing that writes to it. **The old folder is left behind, empty**: neither `CardTarget` nor
`UsbTarget` can remove a directory, and adding that so a rename could tidy up after itself would be the one
operation on the card that destroys rather than moves.
**The Deluge goes FIRST, and its read is what makes this refuse when the instrument isn't there** (Nigel's
choice: refuse until the Deluge is connected). Nothing on Drive is touched until the card has been read and
moved, because the common failure is that it is unplugged and then nothing at all has happened. Done the
other way round, that failure would leave the app's own record changed and the instrument naming a song the
library no longer has.
**The SONG file moves too, since 1.65** (Nigel, 17 Dec 2026: *The song is not being renamed on the deluge*).
1.54 moved a song's PATTERNS on the card and left `SONGS/ZZ03.XML` alone, so a sketch that became ER01 matched
no card and Read Deluge looked as if it had never seen the song. `songmove.plan_song_files` adds rename lines for
this song's files in SONGS to the same plan (`rename_song_on_card`, Deluge first, as before): the ID at the start
with up to two version letters (`ZZ03A` -> `ER01A`, never `ZZ031`). **Since 1.66 a song file is always
`<ID><letters> <the card's name>.XML`** (`songmove.deluge_song_name`; Nigel: *the file name on the deluge should
contain the song id and as much as the song name as will fit*, with no practical limit: FatFs takes 255, the Deluge
scrolls). Whatever followed the ID before, an old name or a sketch title, is replaced. Targets list SONGS with `song_files()`. **A song file is not a pattern**, so its
line's hash is `send.file_hash` of its bytes and Undo is handed `send.song_entries` beside `read_all`, or it would
report every song file as gone. A name already on the card fails the move and Drive is not touched.
**The catch-up for songs changed before 1.65 runs after every Read Deluge** (`MainWindow._offer_song_file_fixes`
-> `songmove.catch_up` -> Patterns' `fix_song_files`): Studio's history.txt holds every `change genre` (followed
through, ZZ03 -> ER01 -> EI01) and `rename song`, so a file whose ID has no card and whose later ID has one is
offered for a rename — and since 1.66 so is any song file not yet named `<ID> <name>` (`PT02.XML` -> `PT02 Fractal
Dawn.XML`), never onto a name already on the card. It says nothing when nothing is behind, and waits for Patterns' own read to free the Deluge.

**`_save_fields` must never write `d["name"]`** — the same rule as `d["kit"]`, two fields below it in the
same function and for the same reason: the field is filled from somewhere other than typing, so writing it
back on every save is a silent revert waiting for its first chance.
**`_deluge_read` fills the view only when `lib` is not None**: every caller used to be a send or a read
started from a window someone was looking at, and Songs can now ask for a folder to be moved on the card
before Patterns has ever been opened.

**The library's own patterns move into the songs that use them** (1.55, `sm/patterns/tosongs.py` +
`ui/tosongs_ui.py`, Patterns › LIBRARY › right-click). The last step of the move to song-specific
patterns: his nineteen go into song folders or to the library's trash, once.
**Not one of his nine songs plays a library pattern exactly** — checked against every card after the
12 Dec read — so the strongest evidence available is a line he typed, and the plan grades what it has:
`TYPED` (the song's card carries that ID) beats `NEAR` (a clip matched it above `deluge.NEAR` without
being it), and the plan NAMES which, because they are not the same claim.
**`not_in_song` still counts as TYPED**: that flag means the song does not PLAY the pattern, which is a
fact about the clips, not a retraction of the link he made. On his library that is the whole of WEDR001's
case for going to WE01.
**A moved pattern becomes a song's own** through `library.make_song_copy` — renamed `IB01 DR`, with `from`
keeping the library ID — and **the copies are made before anything is removed**, so a failure part-way
leaves the library whole with a few extra song copies rather than patterns in neither place.
**Nothing is removed by that module**: `run` takes a `delete` callable and `tests/test_library_to_songs.py`
reads the source for `os.remove` and friends, so `sm/deletion.py` stays the one way out of a library and
Undo the one way back. The plan dialog is the confirmation — it names every pattern, where it goes and why
— so `delete_dialog`'s second confirmation is skipped, because it would come AFTER the copies were made
and has no answer for being refused there.
**The card is deliberately not rewritten.** A moved pattern's file is still on the Deluge under its old
name in its genre folder; `stale_on_card` says which and the dialog says how many, and sending the moved
ones again is what puts them right. A bulk move on Drive and a bulk move on the instrument in one
operation would make the two failures hard to tell apart.
**A pattern whose genre code this install does not know never reaches `lib.claude`** — the scan files it as
a `problem` — so it is invisible to this plan. True of three of the four fixtures before the test gave its
Studio his genres, which is why that test builds them.

**Changes made on the Deluge cycle back into the pattern** (1.56, `sm/patterns/takeback.py` +
`ui/takeback_ui.py`; Nigel, 12 Dec 2026: *Patterns will be developed and cycled, and at some point will be
modified on the deluge. The changes should cycle back into the original pattern... There needs to be a way
to keep them in sync*). Read Deluge already worked out that a clip is 93% of its own pattern and then did
nothing with it; this is the other direction.
**The change lives in the CLIP, not in a file on the card** (his choice), so the source is the song's own
XML — the dated copy `deluge.keep_copy` keeps in `Songs\<song>\Deluge\` — which means the offer can be
made any time after a read, not only in the instant one finishes.
**The old version is archived and the ID is kept** (his choice): `IM02 DR` stays `IM02 DR`, gains a
revision, and what it played goes to the song folder's `Archive`, the same folder `library.retire_copy`
uses and `deluge.match()` reads old revisions out of. **A revision replaces the content, never the
identity** — ID, name, part, section, song, `from`, key, tempo and style all survive, because the song's
card points at them.
**The rows are translated back, and the standard is MEASURED rather than assumed.** A send may write the
pattern translated (`DEFAULT_SENDS` was MPC until 1.57, and every song before 1.58 is DRUMS-2), so a clip
loaded from that file comes back in that standard's rows — MPC's kick is row 1 where DRUMS-3 has it on row 0 — taking it in as though the rows were the pattern's
own would move every voice in his library, silently, and the result would still look like a pattern.
`model.standard_of` tries the pattern translated into each standard and takes the best fit;
`model.rows_back` inverts it; a clip whose standard cannot be established is refused.
**`rows_back` cannot be one-to-one**: two voices may share one place (MPC's one perc note takes three
voices), so a shared row comes back as the first voice in `VOICE_ORDER` — the rule `row_names` already uses —
and a row with no voice is named rather than guessed at.
**`model.notes_to_dict` is shared** by `pattern_to_dict` and by the take-back, which rewrites only a
file's notes and leaves everything else as it was, so the two encodings cannot drift apart.
**One clip answers for one pattern and the other way round**, taken best score first, or a song with two
similar drum patterns would have both take back the same clip and the second would lose what it had.
**`FLOOR` 0.5 is what is worth showing and `SURE` 0.85 is what is ticked**: below SURE it is a different
pattern rather than a changed one, so pressing Do it without reading does the safe thing. `closeness` is
shared-over-union, so one moved note in an eight-note pattern scores 0.78 while one in his real 85-note
IM02 scores 0.93 — **a test fixture that is too small makes a tweak look like a different pattern**.
**It says nothing when nothing has changed**, which is what makes it safe to run after every read.
`tests/test_takeback.py` proves it end to end on `tests/data/real_pt01.XML`, his own song file.

**A card's pattern lines are written by a READ, so something that changes a pattern has to ask for them
again** (1.56.1, `deluge.rematch` + `MainWindow.rematch_songs`). 1.56 could rewrite a pattern to be
exactly what the Deluge plays and leave the card saying "closest to IM02 DR (93%)" — the one place Nigel
would look to see the two in sync, still reporting a drift that was gone (*when i take them in, nothing
changes on the song card*). Read Deluge was the only thing that had ever asked which pattern a clip is.
**It needs no device**: `keep_copy` keeps a dated copy of every song file read, which is where the
take-back read its clips from too, so the clips are already on the PC — and `deluge.newest_kept` is the
one finder for them, which `takeback.song_xml` now goes through, because the two must read the SAME file
or the clip numbers mean different things. **The patterns are re-read first**, once, before any card is
looked at: `Studio.pattern_hashes` is cached, so a re-match that skipped that step would match against
the library as it was before the change and move nothing — the same bug one step along, and
`tests/test_rematch.py` holds that trap as a test. **A song with no kept copy is left alone rather than
blanked**, and so is one whose kept file will not parse: never having read a song is not the same as a
song with no clips.

**`ZZ` is the sketch genre** (1.51, `genres.SKETCH`, `is_sketch`): a song that does not know what it is yet.
It is a genre like any other **so that every ID rule, every folder rule and `sm/regenre.py`'s rename work on
it unchanged** — turning `ZZ01` into `PT04` later is the rename that already exists, not a second mechanism.
`Studio._add_sketch_genre` adds it to an existing `genres.json` once, through `save_genres` — the one path
that checks the list against the codes IDs already use and does not lose the race with Settings › Genres…
(the `ui.json` trap). It is added **unused**, so Nigel can still rename it; a genre locks once an ID uses it.
It is **last** in `DEFAULT_SUBS`, because the genre picker shows the list in its own order and a placeholder
must never be the default.

**Kit IDs** — sub-genre code + synth code + three digits (`PGDL001`), written into the kit's own kit.json the
first time it is seen and merged into `Kits\_Studio Manager\ids.json` so another PC agrees. **DL is the only
code handed out since 1.26**; SY stays in the table so an existing `PCSY001` still reads as an ID and its
number is never given to anything else.

**A song card** keeps its genre and sub-genre as its own fields (`Song.genre_family` / `.subgenre`), but **its
ID is the truth**. **A card's kit is an MPC kit's ID** since 1.47 (Nigel, 12 Dec 2026: *it should use the term
MPC kit instead of deluge kit because now it is mpc*), in its own `kit` field; `Song.kit` / `set_kit`. It was a
Deluge kit's ID from 1.26. **Since 1.48 it is not chosen at all**: 1.47 offered the flat MPC library narrowed
by the song's sub-genre through the ID, and the instrument turned out to be the better answer, because a
project embeds the kit it actually plays. The field is a read-only label filled by Read MPC, and
`_kits_for_song` is gone. The old `syntakt` block is left in the file, untouched and unread.

**Song copies** — one workflow in every section: right-click › Make a song copy… (`sm/ui/song_copy.py`). Each
copy remembers where it came from in a `from` field.

| Section | Where a copy goes |
|---|---|
| Patterns | `Patterns\Songs\<song>\PG04 DR.pmpat` |
| Patches | `<Synth>\Songs\<song>\PG04A.syx` — a source of type "songs" to the scanner, outside the rebuild |
| Samples | `Samples\Songs\<song>\PG04 KK.wav` + copies.json, never scanned into the library |
| Kits | `Kits\<Synth>\Songs\<song>\` |

A song copy of a whole song copies all of them (`Studio.make_song_copy`, `sm/songcopies.py`).

**AI is a source in every library** — `Patches\<Synth>\Sources\AI\<AI>`, `Samples\AI\<AI>`,
`Patterns\AI\<AI>` and `Songs\AI\<AI>` (`Studio.ai_songs`). Sources are still never edited in place;
`layout.ADDED_TO` names the only two the app itself adds to (user, ai). The mark is `models.is_ai`, and
`source:ai` / `source:claude` work in search.

**Guessing a type or a part**: the name first, then folders and tags, then length or the Deluge's own kind.

**Song sounds on the synths** — Nigel saves them himself, named by ID: `PG04`, or `PG04A`, `PG04B` … when a
song has more than one on a synth. Patches reads them like any patch; a card's sound line points at one by
patch ID (`origin`) and keeps its sound `hash`, and its name and slot come from the Patches index
(`studio.name_of` / `slot_of` — the first slot it was last seen in). `Studio.follow_ids` moves a line to the
new ID when Set type changes it. Lines from 0.1–0.2 may still hold slot/hash/written; they are ignored.

**A card's sample lines follow their IDs the same way** — a sample's ID changes when its type does, so each
line keeps the sample's `audio` identity and `Studio.follow_sample_ids` (run from `read_libraries`, so it
happens on the way back into Songs) moves it to the new ID. A line from before 1.19.2 has no identity, so it
is placed by `Studio._stem`: the card's copy is named `<ID> <the library file's stem>`, so dropping the ID
leaves the library name to match on. Song copies (`SAMPLES/SONGS/…`) are skipped — their ID is the copy's own
name, and they are never in the library.

**The program a Deluge clip sends to select a slot** (both proven on the hardware):

- Take 5 — user bank U*n* = Sub *n*−1, slot *s* = Pgm *s*−1, Bank NONE.
- Sub 37 — 256 presets in two halves of 128: Sub 0 for 1-01…8-16, Sub 1 for 9-01…16-16, Pgm 0–127 within the
  half.

---

## Facts that constrain changes

Everything here was proven on Nigel's hardware or paid for with a bug. Check this list before changing
anything it touches.

### The Deluge over USB — `sm/usb/link.py`

- It presents **three MIDI port pairs and serves the file commands on port 1 only.**
- Which port a Windows name means is in the `MIDIIN2` / `MIDIOUT3` **prefix and nowhere else**. The trailing
  number is Windows' own count of the names it has used: Nigel's port 1 is `Deluge 3` in and `Deluge 4` out —
  two different numbers — and his port 2 is `MIDIIN2 (Deluge) 4` and `MIDIOUT2 (Deluge) 5`. Reading that
  trailing number as the port is what chose the dead port in 1.18.1. `_deluge_port()`.
- **A ping is never proof.** `connect()` asks for the card's root folder before keeping a port, and remembers
  the pair in `_LAST_GOOD` only once it has served a file. Ports 2 and 3 answer a ping and nothing else.
- **An echo is never a reply.** `request()` ignores a message identical to the one just sent, so a port that
  loops SysEx round is not read as an answer.
- A `FileNotFoundError` from the root-folder check means there is no card, not a bad port, so the port is kept.
- Reads ask for `BIG_BLOCK` (4,096) and drop to `BLOCK` (512) for the rest of the session the first time the
  firmware objects. Every block is a round trip.
- **Any test of port choice must use the real port names from Nigel's PC, enumeration numbers and all.** The
  1.18.1 test used tidy names without them, which is exactly why it passed on broken code.

### One lock for the whole Windows MIDI stack — `sm/usb/driver.py`

Windows serialises **opening** a MIDI port against **I/O on any port** — the whole stack sits behind one
driver — and python-rtmidi's `send_message` does not release the GIL, so a stalled send stops every Python
thread in the app, the log included.

- Opening, closing, sending and enumerating all take `driver.PORTS`, in `sm/usb/link.py` (MidiTransport) **and**
  `sm/patches/midi/hub.py` (Device, list_ports). Any new port goes behind it too, which
  `tests/test_driver_lock.py` checks by reading the source.
- `winmm_in._work` deliberately does **not** take it: the driver needs those input buffers back to finish an
  open, so making it queue behind an open is the same deadlock reversed.
- Lock order is always the object's own lock first, then `PORTS`.
- `MainWindow.take_device` / `give_device` is a different thing and is not sufficient on its own: it stops two
  sections using the *same* device, and the Deluge, the Take 5 and the Sub 37 are different devices on one
  Windows MIDI stack.

### Finding out why the app has stopped — `sm/stuck.py`

`Watchdog` watches a piece of work and is beaten by the thread doing it. `UiPulse` watches the window from
outside, because a frozen window with a healthy worker beats the Watchdog happily. **Both are Python and so
are useless when the interpreter itself is stuck**, which is the case that took six releases to see — so
`UiPulse` also drives `faulthandler`, whose timer is a C thread and writes every thread's stack to
`logs/frozen.txt` without needing the GIL. **Keep it armed.** That file is what finally found the bug.

### The Deluge's song files — `sm/deluge.py`

`<instrumentClip midiChannel="15">` counts from 0, so 15 is channel 16. `midiBank` / `midiSub` / `midiPGM` are
left out or set to 128 when NONE. Checked against Nigel's PT01 (`tests/data/real_pt01.XML`). Songs writes one
thing there: names, by Sync (1.71).

### Pattern files

The `format` strings inside every `.pmset` and `.pmpat` — `"pattern-manager-set"`,
`"pattern-manager-pattern"` — are the **file's** name for itself, not the app's, and they are in every pattern
Nigel owns. **Changing them would make the app reject his whole library.** They stay whatever the app is
called.

### The Syntakt — removed in 1.26 and 1.46

Nigel, 3 Dec 2026: *Remove the syntakt kits functionality and data from app completely. Because you
can't hear, they are not turning out as expected.* A Syntakt kit was built by choosing machines and
parameter values from a table swept at the bench, and nothing in that loop could judge the result as a
sound. Gone with it: `recipe.py`, `syntaktkits.py`, `demo.py`, `ui/grab.py`, `sm/data/kits`, the slot and
bank scheme, every Elektron SysEx path, and the Syntakt Kits standard. **The bench facts behind it are
not lost** — they are written up in the spec (section 18 of v1.25 and earlier) and in HISTORY.md, which
is where to look before anyone considers doing this again.

**1.46 took out the rest of it** (Nigel, 10 Dec 2026: *I have finally landed on the only drum machine I'm
going to use - the MPC*): the Elektron protocol and +Drive sample transfer, TARGETS › SYNTAKT, the patch
driver, bank-H slot writes, the audition scratch slot, the sample list's Syntakt column, the device sharing
and the SysEx bench captures — with the TR-8S removed in the same release.

**His files on Drive are untouched**, by his instruction: `Studio\Patches\Syntakt\`,
`Samples\Factory\Syntakt\` and the backups are all still there, and `Factory\Syntakt`'s samples are still
scanned, because whether a folder is read comes from `SOURCE_TYPES` and not from a list of device names.
`layout.make_library` no longer *creates* those folders for a new library — an empty folder is a promise.

**Three recognition points stay for ever**, the same rule as `marker.OLD` and `trash.OLD`: the
`studio-manager-syntakt-kit` format string, `ids.SYNTH_CODE["syntakt"] = "SY"` (so an existing `PCSY001`
still reads as an ID and its number is never handed out again) and `SYNTH_DIR`/`SYNTH_LABEL` in Kits (so a
path out of a Syntakt folder resolves to a readable label). Removing recognition is how a stray file gets
misread. `patchlinks.SAMPLE_CACHES` keeps `syntakt-cache` for the same reason.

**Two bench captures keep their names**: `tests/data/kits/Syntakt.XML` and
`tests/patterns/data/bench/Test Syntakt.XML` are captures of what **his Deluge** wrote, with nothing Elektron
in them. The first is one of the five files the kit reader was proven against and the only one with fourteen
MIDI rows — also the only place two rows sending the same note is exercised. Renaming a bench capture would
stop it being one.

**Two migrations do the clean-up, and both keep a record.** `migrations._syntakt_sound_lines` strips the
Syntakt's sound lines from every song card (he chose stripped over left-in-place) and writes what it removed
to `Songs\_Studio Manager\syntakt-sounds-removed.json` **before** any card is saved, keyed by song ID — a
card is the only record of which sound a song used on which synth. It does not touch the old `syntakt` KIT
block, which stays unread as it has since 1.26. `DB._drop_syntakt` takes the rows out of the patch database,
replacing 0.7.1's `_migrate_identity`; it is safe because that database is derived from the files staying on
Drive. **The journal is not touched** (a record is not edited because an instrument left) and neither is
`pid_last`, so a Syntakt patch ID can never come to mean a Take 5 sound.

### The arrangement and Sync (1.70, spec 34)

**What is on the Deluge is the truth and always wins** (Nigel, 19 Dec 2026), so nothing here asks which side to keep.
**Arranging stays on the Deluge**: no code may move, add or delete one of his clips or blocks, and the grid has no
drag. `test_the_grid_has_no_way_to_change_the_song` reads the source for it.

- **`sm/instruments/deluge/arranger.py`** `read(data)`: `clipInstances` is 24 hex digits a block - start tick, length,
  clip number from 0 in `<sessionClips>`, bit 31 for `<arrangementOnlyTracks>`. A bar is `96 << inputTickMagnitude`.
  **The file lists tracks from the bottom row up**, so they are reversed to match the Deluge's screen. A clip's
  identity is a hash of its notes and length, never its number, which moves whenever the song is saved. `at` gives
  the same clips by `clips_in_song`'s index, so a matched pattern can name its section.
- **`sm/grid.py`** owns `card.d["grid"]`; `arrangement` and `section_names` are written from it (`_in_step`) for the
  sounds' "plays in". A column is cut at a gap (no track plays: a transition to fill), at a clip named
  `Transition …`, and where two or more tracks change together. One track changing alone is a tick he can Split at.
  **Splits and joins are stored as WHAT changes, not at which bar** (`_sig`), so they survive the song moving.
- **Names follow a section by its clips and order** (`_follow`, best whole alignment, not first fit - two Verses play
  the same clips). **Three-way, with the Deluge winning**: `seen` is the name the Deluge gave at the last read; only
  when the Deluge's name has CHANGED since then does it replace the card's. A clip used twice carries its first
  section's name, so only clips new to a column speak for it, and only a word in `model.SECTIONS` or a name two
  clips share: one clip called "Acid" is the name of a sound.
- **Transitions are numbered in playing order** whatever their clips are called, and their clips are not patterns:
  `SongClip.transition` keeps them out of the card's Patterns list and out of the take-back.
- **Sync** (`MainWindow.sync_song` / `_synced`) reads one song with `deluge.read_song`, never from the cache: over USB
  the Deluge gives no date, so a song saved again at the same size would look unchanged. The toolbar's Read Deluge
  stays, for every song at once. Transitions are the next one (1.72 went to the Mercury X).
- **Sync writes names** (1.71, `sm/instruments/deluge/names.py`): `clipName` on clips, `presetName` on MIDI tracks, the
  start tag patched in place. `check` parses both versions and refuses unless names are the ONLY difference. The
  firmware writes names with **no escaping**, so `clean` keeps to plain ASCII without `< > " &`. **A kit or synth
  track is never renamed** (the Deluge finds it by name); two clips of one track never share a name.
  Order: read -> `grid.apply` (the Deluge wins) -> `grid.to_write` -> `names.build` -> `deluge.write_song`, which goes
  through Patterns' `send.apply` and refuses (`SongMoved`, read again once) unless the file is still the one read.
- **Only an empty clip name, or the section's old name, is written over** (`seen`); "Acid" is his. Clips that play in an
  earlier section too carry that one's name, so such a section's name stays on the card (`only_here`).
- **A stale save is not a rename** (`grid._not_an_old_save`): `grid["wrote"]` keeps every name before and after each
  write until a read shows the song was loaded since. ALL the written names back at once = the copy in the Deluge's
  memory was saved; the card keeps its names and writes them again. With only one name written the two can't be told
  apart, and it is taken for a stale save.
- **Undo** (beside Sync, or Patterns › History) puts the file back; `grid["held"]` stops the same names being written
  straight back until he changes them.
- **The card's Patterns list is `sm/cliplist.py`** (1.70.1), and the sheet prints the same rows: a line per clip, under
  its grid name, found through `clip["play"]` (track/clip, written by `_apply_patterns`). A clip no pattern matches is
  **"Made on the Deluge"**, never "not in the library", and **stays only in the song** (his choice: no Save to library).
  Below `SURE` a library pattern it resembles is only a tooltip; one of the song's own is "changed on the Deluge".
  `request_for` must wait for Patterns' background scan: with `lib` None the dialog mints a LIBRARY ID.
- Transitions are **gold**, in the app and on the sheet.
- `tests/data/er01` holds his real song three ways: without gaps, with them, and with the transitions filled.

### What Read Deluge takes from the song file (1.47, and the key in 1.48)

Three things the card used to be told by hand now come off the instrument, all asked for on 12 Dec 2026.

**The key and scale** (1.48, `deluge.key_of`). Neither attribute is a name. **`rootNote` is a MIDI NOTE
NUMBER**, not a pitch class - his PT01 holds 66, which is F#4 - so the key is `rootNote % 12`, and the
octave it happened to be typed in is not part of a key. **The scale is a list of intervals**,
`<modeNotes><modeNote>` text values from the root; PT01's are `[0, 2, 3, 5, 7, 8, 10]`, an exact match for
`minor` in `patterns.model.SCALES`. So the Deluge says PT01 is **F# minor**.

**The match is exact, never nearest.** The Deluge lets any note of the scale be switched off, so a seven-note
set one note away from minor is a scale the app has no name for - and `studio.misfits` compares the card's
scale against each pattern's BY NAME, so calling it minor would judge every pattern against a scale the song
is not in. An unnamed set takes the root, leaves the card's scale alone and says what it read. Worth knowing
before writing a test for this: **eight of the twelve one-note moves off minor land on another scale in the
table** - two drafts of that test "failed" by correctly reading dorian and then harmonic-minor - so
`tests/test_song_from_mpc.py` computes an unnamed set rather than guessing one.

**The tempo — and the Deluge does not store a BPM.** It stores how long a timer tick lasts, in audio samples
at 44,100 Hz: `timePerTimerTick` is the whole part, `timerTickFraction` the fraction scaled by 2^32, and
`inputTickMagnitude` says a beat is `24 << magnitude` ticks. `deluge.bpm_of`:

    BPM = 60 x 44,100 / (samples per tick x 24 x 2^magnitude)

**`timerTickFraction` is UNSIGNED**, and that is the part that had to be proven rather than assumed. His PT01
holds 192 / -1096267876 / 2. Read unsigned it gives **exactly 143.0000**; read as a signed negative it gives
143.7458, which is not a tempo anybody sets. An exact integer to ten significant figures is the evidence.
Nigel said PT01 shows 145, so he has nudged it since that capture of 28 Nov - the formula is right, the file
is older. A reading of 0 means the file did not say, and the card keeps what it had rather than being blanked;
**the Deluge otherwise wins** (his choice), so the sheet always says what actually plays. `song.tidy_bpm` is
the one rule for the shape stored, used by the card's own field too: 143 stays whole, 143.75 keeps its
decimals, because "143.0 BPM" on a sheet reads like a measurement.

**The patterns, matched by content.** A clip carries its notes inline and **nothing else** - no name, no
reference to the pattern file it was loaded from; every `clipName` in PT01 is empty. So `model.clips_in_song`
reads each clip as a Pattern and `deluge._apply_patterns` hashes it against `Studio.pattern_hashes`. Three
facts about a clip, all checked on PT01 and none of them true of a saved pattern file:

- **`length`, not `screenWidth`**, is how long it is (1536 = four bars).
- **A kit clip is known by `instrumentPresetFolder="KITS"`**, not by `scaleType`, which clips do not carry at
  all. Reading `scaleType` would call every kit clip melodic and hash it on `yNote`.
- **Kit rows are numbered by `drumIndex`**, where a file uses `yDisplay`. Read by `yDisplay` his two clips
  collapse from eleven and seven rows onto row 0 - a flattened fiction matching nothing in the library.

The card then says **three things, and all three can be true at once**: a clip that matched the library, a
clip that matched nothing (listed, not hidden - Nigel's choice; a clip edited on the Deluge matches nothing,
and hiding it would make the card claim the song has fewer parts than it has), and a pattern on the card that
the song does not play (`not_in_song`, kept rather than dropped - Read Deluge is not a reason to throw away
what he typed). Clips are numbered **among the ones with notes**, because four of PT01's seven are empty and
a card saying "Clip 4" with no 1-3 would point at nothing he can see. `Studio.pattern_hashes` is built **on
demand and cached**, never in `read_patterns`, which runs on every rescan - it opens and hashes every .pmpat
and only this needs it.

**Matching a clip to a library pattern is NOT the content hash (1.48.1).** 1.47 hashed the full tuple and
reported his entire drum library as "not in the library" (12 Dec 2026: *the pattern matching for drum
patterns is poor*). The reason is **TRIG**: every drum pattern he owned carried 16 notes on DRUMS-2's row 15,
which triggered the Syntakt, and his Deluge clips have not carried that row since the Syntakt went in 1.26
and 1.46. Sixteen notes of difference, in a row that plays nothing, missed every pattern. With TRIG set
aside both of his PT01 clips are their patterns **exactly, in every field**.

`model.without_triggers` drops the trigger-row NOTES and **never the row**: DRUMS-2 kept `trig` last (row
15) until 1.50 but DRUMS-1 has it at row 8 of 13, so removing the row would shift every voice above it and
match nothing at all. **1.50 settled this at the source** — TRIG has no row in DRUMS-2 and the migration
took the notes out of the library, so a pattern now matches a clip exactly with nothing set aside. The
machinery stays for the files that still carry them: Archive revisions, anything sent to the card before
1.50, a pattern restored from a library's trash, a second PC that has not migrated. That is what
`standards.WAS_TRIGGER_ROW` is for, and **removing it would silently undo this fix**.
`model.song_hashes` is `all_translated_hashes` plus the same again trigger-free, and
`deluge.match_clip` tries three steps - the hash, then the same note POSITIONS (a safety net for velocity
edited on the instrument, said on the card as "same notes"), then the nearest pattern above `NEAR` = 0.5,
which the card shows as "closest to PCDR002 Velvet Drop (84%)" instead of a bare "not in the library".

**`content_hash` is untouched and must stay that way.** It answers a different question - *is this card file
the one we wrote?* - the send history is full of its values, and a standard changing shape under it already
cost a release (1.33.4). Song matching is a second index, not a loosening of the first.

**Two process notes from getting this wrong.** The first diagnosis claimed the Deluge also gave back
different velocities and probabilities; it does not, and that measurement had compared a clip against the
wrong pattern (the third DRUM pattern rather than the set's third). And a test fixture that built patterns
from a `.pmset` by hand kept the iteration code as the string `'2,4/4'` where the Deluge stores `1034`,
which read as a mismatch that was not there - so `tests/test_clip_matching.py` goes through `model.to_tuple`,
the app's own converter. **A fixture that does not use the real converter is testing the converter it
replaced**, the same shape as 1.42's fake program files.

**`model._notes_in` raises `PatternFileError` on a row that is the right length but not hex.** It raised
`ValueError` straight out of `int()` until 1.47, which was harmless while it only read pattern files whose
caller caught everything; on the Read Deluge path one bad row in one clip would have taken down the whole
song's read.

### What Read MPC takes from the project (1.48) — `sm/mpcsong.py`

Nigel, 12 Dec 2026: *There will be an MPC song whose first few characters will match a song name ... The MPC
kit should not be a drop-down but a read-only id and name from the actual kit in the MPC project ... If the
MPC uses an instrument, get that and the preset. If the MPC uses a sample, get that as well.*

This is the MPC's half of what `sm/deluge.py` does for the Deluge. **Reads only**, and `mpcprojects.places()`
is the list it reads from - the MPC's own drive, which the app must never write to. Proven on **all twelve of
his projects, 12 Dec 2026** (five are captured in `tests/data/mpcprojects`). Every one of these contradicts
something it would have been reasonable to assume:

- **Where projects live is TWO layouts, and only one was looked at until 1.48.1.** The internal drive has
  Akai's fixed `MPC Documents\Projects`, but an SD card has no required layout and the MPC writes where it
  is pointed: his twelve are at `E:\Projects`, the card root, while `F:\MPC Documents\Projects` exists and
  is EMPTY. Looking only under `MPC Documents` found the empty one, read zero projects and said so in a
  status line nobody would read as a fault - which is the whole of *Read MPC is not working* (12 Dec 2026).
  `PROJECTS_AT` is now both, **every** candidate that exists is returned (an empty place is still a place
  that was looked in, which is what tells "no projects" from "nowhere to look"), and `_mpc_read` names the
  folders it searched when it finds none. **Check MPC projects (1.41) had the same bug**, silently, since
  his projects moved off `F:`.
- **A project is matched by the song ID its FILE NAME starts with** (`song.id_in`). The project's own
  `data["key"]` is `"C Major"` in all twelve - he never sets it - and `masterTempoEnabled` is false in nine,
  so **the project's key and tempo are not evidence** and are deliberately not read. The Deluge supplies both.
- **One song can have TWO projects.** `IM02 Electric Choir` and `IM02 Glass Choir` are both IM02, so
  `for_song` is a choice and not a lookup: the **newest by file date** wins, and the others are named on the
  card (`passed_over`), or a stale project would quietly supply a kit.
- **"Only one kit" needs the empty one skipped.** `HT01` embeds two drum programs: `Drum 001`, which the MPC
  puts in every new project and which holds no samples, and the real kit. **The kit is the drum program that
  HAS samples.**
- **A project need not have a kit at all.** `TR01 HIGH CIRRUS` has none - its `Drums` track is `type 4`
  (MIDI), because that song's drums were an external machine. Ordinary, not a failed read. A read that finds
  no kit **leaves the card's existing kit alone**: Read MPC is not a reason to throw away what was there.
- **Program types**: 0 drum, 1 keygroup, 3 plugin, 4 MIDI; **7, 8 and 9 are returns, submixes and outputs**.
  Every one of a project's 28 mixer tracks carries a `padNoteMap`, so the TYPE is the filter - the same trap
  `mpcprojects` records.
- **An instrument is a plugin and the preset sits beside it**: `plugin.plugin.description.name` (Jura,
  TubeSynth, Mellotron), `plugin.plugin.presetName`, and **`presetEdited`**, which is carried because a
  preset name on a sheet is a WRONG answer once the sound has moved off it, not a rounded one. The TRACK's
  name is his own word for the part (`Keys`, `Pluck`, `Lead`), so both are kept.
- **Samples carry bare file names** - no separator anywhere, as the 10 Dec sample bench test found - with
  `metadata` holding tempo, rootNote and key.

**The embedded kit's name is a COPY and may predate the rename**, so resolving it is its own problem, solved
by `mpcrecord.by_program_name`. All three shapes are in his projects: `TPMP019 Glory D#m 126` carries its ID,
`Kit-SFM 727 Natural 118` is Akai's name from before the 1.37 rename (resolved through the record's
`original`), and `Techno-Kit-1` is a kit he built himself that is in no pack and has no ID - which keeps its
name and is shown as it is. **The MPC's `-N` collision suffix is stripped only when the name carries a kit
ID**: trying the whole name first is NOT enough on its own, because `Techno-Kit-1` is a real name ending the
same way and a record holding `Techno-Kit` would match the stripped form and hand back an unrelated kit. A
test asserted the weaker rule and caught exactly that. The ID itself never needs the strip -
`mpcids.id_in_name` reads it off the prefix either way.

**`looked` is the state the card must not collapse.** "No MPC project for this song" is a claim about the
instrument and is a lie when nothing was plugged in, so `mpcsong.apply(..., looked=False)` writes nothing and
`_mpc_read` writes nothing when `places()` is empty. The card therefore has four kit states, not two: read
and found, read and none, never read here (it shows the stored ID), and never read at all.

**The card's kit field is a read-only label** (1.48), and `_save_fields` must never write `d["kit"]` - or
editing any other field with the MPC unplugged would blank what the last read found. The 1.47 genre-filtered
dropdown and its `_kits_for_song` / `kits_for` / `_kits_fn` plumbing are gone with it. `card.d["kit"]` is
still written by `mpcsong.apply`, so everything that already reads a card's kit ID goes on working.

### The Waldorf Iridium MK2 — there is NO SysEx patch dump

Checked 12 Dec 2026 against **his own copy of the manual** (236 pages, `Studio\Equipment\Waldorf Iridium
MKII`), and independently against Waldorf's published material. Write this down so nobody designs a driver
against a protocol that does not exist:

- **The only mention of SysEx in the whole manual** is a list of which **MIDI 2.0 UMP message types** the
  instrument carries (1 MIDI 1UP, 2 System, **3 SysEx**, 4 Channel Voice, 15 Streaming). That is a transport
  capability, not a sound-dump protocol.
- **The Computer USB port is MIDI only**, in the manual's own words: *The Computer USB connection of Iridium
  MK2 allows transmitting and receiving of MIDI data.* The PC never sees the instrument's Flash. There is no
  mass-storage or disk mode to enter. The **other** USB port is a HOST port: the Iridium reads storage you
  plug into IT.
- Waldorf's manufacturer ID is `0x3E`, but **no model ID is published for the Iridium or the Quantum**, so an
  Iridium SysEx message cannot be constructed even in principle. **Do not sweep for one** - this is the Sub 37
  lesson, and here there is not even a known-safe opcode to vary.
- **Patches are files.** The documented route is `Load > Actions > Export` to a USB stick or MicroSD card,
  which also writes the patch's samples to a `samples` sub-directory; Import reads them back, and Waldorf's
  own backup advice is to use Export. His `Iridium_Factories.zip` on Drive is 1.82 GB, which is an export of
  exactly this kind and is itself evidence that a patch carries sample content.
- The file format is **`.qpat`**, and it is now proven on his own library rather than taken from the
  third-party spec - see the next section.

### The Iridium's patch file — `sm/instruments/iridium/qpat.py` (1.49)

He put his library in `Patches\Iridium\Sources\Factory` on 12 Dec 2026: **1,248 `.qpat` patches**, plus
`.qpre` component presets, `.wtrs` wavetables and `.map` sample maps, which are **deliberately not read** -
they are parts of a patch, not sounds (his choice).

Measured across 32 of his files chosen to span every file size in the library. **The parser accounts for
every byte of all 32**, which is the check that makes the offsets more than a plausible story:

    0    u32   magic 0x0033ECB4 (bytes B4 EC 33 00)
    4    u32   format version. His library holds 6, 8 and 9
    8    char[32]  the patch NAME the instrument shows. ASCII, NUL-padded, no terminator when full
    40   char[32]  author        72  char[32]  bank
    104  4 x char[32]  four attributes ("Pad", "Synth", "Atmo", "Epic")
    232  u16   parameter count         236  16 x (u32 type, u32 offset, u32 length)  resource table
    512  n x 68  f32 value, char[32] name, char[32] hint      then the resource data

**`512 + 68 x count` plus the resource table's extent lands exactly on the end of the file**, or on the
start of the next layer. That arithmetic is the proof the offsets are right, and it holds per file rather
than per version - which is why nothing branches on the version.

**A multi-layer patch is complete patches CONCATENATED, found by looking for the magic again** where the
previous layer ended. The third-party spec puts layer offsets at 428/432/440/444; on his v6/v8/v9 files
those bytes hold junk (25120, 28016 - neither offsets nor modes), because that part was established on v15.
Walking by magic works for every version and cannot disagree with itself. Two of his are two-layer, and a
multi-layer patch is ONE sound (layered or split), so the library gets one patch.

**The five-digit file-name prefix is not in the file**, so it is an import position and not identity; a
patch is identified by the hash of its bytes, as everywhere else in Patches.

**The type comes from the ATTRIBUTES, not the name** (Nigel's choice, 12 Dec 2026), through
`ptypes.guess(..., tags_first=True)` and `ptypes.TAGS_FIRST = {"iridium"}`. Every other synth names a patch
and says nothing else; a `.qpat` states what it is. Two things had to be fixed for this to be an
improvement rather than a regression, and both were found by measuring against his library:

- **Every type the tags name is kept, not the first that matches.** `Roslin Pad` is tagged Granular, FX,
  Pad, Synth, and taking the first match made it FX alone - worse than the name it was meant to beat.
  The result is sorted into `ALL_TYPES` order so one patch is not "FX,Pad" and the next "Pad,FX".
- **`atmos` became `atmos?`** in the Pad rule, because his files say "Atmo" and two of the 32 sampled
  patches typed as Unknown for want of one character. This changes guesses for every synth, which is what
  `RULES_VERSION` 2 is for.

**The author and the bank are NOT tags for this purpose.** They go in `Patch.meta_tags` and are stored with
origin `"meta"`; `update_type_guesses` reads only origin `"file"`. They are worth finding a patch by and say
nothing about what it is, and a bank called "Community Patches" must not be allowed to decide.

**It is not REBUILT** (1.50.1): `layout.REBUILT` excludes it, because a rebuilt `Patches\<Type>` view would put
a second 152 MB of his 1,248 files on Drive while the Patches section already lists them by type without copying
a byte. `layout.SYNTH_ORDER` still holds it. **A table keyed by synth covers EVERY synth in `SYNTH_ORDER`**: 1.49
added the Iridium to five tables but not to `rebuild.EXT`, and the first rebuild after his patches were scanned
took the app down with `KeyError: 'iridium'` — every test passing, because none ran a rebuild over a library that
held one. `tests/patches/test_qpat.py` asserts the coverage. The audition panel has its own line for it: the
fallback says "not a single sound", which is false of an Iridium patch. **1.49-1.66 kept it out of TARGETS too**,
because there was no route; 1.67 made one (next section).

### The Iridium as a target — `sm/instruments/iridium/card.py` (1.67, spec 32)

Nigel, 17 Dec 2026: *the same treatment as the take 5 or sub37*. **There is still no SysEx route**, so patches go
as FILES on a **transfer card** (microSD or a USB stick) and he presses Import or Export on the instrument. The
module reads and writes the card and the library and never talks to the Iridium; `window.py` beside it is the
window side (a mixin on Patches' MainWindow, the Iridium ▾ toolbar menu and the list's right-click). Proven on his
instrument the same day (spec Appendix A, checks 45-50):

- **Import** asks a start slot and offers *overwrite existing entries*; without it a taken slot pushes the patch
  to the next free one. **Several files import in FILE-NAME order**, so every file the app writes is named
  `<five-digit slot>-<name>.qpat` (`slot_file`) and the name order IS the slot order. `placement` models both.
- **Export** writes `export-NNN\<five-digit slot>-<name>.qpat`, **byte for byte what was imported** (hash
  identity holds), and keeps the files' OLD dates — so the factory library's `00001-`…`01248-` prefixes are the
  factory slots (`factory_slots`), and an export's age is its FOLDER's date (`stale_export`).
- The Load page shows the **first layer's** name; a song copy is renamed there and put in bank `Songs`
  (`rename`, which re-parses and compares every other byte, so a wrong offset can only refuse).

**Import ignores the slot numbers in the file names** (bench check 51, 18 Dec 2026): `08000-GAP TEST A` and
`08010-GAP TEST B` imported at 8000 landed in 8000 and **8001**. Import fills slots one after another from its start
slot, so a set with gaps needs one Import per run - which is why there is no whole-backup or all-factory restore
(Nigel chose the Iridium's own factory reset for that).

**The card's layout** (1.68.4, Nigel: *the structure of the iridium card is confusing*): you Import from
**`1 To Iridium`** (`Song presets` = the sync set, `SYNC_DIR`; `Factory presets` = Restore factory presets, `OUTGOING` - named
`Restore a factory preset` in 1.68.4 only, and moved by `tidy`), which only
the app writes, and Export into **`2 From Iridium`** (`All presets` for Get from synth / Back up / Update the slot
list, `Factory presets` for Mark factory presets, `Song presets` for Sync), which only the app reads; the numbers keep
that order on the Iridium's own list, and every instruction names the folder (`show`). `Studio Manager\` holds only
`studio-manager-card.json` (`claim`, only ever asked for, which lays the folders down) and `Trash\` - everything is
moved there, never deleted. A read never walks `1 To Iridium` or `Studio Manager` (`_mine`), and each read's
dialog starts on the newest export in its own folder. `tidy` moved a 1.67-1.68.3 card (his ALL / FACTORY / SONGS,
the old `Studio Manager\7000s` and `To Iridium`, the root `SM_TRASH`) once, the first time `iridium_card` hands it
out, and `follow_moves` keeps the record's `sync_export` on its folder. **Send to Iridium and Imported… went in
1.68.4** (*covered with song sync*): a song preset reaches the Iridium by Sync song presets, a factory one by
Restore factory presets, and `rec["sent"]` is no longer written. A drive without the marker is refused, as on
the MPC.

**The record** is `Patches\_Studio Manager\iridium.json`: `slots` holds only what differs from the factory
layout (a hash, or `null` for a slot known EMPTY), `sync` the last synced set by name, `sent` what is waiting for
Imported…. `on_iridium` = factory slots, then the record over them; `to_db` writes that into `slot_state` with
bank 0 and `place` the plain number, which is what makes the song card, the details panel, search's `onsynth` and
TARGETS › IRIDIUM all work unchanged. Run after every scan and every record change (`iridium_apply`).
`song.slot_text`/`parse_slot` know the Iridium's plain numbers; `program_for` stays None (loaded by hand).
**Factory slots are locked**: Send refuses an overwrite that would land on one.

**Sync song presets** (named Sync 7000s in 1.67; `plan_sync`, `result_set`, `write_set`, `after_sync`): song presets
live in 7000-7999. Three
views, compared BY NAME and decided BY HASH, never by date: the Iridium's export, the library's Iridium song
copies (`app_songs`), and the last sync. A change on one side flows to the other, a change on both waits for his
choice, a name that is not a song's passes through untouched. The set is written whole, packed from 7000 in name
order, for *delete 7000-7999, Import at 7000 with overwrite on*. **It refuses without a NEW export** (unless he
says the range is empty): it deletes the range, and an old export read as "now" would undo every app-side change
since. **Nothing has changed on the Iridium since the last sync** (1.68.3, `last_set`) lets the set the last sync
wrote - still in the card's 7000s folder, and only while it matches the record exactly - stand in for that export,
after he confirms. A copy taken in replaces the app's through `sm/deletion.py`, and `SongLinks.replaced` moves the card's
line to the new sound.

**Change genre renames a song's Iridium presets INSIDE the file** (1.68.1, `regenre._iridium_presets` /
`_rename_iridium_presets`): the Load page and Sync song presets go by the name inside, so ZZ06 → ER01 there too.
The card line takes the new hash with no origin, and `Studio.follow_ids` places a hash-only line once the library
has read the file. **A preset already under an old ID catches up** (1.68.2, `follow_name` / `follow_export` / `behind` / `catch_up`, `IridiumMixin.iridium_catch_up`): history.txt's Change genre lines (`songmove.id_changes`) send a name whose ID has no card to the ID it became, if that has one - offered after Get from synth and before Sync song presets, the old copy to the trash through `sm/deletion.py`; Sync and Get read the export renamed, the slot record never. `app_songs` paths are the scanner's whole path, not relative. **Restore factory presets** (`restore_factory`) writes Waldorf's untouched file named for its own slot, to import
with overwrite on, and drops any hand mark for it.

**It is READ like the other synths since 1.68** — Get from synth, Mark factory presets, Back up, Update the slot
list, all from an **Export of every slot** on the card (`exports`, `read_folder`; `window.ReadDialog`, on
`sm/ui/jobs.py` with a progress bar). A read sets the record to EXACTLY the export (`set_whole`): a slot missing
from it is empty, which is what makes the app's count the instrument's. **Mark factory presets** (`set_factory`)
makes `rec["factory"]` the factory layout — `factory_slots(db, rec)` reads it before the file-name prefixes —
copies every preset with no Sources › Factory copy into Sources › Factory (that copy is what FACTORY_SQL marks F),
and **forgets the last sync**, because a factory reset empties 7000-7999 and a remembered sync would drop every
song preset as "gone on the Iridium". **Back up** copies the export folder into `Iridium\Backups\Iridium <date>`,
which the scanner never reads. The card tidies itself: Imported… clears To Iridium, and Send asks when old files
are still there.

**USB** (`sm/instruments/iridium/midici.py`): MIDI-CI Discovery, PE Capabilities, then Get ChannelList, and its
`programTitle` is the loaded patch's name. **Only universal SysEx (F0 7E 7F 0D …) is built there**, never
Waldorf's 3E; `tests/patches/test_qpat.py` reads the source for it, and that no driver module exists. Its port goes
through `hub.Device`, so behind `driver.PORTS`. Needs [Global] › MIDI USB In AND Out On; answered in MIDI 2.0 mode.

### The Sub 37 — `sm/patches/library/sub37*.py`

164 saved parameters with Moog's own names, in 745 data bytes: 73 three-byte groups, and 91 bit fields of six
bits to a byte that **carry on in the byte BELOW** when one fills. Checksum = (1 − the sum of the 248 groups)
mod 65536. Written as type 02. Checked against all 256 presets of a real backup. `sub37random.py` is Randomize (edit
buffer only, never silent) and `patchrequest.py` is Request a patch.

**Any preset can be requested by number** (7 Dec 2026), which Moog documents nowhere:

    F0 04 0C 06 00 00 00 00 … F7         -> the edit buffer      (756 bytes, type 04)
    F0 04 0C 06 01 <hi> <lo> 00 … F7     -> stored preset hi<<7|lo (756 bytes, type 02)

The payload mirrors a reply header (`<type> <ver> <slot hi> <slot lo>`) with `01` where the reply puts its type.
Proven on slots 0, 1, 5, 127 and 200, each reply reporting the slot it was given and matching the ALL PRESETS
backup byte for byte. So **`patchrequest.py` can read all 256 presets with nobody at the synth** — no SEND press,
no program changes, no moving the synth off its current preset.

Two things it must do itself. **Range-check 0–255** (`req_preset` raises): slot 896 returned the preset in the last
slot rather than an error, so out of range clamps silently. And **every reply's header says its slot**, so
`ask_preset` refuses one that disagrees — better to stop than to file a preset under the wrong number.

**Reading the bank is `sub37send.read_bank` → `drivers.sub37.read_slots`** (1.29), which is what Read, Backup and
Initialize use; `Sub37.can_request_presets()` asks for slot 0 once and `ui/synths.py` falls back to
`wait_all_presets` (the SEND press) only when that fails. A bank read by request and one split out of an ALL
PRESETS dump are **provably the same bank** — `tests/patches/test_sub37_bank.py` compares all 256 both ways —
because `s37_split_all` sets message byte 14 to `0x60` on every record it splits, which is what a single dump
carries anyway. That byte is `0x00` in every bulk record but record 0, and the hash spans it, so without that
normalisation the two paths would fill the library twice over.

An ALL PRESETS dump's **trailer is 17 bytes** — fifteen zeros then `01 F7` — not the `00 01 F7` the 19 Nov note
records, which is why 7 + 796×256 + 3 comes to 203,786 rather than 203,800. Nothing reads the trailer, so it has
never mattered outside a test that builds one.

**Never sweep opcodes on this synth.** On 7 Dec a sweep of 07–11 put it into firmware update mode; it came up in
the bootloader after a power cycle and needed a full firmware reload. The Sub 37 takes firmware over SysEx, so an
undocumented opcode is indistinguishable from a reboot command. Only `06` is safe, and only its payload should be
varied. Written up in Bench Findings → Moog Sub 37.pdf on Drive.

### The Take 5 — `sm/patches/library/take5*.py`

- 4,096 bytes, name at offset 195, **no checksum**.
- The packing **pads the last group to seven**, which is why Sequential's published 4,693 and 4,695 both come
  out right (`formats.pack_ms(pad=True)`).
- Laid out in Osc1/Osc2 pairs: Osc1FreqFine is bytes 2 and 4, Osc2FreqFine bytes 3 and 5.
- 126 of 131 published parameters are mapped, with the ranges the synth **stores** — which differ from the
  published range in 42 places. `EXCLUDED` holds the five the sweep could not establish (ArpOnOff,
  ClockDivision, Minus1Oct, KeySplitNote, Minus2Oct) and they are never written.
- Checked against all 384 factory programs.

---

## The sections

- **`sm/mpcsong.py`** — Read MPC: the project named after a song, and what it says (see the facts above).
- **`sm/song.py`** — the card (`PG04.song` JSON; unknown fields are kept), slot text and programs, `patterns[]`
  (`{"id", "from"}`, plus `clip` and `not_in_song` since 1.47 — see Read Deluge above), `tidy_bpm`, its own
  arrangement. **The card's scale is a dropdown since 1.47** (`ui/card.py` `SCALES`, from
  `patterns.model.SCALES`): `studio.misfits` compares it against each pattern's scale **by name**, so free
  text meant one typo quietly made every pattern read as a key misfit. A scale the list hasn't got is kept
  rather than cleared, because a card written earlier can hold anything that was typed. **BPM is a
  `QDoubleSpinBox`** for the same release, because the Deluge's tempo is a tick length and can land on
  143.75; it writes `143`, not `143.00`.
- **`sm/studio.py`** — the Studio folder: Songs (one folder per song `"<ID> <name>"`, card plus
  Deluge/Sheets/Recordings; an old folder like TR01 gets its card in place), the patterns' `.pmpat` files
  (`read_patterns`, `misfits`), the patch and sample lists from the two databases (`read_libraries`), the ID
  registry, New song, Make a song copy, history.txt.
- **`sm/patches/`** — the PRESETS section: the Patch Manager 0.13.1's package, moved in. Its rules are that repo's.
  **Its toolbar has one button per synth since 1.68** (Nigel: *each synth to have it's own item in the menu bar at
  the top, then include every action that can be taken from it under that*): `MainWindow.pills[key]` is that
  button, its dot the connection (`_set_pill`; the Iridium's is whether a transfer card is in, polled every 3 s),
  and `_fill_synth_menu(key, menu)` its menu in ONE order for every synth — Get from synth, Mark factory presets,
  Back up, Update the slot list (`synths.MODES`), the synth's own actions, Request a preset / Randomize (opened on
  that synth), Kits, Check the connection, then when factory presets were marked. A new action for a synth goes in
  ITS menu, in that order; there is no cross-synth menu any more. **Reload library** is what every section's
  Rescan is called. Additions only:
  `songs` (a `sm.patchlinks.SongLinks`) and `read_on_connect`; `shutdown()`, `show_patch()`,
  `audition_hash()`; `Session.pause/resume`; SMART LISTS › In a song / In no song / Song sounds; Details' Used
  in; `recipe_for` / `show_recipe`. Database `%LOCALAPPDATA%\StudioManager\patches.db`. The window is built the
  first time PATCHES is pressed.
- **`sm/patterns/`** — a library of single patterns. `standards.py` is the mapping registry (see the model
  above); `ui/mapping.py` is the card — **the one table in the app that is meant to be typed into**, and it says
  so with explicit `setEditTriggers`, double-click only. `mapsheet.py` prints the grid in Nigel's Kindle
  format, the grid on a page of its own (the reasons a standard cannot express a voice run on past it) (*printing the mappings is important*, 3 Dec 2026). The standard a send translates into
  are `mapping.chosen_standards()` (setting `send_standards`, a list; **MPC by default since 1.33.1**),
  ticked on the card; "" in the list means each pattern's own, which is what every send
  did before 1.20. One send writes every ticked standard, one file each, and two ticks that name the same file
  are one job. `make_plan`'s parameter is `standards`, so inside it the registry module is `S`. **A pattern can be on the card in two standards at once** (1.21, for the MPC): a translation
  is named after its standard — `PCDR014 Drums GM1.XML` beside `PCDR014 Drums.XML`, while a pattern sent in its
  own standard keeps the name it has always had. **The suffix appears only when a send writes more than one
  standard** (1.33.3, `send.translated_name`'s `many`, worked out in `make_plan` AFTER resolving and
  de-duplicating so two old names for one standard are one): the suffix exists to tell two files apart, and
  1.21 wrote it for two machines at once, when Nigel had two. He has one since 1.46 and
  `DEFAULT_SENDS` is one standard, so with one ticked it only bought a second file per pattern with the other
  stale. One ticked now takes the plain name whatever standard it is in, so a send **replaces** the file
  already there instead of writing beside it. The name never decided which standard a file holds — and a pattern's identity on the card is
  `model.translated_hash(p, std)`, the hash of the **file being written**, never `p.hash`. `all_translated_hashes`
  is that table; `library.translated_index()` and `library._remember_old` put it behind `deluge.match()` and old
  revisions, and `Line.hash` carries it so Undo still recognises what it wrote. Comparing a card file against
  `p.hash` is what made 1.20 call a GM1 send "up to date" and write nothing, and `tests/test_rules_1_23.py`
  now reads the source for it. **`ours_hashes` includes what the send history records writing**
  (1.33.4, `send.written_hashes(lib.root)` reading `_Studio Manager/history.json`): the library can only
  compute a pattern's hash in the standards **as they are now**, so a file the app wrote under an OLDER
  SHAPE of a standard matches nothing and read as "a file of yours with that name" — Nigel's DBDR001 was
  sent on 1 Dec 2026 when DRUMS-2 was fourteen rows, 1.25 made it sixteen on 3 Dec, and the send was blocked
  on the app's own output. Every hash in the history was produced by this app, so trusting it can never
  overwrite something Nigel made by hand; only `WROTE` kinds (new, replace, rename) count, because `blocked`
  wrote nothing. **A standard changing shape silently invalidates every card file written in it** — the
  history is the only record that survives that, so do not let anything else become the sole proof of
  authorship. **What a pattern suits is derived, not stored**: `model.fits(p)` answers it from
  the registry as it stands (the `standards` field in a `.pmpat` is Claude's claim, checked by `check_pattern`
  when the pattern was saved), and the inspector's "Plays on" line shows it. **Search knows about the second
  file**: `search.run` takes `deluge_standards` and `sending`, so `missing` finds a pattern that is on the card
  but not in every ticked standard, and `in:MPC` finds the ones that are. `mapping.reach(std)` says what the app
  can actually do with a standard — send it to the Deluge, play it with Send demo, or only describe and print it
  — because `KINDS` has four entries and only one of them can be written. Also: `model.load_pattern` / `check_pattern` /
  `pattern_to_dict`, `library.scan`, Imported, User, Songs; Request patterns; `send.target_path` by genre or
  song folder. `DEFAULT_SENDS` in `ui/mapping.py` is what a send writes when nothing is set; a saved `send_standards` wins,
  so changing it only moves an untouched install. Additions only: `hooks` (a `sm.patchlinks.PatternHooks`), `reading` as a property that takes and
  gives the Deluge, the song line under the header, no Settings button when hooked. **Sending patterns stays in
  this section: the card never writes.**
- **`sm/kits/`** — the Deluge, and **the MPC's own drum programs since 1.33**.
  **The MPC side changes Akai's files in place and brings nothing into the library** (1.33, Nigel, 8 Dec 2026:
  *the MPC is a drum machine (no sequencing) and sample player*, and *the feature should go under the kits
  section*). `library/mpcnorm.py` reads and writes all three program formats — gzipped JSON `.xtd`, the same
  envelope as `.xpm` from MPC 3, and the plain XML `.xpm` of the older expansions — and rewrites **only the
  pad-to-note map**: the JSON is patched as TEXT and never re-serialised, because `json.dumps` rewrites Akai's
  `0.49900054931640625` as `...627` and a re-encoded program differs in thousands of places that have nothing
  to do with the map. Pads are zero-based in the JSON (`value0` is pad 1) and one-based in the XML. Reading
  parses; only writing is surgical. A voice the kit hasn't got has its note **parked on an empty pad** so the
  row is silent rather than wrong, and the map always stays a bijection over 0–127. **A kit with no kick is
  refused** (`standards.CRITICAL`), never guessed. Which pad is which voice comes from **Nigel's sample type
  registry**, not a word list in this module; three rules stay here because they are about a kit rather than a
  sample — a kit's **lowest kick-family pad is the kick** whatever it is called (F9's Townhouse ships one
  kick named "Kick2", which the registry rightly reads as a rumble, and reading it that way refused the whole
  kit), two unnamed hats are closed then open **by pad order** (27 of 27 kits whose names said so agree), and
  an unlabelled cymbal is the **ride** (Nigel, 8 Dec 2026). `library/mpcrecord.py` keeps
  `_Studio Manager/mpc-normalized.json` with **two** fingerprints per kit — the file's hash and the map — so
  `rewritten` (something saved the file, the map still holds) is told apart from `lost` (an update put Akai's
  map back); only `lost` calls for action, and bench check 38 is why the distinction exists. **Originals are
  kept in the library, never on the card** (Nigel, 8 Dec 2026) — a backup kept on the card it protects dies
  with the card. **Since 1.38 they live in Sources**, `Kits\MPC\Sources\<Factory|Paid|Free>\<pack>\`
  (`library/mpcsources.py`), because the MPC **inverts** the arrangement every other section has: elsewhere
  Drive holds the source of truth and the device gets a copy, here the CARD holds the working copy and the
  library holds the vendor's untouched file — which is what Sources means everywhere else. It is not a
  backup; `Backups\` is a dated dump of the current state. **Which kind a pack is cannot be read off the
  disk** — `Expansion.xml` says who MADE it, never how it was acquired, and all twelve of Nigel's declare
  `com.akaipro.*` so there is no vendor to group by either — so it is a decision per pack keyed on the
  IDENTIFIER (`DEFAULTS` holds his twenty-one, `_Studio Manager/mpc-packs.json` wins), with **two states, not
  three**: every pack came from somewhere, so a pack is placed or not yet asked about, and an unplaced one
  is never guessed — its original goes to the pre-1.38 folder, `Kits\_Studio Manager\MPC originals\`,
  rather than filing a paid pack under Free.
  **What ships with an MPC is a fact Akai publishes, and it settles most of this** (1.43). Akai's support
  article "MPC One G2 Included Sound Content" names nine Expansion Packs that come with the instrument, and
  all nine are on Nigel's card — which is what makes the list evidence about HIS machine and not just about
  the model. With the four MPC-branded core packs that is **fourteen Factory, seven Paid and nothing Free**;
  `free` stays a kind because the next pack may be one. This overrode his first pass on his instruction
  (10 Dec 2026, *use the research you found*): on 9 Dec he had placed thirteen from memory against the kit
  counts — *38, 36, 33, 21, 43 are paid, the rest are free* — which made six of the nine `free` and F9 Apollo
  `paid`. The only place the MODEL matters is F9 Gemini and F9 Orion, which Akai bundle with the Live III and
  the XL rather than the One, so on his One they were bought.
  **A placement change moves files, so it is a migration, never an edit.** `migrations._mpc_packs` moved the
  seven pack folders and repointed 236 of the record's 491 entries, and **the two have to travel together**:
  a stored `original` is the only thing that finds Akai's untouched file for a renamed kit (see the next
  paragraph), so a moved folder with a stale record is Revert dead for the whole pack. It is driven by the
  RECORD rather than by the disk, so where a pack sits now comes from the stored paths and not from a guess
  at its old tier; it saves per pack, so at most one is ever out of step; and every run repoints any entry
  whose original is gone from where the record says and present where the table says, which both heals an
  interrupted run and is what makes it idempotent. `tests/kits/test_mpcsources.py` freezes the twenty-one the
  way the Rap codes are frozen, because arguing with the table means another migration. **A stored `original` is relative to the Kits root** (1.38):
  every one was absolute (`G:\My Drive\...`) and `original_for`'s name fallback has been broken since the
  1.37 rename — it builds the path from the kit's CURRENT name while the original is still under Akai's — so
  Revert rested entirely on that absolute path and was one drive letter from dead for all 454. An absolute
  path still reads. **`put` reads a kit's ID back off its file name** and **`keep_original` skips a copy
  whose bytes are already in the folder** (1.38.1), both learned from the first real Revert on 9 Dec:
  `revert` drops the whole entry, so a kit reverted and normalized again came back with no `id` (recoverable
  — a renamed file carries it — but nothing read it back until a fresh mint), and because the card file is
  now named by ID it saved Akai's same bytes a second time beside the kept original. The skip is taken
  **only on identical content, never on a name that looks alike**, so a wrong original can never make Revert
  restore the wrong kit. **The originals are proven pristine**, not pristine by construction: five kept Techno
  originals matched Akai's own PC install at `C:\ProgramData\Akai\MPC\Content\<identifier>\` by SHA-1 and
  size (9 Dec 2026), so a PC install is the same bytes and a sound way to widen Sources later — and a wider
  one, since the PC's Techno pack holds 38 `-Kit-` programs where the record has 33.
  **Progressive Techno is the 13th, placed `paid` in 1.41.1** (Nigel, 9 Dec 2026: *progressive techno was
  paid*). It was the one pack on the PC and **not on the card at all**, which is why none of its 37 kits were
  ever normalized and why HT01 still played one with Akai's chromatic map. The placement had to ship BEFORE
  the first normalize: an unplaced pack's originals go to the pre-1.38 folder and the record points there, so
  deciding afterwards means a second migration. **A PC install's manifest is not missing, it is central**:
  Akai keeps it at `C:\ProgramData\Akai\MPC\Expansions\<identifier>.xml` and the installer copies that
  same file into the pack folder as `Expansion.xml` — proven, `E:\Expansions\Techno\Expansion.xml` and
  `com.akaipro.mpc.expansion.techno.xml` are the same 418 bytes, SHA-1 `28aba171…`. So a pack copied from a
  PC install is complete once that file goes in beside it, and step 7 needs no guesswork about identifiers.
  `mpcrecord.adopt` takes in work done before the feature existed and **reads the map out of the file rather
  than re-planning it** — this version's classifier places more voices than the 8 Dec by-hand run did, so a
  re-plan would record voices the files never had and every adopted kit would read as `lost`. `ui/mpcnorm_ui.py`
  is the window side (a mixin). **The internal drive is never written to** (1.33.5, Nigel: *remove the
  exception for writing to the internal drive. I just moved all the expansions from there to the SD Card*).
  1.33 allowed one folder there, `Expansions`, pointed at by a `mpc_expansions` setting; the setting is gone
  rather than merely unset, so nothing can put the drive back — `places()` takes no arguments, and
  `tests/kits/test_mpcnorm.py` reads its signature. Reading is untouched: Samples' Get from the MPC still
  imports from any folder, because reading is not writing. **An MPC card is found by our marker, not by the
  Deluge's layout** (1.33.5): `card.candidates()` walks `card.drives()` (every mountpoint) and asks
  `is_ours`; it used to filter through `deluge_card.find_cards()`, which wants a SAMPLES **and** a KITS
  folder — an MPC card has no KITS at all, so Nigel's claimed, mounted, daily-used card was never a candidate
  and Kits reported "No MPC found". Samples hid it by trying its remembered `mpc_card` first.
  **`plan_folder` skips `marker.SKIP`**: `MPC originals` lives under the app's own folder, so walking into it
  offered every BACKUP as a kit to normalize — and normalizing a backup overwrites the one thing Revert
  depends on. It skips **`_[ProjectData]`** alongside `_[TrackData]` (1.33.6): a program in one belongs to a
  PROJECT, so rewriting it changes a song.
  **A program's pack is read from Akai's `Expansion.xml`, and the record is keyed on `<identifier>`**
  (1.33.6, `mpcnorm.pack_at` / `pack_for` / `Pack`, `mpcrecord.key_of(pack_id, name)`). The old key was the
  program's PARENT folder, wrong in both directions: Akai nests, so `Infinite Escape - MPC Expansion\Drums\`
  and `Lone Forest - MPC Expansion\Drums\` both keyed as `Drums/` — two packs, one entry, the second
  normalization silently overwriting the first's bookkeeping (74 of Nigel's records were filed under a pack
  called "Drums") — while the internal drive's ` (internal)` label being part of the key made 90 kits look new
  once the expansions moved to the card, so they were normalized twice. 655 entries for 432 kits. **The title
  is never the key**: Nigel has two packs that both declare `MPC Demos and Templates`. The identifier is
  unique across all 20 of his. **The title still names the originals folder**, because a human has to find it.
  `pack_for` falls back to the parent folder keyed `folder:<name>` only when no manifest sits above the
  program, and `Plan.pack_id` spells it the same way so a hand-built plan and a resolved one agree.
  `mpcrecord.rekey` / `apply_rekey` re-file an old record, matching **by `written_sha1` first** (what the app
  recorded writing is proof of identity whatever the key said), then by file name, and reporting a name that
  could be two old entries as `vague` rather than guessing. The kept original is taken from the **earliest**
  entry for that file name, because a later one's "original" may be an already-normalized file — that is how
  119 of Nigel's recovered Akai's untouched copy. **Originals are copied, never moved**: a copy costs a couple
  of hundred KB, and a move interrupted halfway leaves the one file the feature rests on unfindable.
  `ui/mpcnorm_ui.py`'s `_rekey_record` asks before rebuilding and runs before the survey, because otherwise
  every entry reads as never normalized and the window offers to normalize all 432 again — and **before
  `_adopt_by_hand`** (1.33.7), which otherwise adds an entry per kept original under the new keys and
  doubled Nigel's record to 1,108 before the rebuild had looked at it.
  **`Record.save()` MERGES with the file on disk, so dropping an entry in memory does not forget it** — it
  comes straight back on the next save. That is why the 1.33.6 rebuild appeared to run and changed nothing:
  655 superseded entries were dropped and merged back, and the rebuild then offered itself again on every
  open, for ever. `save(drop=keys)` retires keys explicitly (1.33.7); the merge still protects a second PC's
  work, which is what it is for. `apply_rekey` returns `retire` = the orphans **plus the old key of every
  entry that moved**, because a move leaves its old key behind and that is just as stale.
  **`_adopt_by_hand` finds live programs with `plan_folder`, and `adopt` knows its own work by CONTENT**
  (1.33.8). It used a raw `os.walk` of the card, which walks the app's own folder too, so for a kit whose
  pack folder had been renamed it found the BACKUP under `Samples\_Studio Manager\MPC originals` and
  adopted that as the live program — the same mistake `plan_folder` made in 1.33.5, in a second place. And it
  asked "is this KEY in the record?", so the 1.33.6 re-key made it stop recognising kits it had adopted
  itself: 411 of Nigel's were recorded twice. A file's hash is the one thing a re-key or a rename cannot
  change, so that is what `adopt` compares.
  **`adopt` now asks whether there is a normalization to adopt at all** (1.41.2, and it cost Nigel 33
  wrong kits on his card). Everything in it asked whether a file had been adopted BEFORE — the key, the
  hash — and nothing asked whether the file had been normalized. The gate upstream, `_adopt_by_hand`,
  picks candidates by **file NAME** against the by-hand backup folder, which held Akai's originals under
  Akai's names; so when the MPC Software's installer restored the Techno pack's 33 original programs to
  the card on 9 Dec 2026, all 33 names matched, all 33 were adopted as by-hand work, then minted IDs
  (TMMP071–TMMP103) and renamed. **220 voices across them answered the wrong note and the record said
  they were normalized.** `map_from_file` is what made it look plausible: it asks which pad answers each
  voice's note, and on a chromatic map notes 36–51 land on pads 1–16, so eleven voices "placed" onto
  pads holding the wrong samples. Two guards now, each sufficient on its own: a file **byte-identical to
  its own kept original** has had nothing done to it, and `mpcnorm.looks_normalized` refuses a map that
  is **Akai's own default** (`is_akai_default` — pad 1 on 36, chromatic up) or whose kick pad does not
  answer the kick's note. **The kick alone would not have caught it**: Akai's default starts at 36, which
  IS the kick's note, so on every one of the 33 the kick was right by coincidence and everything above it
  was wrong — which is exactly why nobody noticed. The lesson is wider than this function: **a name is
  never evidence of what was done to a file.** `_adopt_by_hand`'s premise — "these names are the 8
  December run" — was falsifiable by anything that restored Akai's names, and nothing checked it.
  **The card's trash is not a source, and Kits was the one section that never said so** (1.41.3).
  `sm/trash.py` has existed since 1.23 and Samples uses `is_trash` in five places; `mpcnorm`'s walks used
  `marker.SKIP` and `DATA_FOLDERS` and nothing else. So when the cleanup job moved 33 un-normalized
  programs into `E:\SM_TRASH` on 10 Dec 2026, **MPC kits… found them there four minutes later and
  normalized them where they lay** — the one folder on the card whose entire meaning is "taken out of
  service". Nothing was lost (the kept originals hold Akai's bytes, verified by SHA-1 against copies taken
  before the move) but the record gained 33 entries keyed `folder:2026-12-10 0020/…` for files in a bin.
  `find_programs`, `find_packs` and `mpcprojects.find_projects` now all skip `trash.ALL`, which covers
  `PM_TRASH` and `DSM_TRASH` too because a card can hold all three. The general shape, for the third time
  in this module: **a walk that does not name every folder it must not enter will eventually enter one.**
  1.33.5 found the app's own folder, 1.33.8 found it again from a second place, and this found the bin.
  **An unmatched entry is only superseded when this run re-keyed another entry for the same file name.**
  One for a name the card does not have is somewhere else — another card, a drive not plugged in, a second
  PC — and `rekey` reports it as `absent` and keeps it. Retiring those would quietly delete bookkeeping for
  kits that still exist; a test asserts a second PC's entry survives a rebuild.
  **Whether a rebuild is worth offering is asked of the DISK, never of the shape of a key** (1.33.10,
  `_rekey_record` + `mpcnorm.program_paths`). `stale` is entries with no `pack_id`, but that field only
  records what the key already says, so thirteen of Nigel's entries kept the offer alive for ever after the
  rebuild had finished: ten are programs inside Akai's demo projects, which `plan_folder` skips by design and
  no rebuild can reach, and three came from `adopt`, whose keys were right all along (1.33.9 writes
  `pack_id` there too). An entry is worth a rebuild only if its program is FOUND and the identifier in its
  key differs from the one `Expansion.xml` declares for that program; where the disk confirms the key, the
  missing field is written so the card is not walked for it again — and only there, because an absent
  program proves nothing and writing an unconfirmed identifier is the original bug. `program_paths` opens
  nothing, so this costs a directory walk, not a pass over 432 programs.
  **Revert is given the pack's IDENTIFIER, not its title** (1.33.9). `_revert`'s enable check used
  `pack_id` and the call itself passed `pack`, so the button lit from a lookup that worked and every revert
  then raised `FileNotFoundError` — Revert, the one thing that makes normalizing reversible, was dead from
  the 1.33.6 re-key until it was read for. A test reads the call site as well as exercising the round trip.
  Nigel's ten project programs were put back by hand on 9 Dec 2026 and their entries dropped: each kept
  original was checked to carry Akai's untouched chromatic map first, and each live file still matched its
  recorded `written_sha1`, so nothing else had touched them. Record: 454 entries, 422 kits, 12 packs.
  **Akai's genre word is mapped onto Nigel's genres once per WORD, not per kit** (1.34,
  `library/mpcgenres.py` + `ui/mpcgenres_ui.py`, Kits › MPC genres…). Akai states the genre, but the word
  names a FAMILY at best — 70 of his 454 kits say only "Techno" against eight Techno sub-genres, and a kit ID
  is sub-genre + `MP` + number — so the sub-genre is his decision, 28 of them instead of 454. Same
  arrangement as genres.json, standards.json and sample-types.json: `DEFAULTS` is only a start and
  `Kits\_Studio Manager\mpc-genres.json` wins once it exists. **Three states, and the third is the point**:
  a word maps to a code, or to `NONE` (decided: no genre, so no ID and no rename), or is absent (undecided,
  and the dialog asks). A decision of "none" survives a save, so a word is never asked about twice — the
  for-ever loop that cost four releases in the kit record. `norm()` is the key, so `Lofi`/`LoFi` and
  `Afro House`/`AfroHouse` are one decision. `usable()` drops a default whose code this install has not got:
  `HT` is in Nigel's list and in no built-in one, and the Rap codes do not exist until he adds them, so such
  a word reads as undecided rather than filing a kit into a genre the app cannot show.
  **The Rap family (R) was agreed on 9 Dec 2026 and its nine codes LOCK** — `RB` Boom Bap, `RT` Trap, `RH`
  Hip Hop, `RR` RnB, `RD` Drill, `RJ` Jersey, `RP` Phonk, `RN` Neo Soul, `RY` Hyphy — because 165 kits are
  hip-hop genres his scheme had no family for and `H` was already House. `tests/kits/test_mpcgenres.py`
  freezes them, like the sample type codes. **Kits never writes `genres.json`**: the dialog goes through the
  `add_genres` hook to `Studio.set_genres`, the one path that checks the new list against the codes IDs
  already use, applies it everywhere, saves and journals — and writing the file directly would also lose the
  race with Settings › Genres…, which holds the list in memory while open (the `ui.json` trap, which cost
  Nigel a close-and-reopen on 9 Dec). A test reads the source for it. **Saving mints nothing and renames
  nothing**: that is steps 3 and 4 of the plan, and a correction before the mint is free.
  **`seps_for` reads the manifests, off the UI thread, and a test RUNS it** (1.34.2, two faults in one
  function, both only reachable with a real card). It called `pack.genre_sep()` and `genre_sep` is a
  `@property`, so opening the dialog raised `TypeError: 'str' object is not callable`; and it reached the
  packs through `plan_folder`, which visits every program to resolve one separator per pack — 454 programs
  for 20 answers, inline, so `sm.stuck` logged the window as stuck and wrote `frozen.txt`. It now walks for
  `Expansion.xml` (`pack_at`) behind `run_job`. **Nothing caught either, because every test and the
  screenshot harness passed their own `seps` dict**, so the one function that touches the card was never
  executed — the same shape as 1.31.0, where a UI harness with an empty library proved nothing about a loop
  over library rows. The rule that follows: **a UI harness must drive the function that reads the device,
  not be handed its answer.**
  **1.34.3 made that a test rather than a sentence**: `tests/kits/test_mpcgenres.py` runs the toolbar
  action itself — `mpc_genres()` through `run_job`, the Rap button, then Save — against a card and a real
  `Studio`, with only *which card* stubbed, and a second test takes every `st.<method>(` the Kits hook
  calls and asks the real class whether it exists. The hook had called `st.set_genres(...)`; the method is
  `save_genres`, and the 1.34.2 test asserted only that the string `add_genres` appeared in the source,
  which a wrong method name sails straight through. Three faults shipped in an hour this way —
  `pack.genre_sep()` on a property, `seps_for` on the UI thread, `set_genres` — and **none could have
  survived one real run**. A source-text assertion is not a test of behaviour.
  **A kit with no genre word goes by its PACK** (1.35, `DEFAULT_PACKS`, `code_for_kit`, the `packs`
  section of mpc-genres.json). 82 of Nigel's 454 are Sample From Mars' Classic Drum Machines, named by
  MACHINE rather than genre (`Kit-SFM 808 Classy 124`, 24 machines 1966-1990), so the first field is
  Akai's type slot and the pack is all that is left. **Word first, pack second, nothing third** - one pack
  can hold both kinds and MPC Factory Kits does, so the order is load-bearing, not tidiness. Packs carry
  the same three states as words, and `save(packs=None)` KEEPS what is on disk rather than dropping the
  section: these 82 are the one group a kit's name cannot recover.
  **The mapping Nigel settled on 9 Dec 2026**, word by word with the counts in front of him: bare Techno
  (70) -> Techno Classic TL; Acoustic (32) -> Kit Acoustic KA, chosen over reading the second word in 25
  of them (Funk 9, Pop 5, Hip Hop 3, Smooth Jazz 3...) which would have cost six codes for 13 kits; 80s
  (23) -> Year 80s YE; the seven House variants each to their own code; the Classic Drum Machines packs ->
  Kit Electronic KE. `NEEDED` holds the fourteen codes the mapping may have to add (the Rap nine, TL, YE,
  YN, KE, KA) and `tests/kits/test_mpcgenres.py` freezes every one, because **a genre code is two capital
  letters**: he asked for `YR80`, then `Y8`, and about a dozen regexes across every section read song,
  pattern and kit IDs as `[A-Z]{2}` + digits, so `Y804` would be unparseable to all of them. 453 of 454
  kits place; the leftover is `Multi-F9 Neptune Kick`, left undecided on his say-so.
  **MPC kit IDs are `<sub-genre>MP<nnn>`** (1.36, `library/mpcids.py` + `ui/mpcids_ui.py`, Kits › MPC kit
  IDs…): `KEMP001`, the same shape as a Deluge kit's `PGDL001` (Nigel, 9 Dec 2026: *same as deluge:
  TMMP001 F9 Argon Kit 118. Sub-genre+device+name*). `ids.SYNTH_CODE` gained `mpc: MP`. Numbers go
  **alphabetically by the kit's own name** within a code, so the same library mints the same answer twice
  and a pack bought later appends rather than renumbering; a number is never handed out twice and never
  reused. **An MPC program is Akai's file, not a folder of ours**, so unlike a Deluge kit there is nowhere
  inside it to put an ID: it lives on the record entry (`id`) and, after the rename, in the FILE NAME,
  which is what lets a second PC read it back once ids.json's key has gone stale.
  **The genre comes from the ID once a kit has one** — after the rename the name is `KEMP001 SFM 808
  Classy 124.xtd` with Akai's genre field gone, so resolving from the name would drop the kit out of the
  plan and stop reserving its number. A test caught that in the first draft. `card_name` strips Akai's
  `<genre>-<type>-` because the ID already says the genre, keeps `.Drum` (Akai's own suffix on an MPC 3
  program) and keeps a hyphen inside the kit's own name (`split(sep, 2)`, never more). The 32 kits Akai
  ships in two packs get **an ID each** — the ID goes into the file name, and one name cannot sit in two
  folders. Minting renames nothing; a test reads `mint` for it.
  **The rename is the one MPC operation that touches the card's own layout** (1.36/1.37,
  `library/mpcrename.py` + `ui/mpcrename_ui.py`, Kits › Rename MPC kits…), so it carries a plan, a journal
  (`_Studio Manager/mpc-renames.json`) and an Undo, like the Deluge path rewrites. **A `.xtd` is a file AND
  a folder**: the MPC 3 track format keeps the audio in `<program name>_[TrackData]` beside it, bound by
  NAME, so renaming one without the other is a kit that loads silent (bench check 39, two clones that
  played nothing). 400 of Nigel's 453 are `.xtd`. **The folder moves first and is put back if the file will
  not move**, so a kit is either fully renamed or untouched, never half. A kit that cannot be renamed is
  listed WITH its reason, never dropped; a kit with no ID is not in the plan at all.
  **The rename sets the name INSIDE the program too, since 1.42** (Nigel, 9 Dec 2026: *the track name for
  the kit shows the old name, not the new one*). The MPC's track list shows a drum program's own `name`
  field, so 1.36 renamed 453 files and the instrument went on showing Akai's names. He chose to **match the
  file name**, which is what the MPC itself writes when it saves a program (bench check 40:
  `ZZ99 Bench Kit.xpm` carries `"name": "ZZ99 Bench Kit"`). `mpcnorm.program_name` / `set_program_name` are
  the read and the write — the same surgical TEXT patch as the pad map, never a re-serialise, and a
  `SerialisableTrackData` file carries **two** names (the track's and the program's) and both are set.
  **A THIRD `"name"` can hold the same string and must not change** (1.42.1, after 1.42.0 renamed 118 kits
  and refused the rest): Akai names the track's arrangement clip after the kit too,
  `data.arrangementClipMap[0].value.name`, which is not what the MPC shows as the track name. So
  `_patch_names` patches each field inside the object that owns it (`"program": {`, `"data": {`) and reads
  nothing else in the body; the whole-body replace is only a fallback for a shape the anchors miss. Both
  routes are **proved before the write** — parse, apply the intended change to the parsed copy, parse the
  patched text, require equality — which is what caught the clip, and is why a wrong anchor can only refuse
  a write, never corrupt a file. A position is a candidate the proof accepts or rejects, never evidence in
  itself.
  **Either half can need doing alone**, so `plan` no longer skips a file that already carries its ID: every
  kit renamed before 1.42 needs only the name inside, which means it OPENS every program on the card and is
  therefore the read phase, with progress. **The name goes first, then the folder, then the file**, and all
  of them come back if any one fails: `set_program_name` reads its write back off the disk and is exactly
  reversible, so it is the cheapest of the three to take back, and done the other way round a failed rename
  would leave the name inside saying the NEW file name while the file kept its old one — a mismatch in the
  direction the step exists to remove. **Writing the name changes the file, so `written_sha1` moves with
  it**, or `state_of` would report all 453 as `rewritten` for ever. A name-only step has `file_from ==
  file_to`, which is why `undo` asks whether the file moved before refusing one that is "already there".
  `DATA_FOLDERS` gained **`_[ProgramData]`**, the suffix an MPC standalone save puts beside its `.xpm`.
  **Revert does not undo a rename** — `mpcrecord.revert` restores a program's CONTENTS from Akai's
  original and knows nothing about what the file is called, which is why `mpcrename.undo` exists. Undo
  never writes over something that is there again under the old name: the newer file wins, as everywhere
  else. `mpcnorm.program_keys` is what finds the file an entry means — `program_paths` keys on the NAME and
  32 of his kits are the same name in two packs, so one of each pair is lost to `setdefault`.
  Akai's `.cache-mpc3.json` is left to go stale (the MPC rebuilds it) and no project is re-pointed: an MPC
  project embeds the whole program under `tracks[].program`, with zero path references in any of his eight.
  **Akai's name convention is `<genre>-<type>-<name>` with the pack's declared `<separator>`**, so
  `Pack.genre_of` reads the genre off the name rather than guessing: 360 of Nigel's 432 have one, 29 distinct
  values, and the 72 that start with a type word (`Kit-SFM 808 Classy 124`) get nothing rather than a guess. The standard a normalized kit answers is **`MPC`** (named `MPC DRUMS-2` until 1.33.2) in
  `sm/patterns/standards.py`: thirteen of its fourteen notes are General MIDI's own, the rumble takes 35 which
  GM1 leaves free, and **perc takes 56** — the number already written into 441 kits, so changing it means
  rewriting them, not editing the line.
  The Deluge side is as it was: `library/delugekit.py` is the kit file format
  (root `<kit>`; settings and a row's name and `fileName` live in an ATTRIBUTE or a CHILD ELEMENT depending on
  who wrote the file — Community Firmware 1.3 or the factory kits — so both are read; `<soundSources>` is one
  element per row, BOTTOM ROW FIRST, each `<sound>` or `<midiOutput channel note>` with channel counting from
  0; a sample row carries no note, which is why a Deluge kit is a `rows` standard) plus `check()`, the DRUMS-3
  verdict (DRUMS-2 until 1.58; it asks `row_for`, because DRUMS-3's places are MPC notes, any perc is right on
  any of its four Perc / FX rows, and a kit that stops before the rumble row 17 is not short) — read-only and deliberately quiet: a MIDI row is never matched against a voice, and a coarse signal
  (DRUMS/TOM, a row called HAT) is given the benefit of the doubt, because the first version reported every
  honest row as wrong. Row numbers in a kit.json are 1-based as the Deluge shows them; `Row.index` is 0-based.
  `library/delugeread.py` gets them off the card (USB file commands, or a reader) and files a kit **named after
  a song** into `Kits\Deluge\Songs\<song ID>\<name>\`, keeping the raw XML in `Read\` with a `reads.json`;
  anything else is listed and left alone. `ui/readkits.py` is the plan dialog, `ui/kitview.py` a kit's page
  (its rows and the verdict, read-only). Proven against the five kit files off Nigel's card, which ship as
  `tests/data/kits`. `library/kits.py` is the library itself — `Kit` (a plain class: a field added to the
  middle of the old dataclass silently moved `folder` into `rows` in 1.25), `scan`, `save`, `by_song`,
  `give_ids`. **A Syntakt kit.json left on Drive is listed with its reason**, never half-read.
  **Read kits from the Deluge runs on `sm/ui/jobs.py`** (1.28.1, after Nigel reported it "crashed"): it ran
  the whole transfer on the UI thread behind a wait cursor, so the window stopped answering Windows for the
  length of the read — 22 kit files at ~0.7 s each on his card — and Windows painted "Not Responding" over a
  read that was working. His `frozen.txt` held six watchdog dumps of it. Kits was the only section that never
  used the shared job helper. **It also only transfers a kit it could keep**: `delugeread.wanted()` answers
  from the NAME (`song_of`, plus the Studio's song list via `song_ids`), so the 20 factory kits that were
  being read in full and then listed and left alone are now listed without being read. A `Found` built with
  `fetched=False` parses nothing and leaves `problem` empty, so a file deliberately not read never looks like
  one that couldn't be read. **Kits honours `settings["deluge"]`** through the `deluge_source` hook; it
  hardcoded `"usb"`, so a card in a reader was still read down the cable.
  **MPC kits are in the library since 1.39** (`library/mpckits.py`, `ui/mpckitview.py`): LIBRARY › MPC by
  genre, SOURCES › MPC by pack, with a State column counting the drum voices (DRUMS-3's since 1.57) the kit has a pad for.
  **The list is built from the RECORD, not from a walk** — an MPC kit is Akai's single program file, so
  there is nothing to scan — which also means **the card need not be plugged in**: everything shown was
  written down when the kit was normalized, so a second PC reads the same. It deliberately never says `ok`;
  whether the card still matches is `mpcrecord.state_of`'s question and **MPC kits…**'s to answer.
  `MpcKit` is its own class, not a `Kit`: same attribute surface so the window needs no special case, but
  `folder` and `rows` are empty on purpose, which is what stops Delete and the Deluge kit page from being
  applied to Akai's file. **The genre comes from the ID**, as in `mpcids.plan` — after the rename Akai's
  genre field is gone from the name — and `family` falls back to the bare CODE when this install's
  `genres.json` has never heard of it, because a kit with an ID has a genre and "No genre yet" would be a
  lie (impossible on the PC that minted them, since `save_genres` locks a code an ID uses; possible on a
  second one). **State counts voices PLACED, not silent**: six to eight of fourteen is an ordinary kit, so
  "8 silent" said nothing on 450 of Nigel's 454 rows, and `Thin kits` (< `mpckits.THIN` = 5, the floor for
  kick/snare/two hats/clap) finds the 26 worth looking at. The three Deluge smart lists are scoped to
  `synth == "deluge"` for the same reason. `layout.TYPES` gained **`pack`**, which names where an MPC kit
  came from in the list rather than a path. An MPC kit **cannot be deleted** — Revert restores contents,
  it does not remove.
  **The survey is a look and then a read** (1.40). `mpcnorm.find_programs` is the ONE walk — every
  skip in one place, so `plan_folder`, `program_paths` and `program_keys` cannot drift apart the way
  1.33.5 and 1.33.8 each found a backup and offered it as a kit — and it opens nothing, so the app can
  know how many kits there are before it pays for any of them. `ui/mpcnorm_ui.look()` is that walk and
  `survey()` the read, both on `sm/ui/jobs.py` with a progress bar that counts a real total. **The
  freeze was live, not theoretical**: `_adopt_by_hand` called `plan_folder` on the UI thread, and
  because Nigel's card still carries the 8 Dec `Samples\_Studio Manager\MPC originals` folder, every
  open of the dialog opened all 454 programs before the window could paint — the 1.28.1 bug class,
  shipped again in a second place. Both gates (`_rekey_record` and `_adopt_by_hand`) now take the
  look's list; neither ever needed more than names and packs. The list sorts on every column, through
  `_Cell`, which carries a sort key: Voices sorts on the number, since "10 of 14" sorts before "9 of
  14" as text and Voices is the column worth sorting by. Sorting is off while filling and the table is
  sorted by pack straight after, because enabling it draws an arrow on the first column whether or not
  anything was sorted. `picked()` reads each row's index out of the cell, so a sort cannot detach a row
  from its kit.
  **The ACVS envelope's fifth line names the platform that WROTE the file** (1.41), not a format: Akai
  build the expansions on Windows and the MPC One runs Linux, so his projects read
  `ACVS / 3.10.1.12 / SerialisableProjectData / json / Linux` and Akai's programs
  `ACVS / 0.1.0.995 / SerialisableTrackData / json / Windows`. `_read_text` split on the literal
  `"Windows\n"`, so **every program the MPC itself saves was unreadable** — which is exactly what a song
  kit will be, and `Kits\MPC\Sources\User\` is already laid down for one. It now splits on the
  envelope's own shape (`ACVS` first, a brace-free header, `json` on line four) and never on a list of
  platform names, which would need a release each time Akai ships on another. The head is still carried
  through a write untouched, so a Linux-written file stays Linux-written.
  **A project embeds its programs, so a project cannot be fixed from the PC** (1.41,
  `library/mpcprojects.py` + `ui/mpcprojects_ui.py`, Kits › Check MPC projects…, step 8 of the plan). The
  MPC copies the whole program into `data.tracks[].program`, so normalizing a kit on the card never
  reaches a project already saved: its rows fire the OLD map, which means the wrong drum rather than
  silence, and nothing on the instrument says so. **Reads only, and has no button that writes** — the fix
  is to load the kit into the project again on the MPC, and projects live on the drive the app must never
  write to. `places()` is therefore its OWN list, found by the layout the MPC writes
  (`MPC Documents\Projects`) on any mountpoint, never by a drive letter: his projects are on `F:` and his
  kits on `E:`, and which is "the internal one" is not something this module should claim to know.
  `mpcnorm_ui.places()` stays what it has been since 1.33.5 — where the app may WRITE — and reading is not
  writing, the same line Samples' Get from the MPC stands on.
  **`program.type == 0` is the filter, not the presence of a map**: every one of a project's 29 tracks
  carries a `padNoteMap`, submixes (8), returns (7) and outputs (9) included, so 28 of them would read as
  kits. **Drift is asked of the pads, never of the record**: a project's embedded copy keeps the
  program's INTERNAL name (`90s-Kit-SA Swat Em 103`), which the 1.37 rename never touched because it
  renames files, so matching back to a record entry fails in both directions — and asking the pads works
  on a kit that was never normalized at all, which is where both real hits came from. The cost is that a
  misread pad reports a drift that isn't one, so **every finding carries the sample name behind it**.
  An empty program is not a drifted one (the MPC puts `Drum 001` in every new project) and is kept out of
  the denominator, or HT01 reads "Re-load 1 of 2" for one finding. The older **MPC-V XML projects embed
  nothing** — `<ProgramName>` references, and all 29 in Akai's demo projects are mixer plumbing — so there
  is nothing there to drift. Checked on his nine projects, 9 Dec 2026: the four this was built for
  (IB01, IE01, PT02, WE01) had already been re-saved and now match; the two that are out are **HT01**
  (`Prog Techno-Kit-Zion Am 126`, from the Progressive Techno pack that is on the PC and in no record, so
  never normalized) and **Psychill** (`Trap-Kit-Default`, saved in early November). Akai's chromatic
  default starts at 36, which IS the kick's note, so a drifted kit still plays its kick — reporting it
  would send him after a fault that is not there.
  `library/layout.py` is `Studio\Kits` laid out like Patches (`<Synth>\Sources\{Factory,Paid,Free,User,
  AI\Claude}`, `<Synth>\Songs\<song>`, `<Synth>\Backups`); there is no rebuilt view, because a kit is
  already a folder of its own. No database: a kit.json is small, so the library is read from Drive.
  **`SYNTHS` and `SCANNED` are different lists since 1.38**: `SYNTHS = ("deluge", "mpc")` is the instruments
  the section covers, `SCANNED = ("deluge",)` is the ones whose Sources holds kit FOLDERS to walk. An MPC kit
  is Akai's single program file, so `kits.scan` walking its Sources for a `kit.json` would stat hundreds of
  files on Drive every Rescan and find nothing; and `make_library` gives the MPC its four Sources kinds and
  **no AI folder**, because Claude does not design MPC kits — an empty folder is a promise — and, since 1.63,
  a Songs folder, because song kits are built now (`mpcbuild`). `tests/kits/test_library.py` reads both.
- **`sm/kits/library/mpcbuild.py` + `ui/mpcbuild_ui.py`** — **kits Nigel BUILDS for the MPC** (1.63, spec
  section 31; Nigel, 15 Dec 2026: *assemble my own MPC kits from samples in the app … use the current drum
  standard (drums-3) … select and audition samples while building the kit … sync the kit with the MPC*). A
  built kit is `<name>.xpm` + `<name>_[ProgramData]\` with its WAVs named by sample ID, exactly what the MPC
  saves (bench check 40), in `Kits\MPC\Sources\User\` (`PGMP012 Night Drive`, an ID from the same registry as
  Akai's kits; `next_id` also reads the record and every built name so no number is reused) or
  `Kits\MPC\Songs\<song>\` (`PG04 Ember Kit`). **Bench check 37 (15 Dec 2026) proved the write on the
  instrument**: a NEW kit starts from `sm/data/mpc-blank-drum.xpm`, the empty drum program the MPC itself saved,
  so every value not set is Akai's default; an EDITED kit starts from its own program and only `apply_pad`'s
  fields change (layer 0's sample with `sliceIndex` 128 and `sliceInfo.End` = frames − 1, `mixable.volume` as a
  linear gain — Akai's 0.708 is −3 dB — `mixable.pan` 0–1, `coarseTune`/`fineTune`, `whichMuteGroup`), so what
  he sets on the MPC survives. **These may be re-serialised** (`json.dumps(indent=4)`), unlike Akai's programs
  in `mpcnorm`: the dump reproduces the blank's text except one float spelling, same double. The seventeen pads
  are `PADS` (DRUMS-3, B01 the second kick); the hats choke each other by default. `save` reads back what it
  wrote and moves a WAV no pad plays to the kit folder's `Archive\`, never deletes. **Sync** (`plan_sync`,
  `send`, `take_in`) decides by **fingerprint** (the program's JSON plus the data folder's names and sizes,
  never a date) against `Kits\_Studio Manager\mpc-built.json`; every fingerprint a kit has had is kept in
  `sync.seen`, because an OLD copy on the card is something to send over, not a change made on the MPC — the
  first draft lacked it and read the card's stale copy as an edit after a take-in from the internal drive.
  Send writes the card's top-level `Kits\` (folder first, both via a `.~sm` name and renamed into place),
  moves a copy already there to `SM_TRASH`, and refuses a drive without Samples' marker. Get reads the card's
  `Kits\` and every drive's `MPC Documents\Programs` (where the MPC saves by default) and never writes there; the
  library copy goes to `Archive\` first, and a `-2` name-clash suffix is the MPC's, not a new kit. A program on
  the MPC named for a song the library has no kit of is offered as **Take in**. **The card's `Kits\` is skipped
  at the card's TOP LEVEL** by `mpcnorm.find_programs`/`find_packs` (`_skip_built`) and `MpcCard.scan`
  (`BUILT_KITS`) — only the top level, because a pack can have a folder called Kits. A kit renamed with its
  song (regenre moves the folder) is found again in the record **by fingerprint**. The builder is non-modal
  (`MainWindow._open_builder`), so the row click that opens it cannot open it twice; a built kit's "page" is
  its builder. The picker reads Samples' database through the `sample_db` / `samples_root` hooks and offers a
  pad its own type first from the registry's `voice` field (`types_for`), so Nigel's type list reaches it.
  `songcopies.SYNTHS` gained "MPC" and `layout.make_library` lays down `MPC\Songs`.
- **`sm/samples/`** — the Sample Manager 1.1's package, moved in. **The list of sample types is Nigel's,
  not the code's** (1.28, Nigel: *It would be ideal if I could manage this list instead of constantly
  changing the app*). `library/typereg.py` is the registry, same arrangement as genres.json and
  standards.json: `DEFAULT_TYPES` is only the start, and once
  `Samples\_Studio Manager\sample-types.json` exists **it** is the list. A type is a name, a two-letter
  `code`, a `group`, plain `words`, `short` forms, `no` words that rule it out, and the DRUMS-3 `voice` it
  fills when it fills one. **Its order is the matching order** — first match wins — so a narrow type must
  sit above the broad one it came out of (Rumble above Kick, Double bass above Bass); `shadowed()` finds an
  inversion and the dialog warns, which is how that very mistake was caught while 1.28 was written. **A
  spelled-out word beats a `short` form in the same name**: that is what makes `HHC_Synth_Stab_…` a stab
  (HHC is the pack's prefix) while `CHH_01` is still a closed hat — 310 samples in his library. `words` are
  plain, compiled by `phrase_rx` ("sub kick" → `sub ?kick(?:e?s)?`); **the plural has to cover -es** or
  "bass" misses a folder called Basses. `types.py` keeps only the *procedure* (name, then folders, then the
  hat refinements) and `types.version()` is the built-in version plus a print of the list, so **editing the
  list re-types the library by itself** — there is no RULES_VERSION to remember to bump. `ids.CODES`,
  `layout.DRUM_FOLDERS`/`TYPE_FOLDERS` and `naming.TYPE_DIRS` are all filled from the registry in place.
  **A code a sample ID has used is locked** (`db.codes_in_use`): numbers are never reused.
  **A sample ID's number is not four digits, it is AT LEAST four** (1.43.1). `ids.label` formats with
  `{num:04d}`, a MINIMUM width in Python, so minting never had a ceiling — `PC10000` is written and filed
  correctly. Three places that READ an ID back assumed exactly four and were wrong the day Nigel's Percussion
  crossed, 10 Dec 2026: 10,125, with 126 samples on seven-character IDs, every one from the MPC import, and
  Synth 1,119 away with twelve packs still to come. `studio.SAMPLE_ID` matched nothing (it took four digits
  and then wanted a separator where the fifth was), so a card file named after one lost its ID;
  `MainWindow._sid_of` tested `len == 6`, so Used in read "no song" and a song copy was made with no ID. The
  third is the one worth remembering: `Studio._stem` stripped `^[A-Z]{2}\d{4}` and turned
  `PC10125_FUN_PERC.WAV` into `5 FUN PERC` — **a wrong answer rather than a missing one**, matching no library
  file and saying nothing about why. Every one of them is `\d{4,}` now, and `mpc/card.py` went from `{3,5}`
  to `{3,}` so there is no second width to outgrow. `tests/test_sample_ids.py` drives all four with a real
  five-digit ID and checks they still refuse a song ID, a pattern ID and a song copy — widening the digits
  must not let `PG04` or `PCDR014` through, because `sample_by_path` would then place a line against the
  wrong thing entirely.
  `tests/samples/test_typereg.py` freezes every built-in code, because a code that changed hands would
  repoint IDs already written into card file names. `ui/typereg_dialog.py` is Settings › Sample types…
  (also on Library ▾), with a Preview that runs the edited list over the whole library before anything is
  kept. **The loop test is name-based and stays that way**: a WAV header's loop points mark a sampler's
  sustain loop, not a bar — all 54 files in his library that carry them are drum-machine one-shots, one of
  them looping 11 ms inside a 3.3-second file — and length is no better (2,031 one-shots are over 2 s and
  are pads and risers). The sample list has a sortable **Kind** column (1.28) and the Show filter moved to
  the toolbar; search takes `is:loop` / `is:oneshot`. **A sample type per DRUMS-2 voice**
  (1.27, Nigel: *I want sample categories for every voice in drum-2 standard*): Rumble, Rim, Shaker, Crash
  and Ride were added to `library/types.py`, with codes RU RM SH CR RD (`library/ids.py`) and card folders
  (`importer/naming.py`). **Hat, Cymbal and Tom stay as the general buckets** for a name that doesn't say
  which — the role Hat already had. **Tom is deliberately not split**: of 829 toms in Nigel's library only
  28 say high, mid or low, so three types would hold almost nothing; a tom's pitch is chosen when it goes
  into a kit row. **Rumble never claims a bare "rumble"** — it is a texture word that turns up on claps and
  drones, so only a kick-shaped phrase (sub kick, kick rumble) takes it. Bumping `types.RULES_VERSION` is
  what re-guesses the library; a type Nigel set by hand still wins. Checked against his real library before
  release: old rules vs new over all 54,109 samples changed exactly the 2,040 intended and nothing else. Additions only: `hooks` (a
  `SampleHooks`), `release(dev)` / `take_back()` / `may_close()` / `shutdown()` / `show_sample()` /
  `use_deluge()`, Used in, SMART LISTS In a song / In no song. **Keeping samples stays in Samples.** Set type
  gives the sample a new ID, so `_set_type` calls `_refresh_devices()` (the window holds its own `id_labels`)
  and `_offer_id_rename` offers to rename the copies on the card to it, through the pending tray.
  **The library original is never renamed** (Nigel, 2 Dec 2026): a sample's ID is the app's label on top of
  the file, not the file's name. `_build_library_root`'s selection restore must keep `samplesroot` in its
  list — LIBRARY is the one listing a retyped sample stays in, so it is the one that has to refill.
- **`sm/samples/mpc/`** — **TARGETS › MPC** (1.31, Nigel: *would it be possible to add mpc samples and kits to
  sample manager*; spec v1.30 section 28 is the plan). The samples half only; kits wait on bench checks 35–40.
  Of the MPC One's stores **only an SD card mounts writable in controller mode**, so the card is the route
  (its internal drive does appear — on his PC it is `F:`, carrying `MPC Documents`, `Features` and
  `Synths` — but it is never written to, and 1.41 reads projects from it) — and it is a plain drive, with no protocol at all. `card.py`:
  `MpcCard.open()` **refuses a drive without our marker** (`Samples/_Studio Manager/card.json`), because a drive
  letter in controller mode is no more proof than a ping was on the Deluge (`link.connect`); `claim()` writes it
  and is always asked for. **Everything the app writes is under `Samples/`** (`card.HOME`), so Akai's own
  projects and expansions
  are out of reach by a prefix check rather than by care, and `send()` raises on any rel outside it. Layout is
  the Deluge card's — `Samples/DRUMS/KICK/KK0046 Fun Kick.wav` — but **not its file names**: `naming.card_name`
  truncates and forces uppercase `.WAV` for the Deluge's sake and the MPC has no such limit, so `safe_name` keeps
  the ID label readable, which is what lets `sid_of` read the ID back. **Matching is by that ID, never by hashing
  the card** — fast on a big card, and it survives the MPC rewriting a file on load (bench check 38, open).
  `send()` copies beside the destination and renames into place, so a cable pulled mid-copy leaves no half file
  where the MPC would load it; `remove()` moves to `Samples/_Studio Manager/Trash/<date time>/` and never
  deletes. **1.31.0-1.31.1 wrote under `MPC/`** (`card.OLD_HOME`), which `open()` adopts and moves; the docs
  said `MPC/` until 1.46.1, three releases after the code stopped doing it.
  `ui/mpc_ui.py` is the window side (a mixin), with its own journal for Undo and no pending tray
  — there are no preset paths to rewrite. A card file whose ID is not in the library falls back to Unknown, never
  an invented type label, or it vanishes from a tree built out of the real type list.
  **The card is listed whole** (1.31.2, Nigel: *the MPC says there are zero on the card*): `scan()` walks the
  card, not just the app's folder, and everything outside it is **factory** — the MPC's own content, listed so
  the card is not reported as empty, typed by name through `stypes.guess` (Akai's `RnB-Kik-Deep1`,
  `RnB-Snr-Deep2` read correctly), shown as 🔒 Factory through `_origin`, and never written to or removed.
  `SKIP_DIRS` keeps `$RECYCLE.BIN`, `System Volume Information`, `[Previews]` and `Temporary Files` out.
  **Samples go in a top-level `Samples\` folder on the card** (Nigel: *I want to keep the samples folder
  generic*). The internal drive is NOT a target: on an MPC One it holds about 2 GB free and has Akai's own
  fixed layout (`MPC Documents\Samples`, `Programs`, `Tracks`); an SD card has no required layout, so one
  top-level folder is both findable (Browse › SD › Samples) and a prefix that bounds everything the app may
  touch. A card set up by 1.31.0–1.31.1 put the marker under `MPC\`; `open()` adopts and moves it.
  **His factory kits are `.xtd` with `_[TrackData]` folders, not `.xpm`** — the MPC 3 track format, with plain
  WAVs inside. That is a third possibility the spec's 28.5 did not weigh, and bench check 36 now has a strong
  prior. **Deluge wording must not leak onto an MPC list**: the "won't play on the Deluge" and "aren't 44.1 kHz"
  footers are suppressed for MPC titles, because they read as a fault in the file.
- **`sm/samples/mpc/getmpc.py`** — **Get from the MPC…** (1.32, Nigel: *on the MPC the sources are on the
  destination… would it make sense to keep the master copy in the app*, and then: all of it, so it can be used
  on the Deluge too). Same shape as the Deluge's factory import, with three differences the
  MPC forces. **Reading is not writing**: most of Akai's content is on the internal drive, which must never be
  written to, so an import reads from *places* — any drives or folders, no marker needed — while send and
  remove stay bound to the marked card. **The record is the round-trip guard**: `Record` maps card path →
  library path → audio identity in `_Studio Manager/mpc-imported.json`, and `_mpc_send` skips any sample whose
  audio is in it. Without it the app would write a second copy of Akai's own audio onto the same card under an
  ID name, which **ID matching cannot catch** because Akai's original carries no ID. **Duplicates are read
  once**: identity is compared against the library and against everything seen so far, as `getdevice.find_new`
  does, because Akai's kits share many of the same WAVs — the same kick in nine `_[TrackData]` folders is one
  library file and nine record lines. `CONTAINERS` groups one level deeper inside `Expansions`, `Splice` and
  `MPC Documents`, so each pack is seen, guessed and ticked on its own; `GUESS` is only a default and the plan
  lets every source be re-pointed. **A pack's tier is asked of its IDENTIFIER first, and only then of its
  name** (1.43, `pack_table` / `placed_kind`): Kits already records how each pack was acquired, keyed on
  `<identifier>` from Akai's `Expansion.xml`, so Samples reads that same table through the window's
  `kits_root` hook — one decision, two sections, and no way for them to disagree about one of twenty-one
  packs. `GUESS`, the word list, had put ten of Nigel's in the wrong tier, because every one of his packs is
  in `Expansions` and fourteen of them came with the instrument: **a name is never evidence of what a file
  is**, the same lesson `mpcnorm` learned three times. The word list stays as the fallback for a folder that
  declares nothing at all — a Splice pack, loose files, `MPC Documents` — and an unplaced pack goes there
  too, because `mpcsources` never invents an acquisition and this must not undo that. Factory lands in
  `Factory\MPC\…` (like `Factory\Deluge`), the rest under the vendor that sold them — `getmpc.VENDORS`
  maps a top-level folder that names a STORE rather than the instrument (`Splice`) to its own vendor folder and
  does not repeat it inside, so a Splice pack is `Paid\Splice\<pack>` and everything else is
  `<Paid|Free|User>\Akai\…` (1.32.1).
  `ui/mpc_import.py` is the dialog: **look** (walks for counts and sizes, opens nothing, so the numbers are on
  screen before any decision), **read** (opens each file for its identity — the slow part, on the shared job
  helper, stoppable), **keep**.
  **`_lib_by_sid` reads the database row by column and builds its own small dict** (1.31.1): a `sqlite3.Row` has
  no `.get()` and its `types` is a packed string, so 1.31.0 crashed on the first refresh with a non-empty
  library — and `_lib_rows`, the proper conversion, calls `info_from_row` per row, which is fine for a few
  hundred and not for fifty thousand on every refresh. **A UI harness with an empty library proves nothing about
  a loop over library rows**: that is why 1.31.0 shipped, and why `tests/samples/test_mpc_window.py` seeds the
  database first and reads back the IDs `refresh_view` assigns, rather than the ones the test wrote.
  **Two full-library reads were moved off the UI thread by caching them** (1.45). `_lib_by_sid` ran a
  `limit=10 ** 6` query on every call and `_mpc_list` calls it on every click of a tree node; `_build_library_root`
  ran three more on every rebuild of the left pane, and `_mpc_open` rebuilds it, so right-clicking a target ran
  all of them inline. Cheap on a small library, and not on Nigel's after the MPC import took it from 66,552
  sounds to 88,564 in an afternoon: `logs/frozen.txt` caught both stacks on 10 Dec 2026. Both are now cached on
  `_rows_gen`, the counter that already moves whenever the library's rows change, so nothing can go stale
  without it. `used_sample_ids()` is deliberately NOT cached with them — a song can start using a sample
  without the library changing at all, so the sids are cached and the intersection recomputed, which is set
  arithmetic rather than a query. The tests count calls to `query()` rather than reading the source.
  **The MPC is looked for on its own** (1.42.2, Nigel: *The MPC target says not looked for yet*).
  `_refresh` had `self._mpc_open()` inside `if self.card or self.syn:`, so a target with its own drive and
  its own marker was only sought when another instrument was there (the condition went in 1.46 with it) —
  with neither, the ordinary state, it never ran and TARGETS › MPC kept the words `_mpc_init` writes before
  anything has looked. `_mpc_open` is quiet and costs a stat per mountpoint when the card is absent, which
  is what it was built for, so it belongs outside every condition. `mpc_state` is only ever DISPLAYED in the
  no-card branch of `_mpc_tree`, which is why "not looked for yet" on screen means it never looked rather
  than that it looked and failed. `tests/samples/test_mpc_window.py` drives the real `_refresh` with
  `card = None`; nothing else could have caught it.
- **`sm/effects/mercuryx.py`** — **the Mercury X, read over USB** (1.72, spec 35). A device whose definition has
  `reads` gets **Read from pedal** (`ui.read_pedal` → `mercuryx.read_all` → `library.take_in`). **Only a Program Change
  and the Preset Request are ever sent** (`F0 00 02 10 <channel − 1> 02 01 25 F7` — NOT the 00 20 10 of older Meris pedals); the
  pedal has write and save commands and none is built, which `tests/test_mercuryx.py` reads the source for. The request
  returns the preset LOADED NOW, so each is chosen first and the reply's own number (byte 8) checked; the pedal goes
  back to the one it started on. **It ignores a request whose channel byte isn't its own** (1.72.2): the Setup Guide's 14
  is asked, then the factory 1, then the rest, and he is told when it is not 14. `PARAMS` is the one table for both the definition and `decode`: percent = byte/128 (127 is
  100), a list = byte × choices // 128, exact halves round UP as prEDITOR does, and the predelay time is a little-endian
  float in ms at p193-200. **A scale nobody has proven returns ""** (Prism's Lo cut beyond two points, a ratio past
  12:1, the tremolo's note division, spread and voice) — never estimate one; `SEEN` in the test is what the screen
  said. Modifiers, expression and the two favorite knobs are not decoded, but the raw bytes are kept with every preset.
  **Factory presets are kept as BYTES** in `Mercury X\Factory\factory.json` and decoded at each scan, so a control
  learnt later shows on presets already read; kind `"factory"`, IDs `MX-15`, `save()` refuses, and they are NOT in
  `every()`. A slot in 1-93 that stops matching the first read is his and goes to User; the maker's is kept. A preset
  he saved again on the pedal updates its User record in place (old bytes in `pedal.earlier`) unless he has edited the
  values here. **Never commit a whole preset: they are Meris's and this repo is public.** `when` takes a list.
- **The mixer's names are Setup Guide v3.5's since 1.72.1**, and a value is kept UNDER its channel's name
  (`cq_key`), so renaming a channel orphans what was saved. `devices.cq_carry` moves old values **by socket**: old MPC
  (IN 9+10) is SYNTAKT, old DELUGE (IN 7+8) is MPC. MPC means a different socket on each side, so it must never run
  twice: a saved mixer file is stamped `channels` (`CQ_LAYOUT`) and `cq_is_old` reads that. Rewire the desk again and
  this needs a new layout name and a new map from it, not an edit to these two.
- **`sm/effects/`** — **Effects** (1.62, spec section 30; Nigel, 14 Dec 2026: *I need a place to save settings
  for my outboard effects for each song*). **Records only — nothing is ever written to a pedal or the mixer** (his
  choice; since 1.72 a pedal can be READ, above); the Meraki's CCs are in its definition for a later version. `devices.py` holds the five built-in
  device DEFINITIONS (Julianna JU, Meraki MR, Slöer SL, Mercury X MX, CQ-18T CQ); his own in
  `Effects\_Studio Manager\Devices\<code>.json` **win for a code** and add new pedals with no release
  (Settings › Effects — devices…, `devices_ui.py`). A control is `key`, `name`, `kind` (knob · fader · switch ·
  number · onoff), `group`, `reach`, optional `cc`, `when` (shown only while another control holds a value — an
  FX unit's parameters belong to its model, and a hidden control's values are KEPT) and `grid` (the CQ's channel
  table). Values are strings as the box shows them — a knob is a clock position — and **an empty value is "not
  noted"**, printed as a box; the studio defaults are only what Setup Guide chapter 7 states, never a guess.
  `library.py` is the folder: `<Device>\Default\<code>000 STUDIO.json` (made at once if missing, never
  deleted), `<Device>\User\<code><nnn> <name>.json` (numbers via `idfile`, never reused) and
  `<Device>\Songs\<song label>\<song ID>.json`. **A song copy's ID is its file name and the card says only
  `"effects": {"MR": "song"}`** (or a user ID, or nothing = the default), which is what lets `regenre` and
  `songrename` carry the copies untouched: `songcopies.COPY_DIRS` has Effects, with the device folders read
  off the disk (`_effect_devices`) because the device list is his. A copy is FULL and keeps `from` and
  `from_values`, so `differs` (against the default now) and `default_moved` (the default has changed since the
  copy) are different questions. `deletion.MINE["Effects"]` is User and Songs only. The card's Effects lines
  (`card.fill_effects`, via `MainWindow.effects_lib`) replace the free-text CQ scene, which is now the CQ
  setting's `Scene`; `_save_fields` no longer writes `mix.cq_scene`, so an old card keeps what it had.
  `sheet.effects_page` prints every shown control, bold where it differs with the default in grey, L/R pairs on
  one line, and `_splits` moves the mixer to its own page rather than split it. `tests/test_effects.py`.
- **Device sharing** — the Deluge is used by one section at a time: `MainWindow.holders`,
  `take_device(dev, who)` / `give_device(dev, who)`. Taking pauses the Patches session's port; Samples holds
  it while open and hands it over via `release()` unless changes are pending. Songs' Read Deluge reads
  SONGS and then asks Patterns to read PATTERNS. The Syntakt was the second shared device until 1.46; the
  `dev` argument stays because the Take 5 and the Sub 37 are on the same Windows MIDI stack
  (see `sm/usb/driver.py`).

---

## Shared modules

- **`sm/trash.py`** — one name for what the app removes from the Deluge's card: `trash.NAME` = `SM_TRASH`.
  `trash.OLD` (`PM_TRASH` from Patterns, `DSM_TRASH` from Samples) **stays in every skip list for ever**, and
  `trash.is_trash(rel)` is the only way to match one — the two sections put theirs in different places (the card
  root, and under SAMPLES), so a hand-written prefix check misses one. **Nothing already on a card is moved**:
  this is deliberately not a migration, because moving a card's trash is the one operation that could lose a file
  Nigel still wanted. `tests/test_rules_1_23.py` reads the source and fails on a second name.
- **`sm/deletion.py`** — **the one place that takes something out of a library** (1.30, Nigel: *I need the
  ability to delete artifacts that i create, such as patches and songs, from the library*). Nothing is deleted:
  the file is moved to `<library>\_Studio Manager\Trash\<date time>\<path>`, **inside the folder every scanner
  and `sm/freshness.py` already skip**, so a deleted thing cannot come back as a source and a delete does not
  even make its section look stale (`tests/test_delete_section.py` asserts both, so a skip list that loses
  `marker.SKIP` fails rather than the library quietly refilling). The move is a rename within one library root,
  so a song folder of recordings costs nothing. Three rules, from Nigel's answers of 7 Dec 2026: **only what you
  made** (`MINE` — a synth's Sources\User and Sources\AI, Patterns' Imported and User, every library's Songs
  copies; `NEVER` locks the app's folders, Backups and Read; Factory, Paid and Free stay locked, and a locked
  path comes back on the plan *with its reason* rather than being dropped in silence); **Undo puts it back**
  (one record per run in `Studio\_Studio Manager\deletes.json`, newest first, and Undo never writes over
  something that is there again — the newer file wins); and **an ID is never freed** (nothing here touches
  ids.json or a `*_last` table, so PG04 can never come to mean a second song — the same rule `sm/regenre.py`
  keeps). `empty()` is the only code in the app that really deletes, and only when asked.
  `sm/ui/delete_dialog.py` is the one confirmation (a song's copies tickable, so a pattern or kit worth reusing
  stays) and History › Deleted; `do_delete` is what each section calls, and it marks every section whose folder
  was written. `db.forget_under(rel)` in Samples and Patches takes the rows out at once, so nothing is left to
  report as missing. The self-test deletes a song and undoes it, so the clean-PC job proves it on a real install.
- **`sm/marker.py`** — every library's own folder is `marker.NAME` = `_Studio Manager`. `marker.OLD` (the four
  old names) **stays in every skip list for ever**: a leftover folder from a PC that hasn't updated must never
  be read as a source — in Patches its index.json would come back as patches. `adopt()` never overwrites and
  never deletes.
- **`sm/migrations.py`** — every one-time move on Drive, in order, run from `MainWindow.rescan` before anything
  reads a library, and skipped entirely once `settings["migrations_done"]` is current. Each step is still
  idempotent, and a step that fails does not mark the work done. **Put any new one-time move here**, not in a
  section's start-up.
- **`sm/jsonsettings.py`** — `JsonSettings`, the shared settings.json loading and saving. A subclass says only
  its DEFAULTS, its folder and which key gets a default folder.
- **`sm/usb/sysex.py`** — one `Reassembler`, used by both MIDI inputs.
- **`sm/idfile.py`** — `ids.json` beside a library (`{key: ID}`, `{code: last}`), merged on save.
- **`sm/freshness.py`** — each section reads its folder on Rescan, so anything written while you were elsewhere
  was invisible. `MainWindow.watch` holds a Watch per section; `mark_stale(...)` is called by whatever writes
  into another section's folder, and `_check_freshness()` compares `freshness.signature(folder)` — files,
  bytes, newest date, skipping Backups/Archive/the library's own folder — on a background job, calling that
  section's Rescan only when it differs. `MainWindow.refresh_patterns_if_changed()` does the same for the
  pattern list the kit pages read.
- **`sm/ui/look.py`** — every colour, as a named token with a light and a dark value, and the palette, the one
  stylesheet, the icons and the row painting made from them. Ask for a token (`look.c("accent")`), or better, say
  what a widget is (`look.mark(w, tone="warn")`, `style.primary(button)`, `style.Panel("Sounds")`, `style.pane`, `style.form`); **never write a
  hex colour anywhere else**. `look.apply(app)` runs once from `sm/__main__.py` and follows Windows' light or dark.
  Anything that paints its own colours once registers with `look.on_change`. `RowDelegate.paint` runs for every
  cell in sight on every scroll: measure it if you touch it. `tests/test_look.py` checks the contrast of every
  pair and fails on a hex colour anywhere else (the printed sheets excepted). Presets' row shades are token names
  (`theme.paint(item, "in_lib")`). The old "no blue, no green" rule is gone (Nigel, 1 Jan 2027: *i don't have anything against blue, it was
  just the way it was used in some features*).
- **`sm/ui/style.py`** — the parts: title/muted/heading, `Panel`, `primary`, `rule`, `tree_head`, `table` +
  `remember_columns`, `pill`, `Stars`, `plural`, `friendly`, `ui_get`/`ui_set`. Toolbar order = actions, Reload
  library, search, ?, Save as smart list, spacer, device state; History and Help only on the rail; left pane
  LIBRARY / SOURCES or STATUS / TARGETS / (CRATES) / SMART LISTS with counts.
- **`sm/ui/`** — `main_window` (no file logic), `card` (CardView), `dialogs`, `jobs` (the one background-job
  helper; every section uses it).
- **`sm/regenre.py`** — a song's ID says its genre, so changing the genre renames the song. `plan()` lists every
  rename without touching anything — the folder, the card and its fields, files named after the old ID, and the
  song-copy folders in each library (`sm/songcopies.py`) — and `run()` refuses a plan with problems and does the
  song's own folder last. The old number is never freed. **Where a song's copies live is `songcopies.copy_dirs`
  since 1.30**, because the copy folder is named after the SONG (`Patterns\Songs\PG04 Ember Gate`) while
  regenre looked for the bare ID (`Patterns\Songs\PG04`) — so 1.1–1.29 renamed nothing in any library, and its
  tests passed because they built bare-ID folders. Same trap as the 1.18.1 port test. `copy_dirs` matches the ID
  at the start of the name up to a separator, and the folder is renamed the way the files inside it are.
- **`sm/recordings.py`** — a song's Recordings and `RecPlayer`. **`sm/sheet.py`** — the song sheet PDF.
  **`sm/search.py`** — filters and smart lists. **`sm/logs.py`** — the one log file; loggers are named
  `sm.<section>.*` so each line says where it came from. **`sm/retire.py`** — 1.0's one-time tidy.
- **`sm/updater.py`** — self-update from GitHub releases. Windows cannot replace a running executable, so
  `run_installer` goes through `cmd /c ping … & Setup` to start Setup after the app is gone, and passes `/LOG`.
  `update()` records `update_pending`, and `start()` says plainly when an update didn't take.
- **`sm/selftest.py`** — `StudioManager.exe --selftest <folder>`.

---

## Rules

- **Songs writes only to `Studio\Songs`** — except a song copy of a song, which also writes the new song's
  copies into each library's Songs folder. Songs never writes the synths, and the Deluge only through Sync,
  which changes names in a song file and nothing else (`deluge.write_song`).
- **Never rename or move anything in `Studio\Songs` that the app didn't make.**
- **Nothing is ever deleted except by `deletion.empty()`, and only when Nigel asks.** Every other removal from a
  library goes through `sm/deletion.py` — plan, confirm, move to that library's own trash, record, Undo. No
  section may call `os.remove`, `shutil.rmtree` or `os.rmdir` on a library file of its own accord; Patches'
  `Delete user source…` did (an rmtree leaning on Google Drive's trash) and was folded in at 1.30.
- Each section writes its own library exactly as its old app did, under that app's rules: Patches writes
  `Studio\Patches` and the synths, Patterns writes the Deluge's PATTERNS and feedback.json, Samples writes
  `Studio\Samples`, the Deluge's card and the MPC.
- **The Sub 37 is written only through `sub37send.send_preset`**: it reads the slot first (so there is always a
  backup), sends, reads back and compares. Randomize and Audition use the edit buffer only and store nothing.
  The app never writes without naming the sound in the slot and asking.
- **The Take 5 is written only through `take5send.send_program`**, under the same rule, with one difference: a
  Program Data Dump carries its own bank and slot, so the app writes where it was told and reads that slot back
  **by number** — there is nothing to have selected on the synth. It refuses a slot it could not read first, and
  refuses U16-16 (Basic Program) outright.
- **A kit file's format string is the file's own name for itself**, like a pattern's. The Deluge's is
  `studio-manager-deluge-kit`. `studio-manager-syntakt-kit` is still recognised (1.26, kept in 1.46), only so a kit.json
  left on Drive is listed with a reason rather than half-read; nothing writes one.
- **Kits writes into `Songs\<song ID>`** as well as its sources, which is what Read kits from the Deluge does.
  `layout.ADDED_TO` names the *sources* the app adds to, and a song's own kits are not a source. Nothing in a
  Songs folder is ever overwritten: each read is stamped and kept, and a kit keeps the ID its kit.json holds.
- Bump `sm/__init__.py` `__version__` for each release. **`RELEASE_NOTES.txt` holds only the release being made** — the whole file goes into the GitHub release body — and the same text is prepended to `CHANGELOG.txt`, which keeps every release newest first.
- After each release, put **a source zip only** (`git archive`, named `Studio Manager X.Y.Z - source.zip`) in
  Google Drive at Studio → Software → Studio Manager, and move the previous one into its Archive subfolder.
  **The Setup .exe does NOT go on Drive** (Nigel, 10 Dec 2026). It used to, and that rule alone built 126
  installers and 5.56 GB across the five apps' archives — 96% of everything under `Studio\Software`, against
  240 MB for all the source zips, spec PDFs and bench captures put together. Every one of the 126 was checked
  against GitHub before they were deleted and every one was there, which is the point: **the GitHub release is
  the installer's record**, the updater pulls from it, and a second copy on Drive was only ever a second copy.
  It was also not a rule Claude could keep — the Drive connector caps an upload at about 7 MB and an installer
  is 49 MB, so Drive's newest was stuck at 1.32.1 while the app was on 1.43.1. The source zip stays because it
  is ~1 MB, it is the one artefact that is readable without a toolchain, and the archive of them is useful
  history.
- **A bench test for Nigel installs nothing: the Python standard library only, never `pip`** (23 Dec 2026: *this keeps
  happening with new bench tests*). His PC has no C++ compiler and his Python can be newer than a package's Windows
  wheels, so `python-rtmidi` tries to compile and fails. MIDI goes through winmm.dll by ctypes: `WinMMIn` from
  `sm/usb/winmm_in.py`, with a matching output, as in Drive's `Mercury X Bench Test/mercuryx_bench.py`.
- **Test the UI offscreen (`QT_QPA_PLATFORM=offscreen`) and look at the screenshots before pushing.**
- **A test that waits on a background job waits on the CLOCK, not on a count of turns.** `tests/conftest.py`
  `pump_until(app, ready, seconds)` is the one way to do it. A bare `for _ in range(600): processEvents()`
  can finish all 600 turns before the worker thread has had any time at all — `processEvents` yields to Qt,
  not to Python's scheduler — so it passes or fails on how warm the interpreter happens to be. The 1.34.3
  genres test and the 1.41 projects tests passed only because another file ran ahead of them and lost that
  race on their behalf; run on their own they failed, and had done since they were written.
- **A test that builds a fake file builds a REAL one.** `tests/kits/conftest.py` `mpc_program()` writes the
  three containers Nigel has; the rename tests wrote `b"program"` until 1.42, which tested nothing but the
  error path once `plan` started reading each program. Same shape as 1.34.2's `seps_for`.
- **Four unused names are deliberate and must stay** (1.46.1, when the dead-code sweep ran). A sweep that
  removes them is wrong twice over, so the reasons are here rather than in four comments:
  - `sm/usb/winmm_in.py` `_callback(self, h, msg, inst, p1, p2)` — **`p2` is the Windows driver's callback
    signature**. The OS calls this with a fixed argument count; dropping the parameter breaks MIDI input,
    and it would break it from the driver's thread where nothing would say why.
  - `sm/kits/ui/kitview.py` `KitView.__init__`'s **`patterns_fn`** — `kits/ui/main_window.py` passes
    `patterns_fn=self._patterns_for` and `KitView` stores `kits_fn` and `root_fn` but not this one, so the
    kit page is handed a way to read the pattern list and drops it. That is a **missing feature, not dead
    code** (`MainWindow.refresh_patterns_if_changed()` exists for "the pattern list the kit pages read"),
    and removing the parameter would lock the gap in permanently.
  - `sm/samples/ui/main_window.py` `_list_card(rels, title, show_dir=False)` — **three callers pass
    `show_dir=True`** (Unused on the card, Won't play on the Deluge, and Tags' copy of the first) and the
    body never reads it; it always shows `bottom_folder(r)`. Same shape: a gap, not a leftover. Those are
    exactly the lists where the whole folder is what tells two same-named files apart.
  - `sm/patches/library/formats.py` `read_file(data, path, synth_hint)` — **vestigial but harmless**. Three
    callers pass the synth their folder implies; the function does not need it, because a `.syx` is
    identified from its manufacturer ID and everything else from its extension. Dropping it is a signature
    change across call sites and tests for no gain.
  Also kept: the three `# noqa: F401` imports in `sm/selftest.py` (`mido`, `soundfile`, `sounddevice`).
  They are the step that proves the INSTALLED app can load its sound and MIDI libraries, so an "unused
  import" there is the whole point. pyflakes does not honour `noqa`; flake8 does.
- **No class may define the same method twice** — Python keeps the last one and says nothing, so a second
  `def _startup` silently replaces the first. `tests/test_no_duplicate_methods.py` reads the whole source for
  it (1.28, after doing exactly that to Samples' start-up with every test still passing).
- `python -m pytest -q` must pass. `tests/patches`, `tests/patterns`, `tests/kits` and `tests/samples` are each
  section's own; `tests/test_*_section.py` are the joins. `conftest.make_studio` builds a small Studio and
  `seed_libraries` fills the test databases.
- `packaging` + `.github/workflows/build.yml`: build and test run side by side, then the installer is installed
  and self-tested on a clean Windows PC, then a GitHub release is published — so nothing ships unless the tests
  pass. Pushes that touch only markdown don't build.
