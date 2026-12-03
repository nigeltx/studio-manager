# How Studio Manager got here

CLAUDE.md says how the app works now. This says how it came to work that way, in order, with what Nigel
actually asked for. It is here so CLAUDE.md can stay short without the reasons being lost: when a decision
looks arbitrary, it is usually in this file with a date against it.

Anything that still constrains a change — a file format, a MIDI rule, a folder layout — belongs in CLAUDE.md,
not here. This file is the narrative.

## The shape of the app

- **0.1** The shell and the **Songs** section: song cards saying what a song is made of and how to set it up
  on every instrument. The other three apps (patch-manager, pattern-manager, sample-manager) still ran on
  their own.
- **0.3** (28 Nov 2026) — Nigel: *"Just remove prepare song. I will do it manually"*. Out went Prepare song,
  Set programs in the Deluge song, the run sheet and slot planning. He saves song sounds on the synths and
  sets the Deluge clips' programs by hand.
- **0.4 – 0.6** (29 Nov 2026) The three apps folded in as sections: Patches (`sm/patches`, from Patch Manager
  0.13.1), Patterns (`sm/patterns`, from Pattern Manager 0.3.5), Samples (`sm/samples`, from Sample Manager
  1.1). Each kept its own rules; only its imports and its updater changed.
- **1.0** (29 Nov 2026) The old apps retired (`sm/retire.py`), Settings/History/Help moved to the rail, sample
  and pattern IDs kept on Drive (`sm/idfile.py`), and the index files stopped being written. The old repos are
  archived.
- **1.0.1** Nigel's review: one name, one Deluge setting, one USB link, one log, one job helper, SMART LISTS
  with song counts in every section, a light refresh coming back to Songs, and the old apps' leftovers removed.
- **1.1** — Nigel: *"Patterns were intended to be a library of reusable patterns … not a pattern set
  manager"*. Patterns became a library of single patterns, the sets were retired, and song copies arrived in
  every section.

## The model

- **1.1.3** Genres moved into `genres.json`, editable in Settings › Genres…, with a code that IDs use locked.
- **1.10** AI became a source in every library (`Sources\AI\Claude`), and the Sub 37 became writable — Nigel:
  *"It is now ok to write the sub37"*.
- **1.12** (1 Dec 2026) Genres split into genre and sub-genre: a code's first letter is the genre, the second
  the sub-genre, so Psy › Chill is PC. Psybient PB became Psy › Ambient PA and Hard Techno TK became
  Techno › Hard TR; plain Trance folded into Psy › Trance, freeing TR. Neither renamed code was in use.
- **1.15** — Nigel: *"I need to change the genre of EL01 to HT01 (House Tech)"*. A song's ID says its genre,
  so changing the genre renames the song and everything named after it (`sm/regenre.py`).

## The Syntakt kits

- **1.3** (30 Nov 2026) Genre kits: one folder per kit, one Syntakt project called "Kits".
- **1.4** The bench test proved a whole pattern can be sent back as id 0x50 — what the Syntakt's own SYSEX
  SEND uses — carrying machines, values, track relations, FX track and the pattern name in one message.
- **1.5** Send demo: a drum pattern written into a kit's pattern as trigs, so a kit can be heard.
- **1.6 – 1.8** Building a kit from a recipe. 1.6 fitted the parameter bytes from Nigel's seven kits; 1.7 added
  the 17 that fitting could not reach; **1.8 replaced the lot with the sweep** — a control change per SYN-page
  knob, read at 0 and at 127, so the byte that moved is that knob's. 296 values across 40 machines, and
  everything the earlier work had proved came back identical.
- **1.14** (1 Dec 2026) — Nigel: *"Since kits can be made from samples, patches, or a combination, make Kits a
  separate item at the same level as samples and patches"*. Kits became its own section.
- **1.16** — *"how do i indicate to the app which syntakt slots are assigned to which genre"*: the kit page's
  Slot and genre section.
- **1.17** — *"I need the ability to make a pattern on the Syntakt and grab it as a kit"*: the machine table
  read backwards, so a pattern becomes a kit.json.
- **1.17.1** — *"how do i rename a kit"*. **1.17.2** — *"Other slots under syntakt in kits should also be under
  their genres"*: banks are named after the genres of the kits in them, instead of a fixed A/B/C.

## The look

- **1.2** Nigel's UI review: one look for every section, a standard toolbar order, counts in the left pane.
- **1.9** — *"remove the blue and green colors"*. **1.9.1** — *"The select a patch section is still blue. The
  rows in the lists alternate with blue. No blue"*: Fusion draws selected rows, striped rows and focus rings
  from the palette, so the app sets those four roles to neutral greys and nothing else.
- **1.13.1** — *"The background under Select a patch in patches is still blue"*: the greys themselves had more
  blue in them than red. Every grey is now a true grey, and a test fails on any colour that is not.

## The synths

- **1.10 – 1.11** The Sub 37: 164 parameters mapped at the bench and checked against all 256 presets of a real
  backup, then Randomize and Request a patch.
- **1.18** (1 Dec 2026) — Nigel: *"Same patch management as sub37"*. The Take 5: 126 of 131 published
  parameters mapped by a bench sweep, checked against all 384 factory programs. Five arp parameters could not
  be established and are never written. The stored ranges differ from the published ones in 42 places.

## Two days of a freeze (2 Dec 2026)

Worth reading as a whole, because the lesson cost six releases.

Nigel reported the Samples screen locking up. Three explanations followed, each a real bug, none of them his:

1. **1.18.1** tried to pick the Deluge's MIDI port pair by the number in the port's name — and that number is
   Windows' own count of the names it has used, not the Deluge's port. Port 1 sorted last, port 2 (which
   answers a ping and nothing else) was chosen, and the first file read hung. **1.18.2** fixed it, and added
   the rule that a ping is never proof.
2. **1.18.3** found reads were asking for 512 bytes at a time — hundreds of round trips for one song — and
   raised it to 4,096.
3. The symptom survived both.

**1.18.4** added a watchdog over the work; it stayed silent, because the work was fine. **1.18.5** added one
over the window; it stayed silent too. **1.18.6** worked out why both were silent: they were written in
Python, and a native call holding the interpreter lock stops every Python thread in the app, so nothing can
write a log line. It used `faulthandler`, whose timer is a C thread, and wrote every thread's stack to
`logs/frozen.txt`.

That file named the cause on the first freeze after it shipped: one thread sending to the Deluge while
another opened the Syntakt's input port. Windows serialises opening a port against I/O on any port, and
python-rtmidi's send does not release the interpreter lock, so the whole app stopped. **1.18.7** put every
port open, close, send and enumeration behind one lock.

The lesson, recorded because it will recur: when the evidence and the reasoning disagree, the reasoning is
missing something — reach for a diagnostic that cannot be fooled, and reach for it earlier than feels
necessary. The 64 KB threshold chosen for "log big reads" also hid the three files at the centre of it, which
is why the logs kept coming back empty.

## The clean-up (1.19.1)

Nigel: *"there has been a ton of work on the app, most incremental. It is time for a clean up"*. Asked how far
to take it, he chose dead weight and the start-up migrations, the documentation, and de-duplicating shared
code, but not splitting the big windows.

- Five one-time moves had each been wired in wherever was convenient, so every launch walked Drive five times
  to find nothing to do — and three of them sat in the Patterns window's own start-up, so on a PC that already
  had a Studio they did not run until that section was first opened, although Songs reads that folder at
  start-up. They are all in `sm/migrations.py` now, run once and then skipped entirely.
- `index.write()` in both Patches and Samples had no caller: 1.0 stopped writing index files, and only the
  tests kept the code alive. It and the package `__version__` constants it stamped are gone.
- Three identical `Settings` classes became one base, and two identical SysEx `Reassembler` classes became
  one.
- CLAUDE.md was reorganised into how the app works now, and this file took the story.

## 1.19.2 — a renamed sample ID shows everywhere (2 December 2026)

> *when i rename sample ids, the name is not refreshed on the list, nor is it changed in the song card*

Two faults behind one symptom, and worth separating because only one of them was shallow.

The **list** was shallow: setting a type gives the sample a new ID at once (`db.assign_ids`), but the Samples
window keeps its own `id_labels` for the list and the left pane and never asked for them again. One listing
was worse than the rest — `_build_library_root` restores the tree selection only for certain kinds, and
`samplesroot` (LIBRARY, every sample) was not among them, so the one list a retyped sample stays in was the
one list that never refilled itself. Both one-liners, and the offscreen check is what showed the second: the
labels were right and the table still wasn't.

The **song card** was not shallow. A sample line held `{"id", "path"}` and nothing to say which sound it is,
so a changed ID could not be followed — the card simply went on naming a sample that no longer existed.
Patches met this in 0.4 and answered it by keeping the patch's `hash` on the sound line; samples got the
same, `Studio.follow_sample_ids` beside `follow_ids`, run from `read_libraries` so it happens on the way back
into Songs. Lines written before this release have nothing to follow by, so they are matched on the file name
with the old ID stripped off — the card's copy is named `<ID> <the library stem>`, which makes that exact.

Nigel's instruction was that the files must follow too — *when a sample gets renamed, the samples on file,
including the deluge, must be renamed* — with one limit, asked for directly: **the library original keeps its
own name**. A sample's ID is the app's label on top of the file, not the file's name, and `Studio\Samples` is
still never written except by new reads. So the card's copies are renamed, through the pending tray, which
rewrites every kit, synth and song byte-exactly; the library is left alone.

Also fixed while in there: `CHANGELOG.txt` had never received 1.19.1's entry, which went only into
`RELEASE_NOTES.txt` and would have been lost when this release overwrote it.
