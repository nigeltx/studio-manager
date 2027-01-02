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

## The Syntakt kits, and why they were removed

- **1.3 – 1.19** The Syntakt side grew into the largest thing in the app. A bench sweep in November 2026
  established 296 parameter values across 40 of the 45 machines; `recipe.py` held the table; thirteen genre
  kits were designed from it with a guide PDF each; Send kit wrote one to the synth, Send demo wrote a drum
  pattern into its pattern as trigs, and Grab from the Syntakt read one back as a recipe.
- **1.26** (3 Dec 2026) Nigel: *"Remove the syntakt kits functionality and data from app completely. Because
  you can't hear, they are not turning out as expected."*

  He is right, and the reason deserves recording plainly rather than softened. Designing a kit meant choosing
  machines and parameter values out of a table. Claude cannot hear, so nothing in that loop could judge the
  result as a sound — only as a plausible set of numbers. Everything downstream was built carefully on top of
  a step that was guesswork, and thirteen kits is a lot of guessing. The bench work was real and the SysEx
  findings were correct; what was wrong was the belief that correct parameters add up to a good kit.

  Removed: the thirteen genre kits and their guides, `recipe.py`, `syntaktkits.py`, `demo.py`, `ui/grab.py`,
  `sm/data/kits`, the A01–H16 slot and bank scheme, every Elektron SysEx path, the genre-to-kit table, and the
  Syntakt Kits drum standard (its only writer was Send demo). The Syntakt kit folders on Drive went to the
  bin at the same time, his own `F01 HT House Tech` included, at his request.

  Kept: Samples still sends samples to the Syntakt's +Drive — those are samples, not kits. And the bench
  facts are still written down in spec v1.25 section 18, which is where to look before anyone does this
  again.

  What replaced it: nothing, deliberately. Kits is a Deluge-only section where Nigel programs a kit on the
  instrument and the app reads it (1.25). **The app does not design kits any more, and that is the point.**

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

## 1.20 — drum mapping standards (3 December 2026)

> *How hard would it be to save a drum mapping for a given device, like the Syntakt or another drum machine, so
> that kits on those machines don't need the exact drum2 layout*

It took four messages to find out what was being asked, and each one made the job smaller.

My first answer was about saving a map **on** each kit, and was corrected: *I was thinking of the software
mapping of patterns to device drum kits, not actually on the device.* The second framed it as a per-kit voice
grid, and was corrected again: *I was thinking like a standard like drum2 and GM, so each pattern would have a
specific mapping that needs to be specified.* That is the one that mattered, because it was describing
something the code already half had — `LAYOUTS` was a registry of named layouts, a pattern already declared
which one it was in, and General MIDI was already present as a one-way import map buried in `midifile.py`. The
work was to make that real rather than to build something new. Then: *a pattern may have multiple devices, so
each pattern has one or more translation standards* — and when asked whether that meant voices split across
devices at once or the same drums on whichever device you send to, the answer was the second, which removed
per-voice device assignment, multi-device sends and any change to the step view.

The lesson is the one from the freeze, in a happier register: asking which of two readings is meant costs one
message, and building the wrong one costs a release. Three of my four estimates were wrong before the question
was understood, and each was wrong in the direction of more work.

Two details came from Nigel and are now rules. *Kick 2 would be the rumble slot* — so GM has no home for it,
because GM's two bass drums are alternates rather than a kick and a sub, and the row is relabelled **Kick 2
(rumble)** so that the gap reads as a decision instead of an omission. And *I may have gm kits on my gear*,
which made GM1 a genuine send target rather than import-only, and meant it needed a `base` note so its map can
also be a Deluge kit's row order.

On finger drumming, asked in passing: there is no standard to adopt. The one established drum map is General
MIDI; the 4×4 pad arrangement everything uses is GM underneath; and the layouts finger drummers actually play
are personal, published under their authors' names, and deliberately break one-voice-one-position by putting a
kick on two pads. It is also an *input* question, and nothing in this app records a played pattern. So it is
out, for a reason rather than for difficulty.

> *I would need a card to help make the mapping obvious and easy* … *printing the mappings is important*

Hence the card, which is the feature rather than its documentation: voices against standards, each cell in the
device's own words, the selected pattern's voices marked and its losses in amber — and the same grid as a PDF
for the desk with the PC off.

## 1.21 — the MPC comes back, and one pattern needs two files (3 December 2026)

The MPC One G2 returned to the rig as the drum machine, wired so the Deluge sequences it and the Syntakt keeps
its own duty. Nigel's reading of what that needed was the right one and shorter than mine:

> *I don't think there is anything to do. I have already wired it up. All I need to do is use GM patterns from
> the Deluge to play whatever kit I want on the MPC*

That is exactly what 1.20's "Send drums to the Deluge as → GM1" is for, so the answer was indeed nothing to
build — until the next question:

> *How are the patterns sent to the deluge differentiated by configuration, such as the same pattern for both
> DRUMS-2 and GM1*

They were not. Running it rather than reading it showed three failures, all from one cause. `target_path` took
no standard, so both versions of a pattern wanted the same file; and the hash the plan compared was the
pattern's own, taken from its own rows, while the file on the card held the target's rows and hashed to
something else. So sending as GM1 over the DRUMS-2 file reported **up to date** and wrote nothing — the silent
one, and the worst. Sending the other way read the app's own file as one of Nigel's and **blocked** it. The
grid called a translated file **yours**. Undo compared the same wrong hash and would have skipped every line of
a translated send.

The fix is one idea: a pattern's identity on the card is the hash of **the file being written**, not of the
pattern in its own rows (`model.translated_hash`, with `all_translated_hashes` as the table behind `match()`,
old revisions and `ours_hashes`). It needs no change to the file format, because the translation is
deterministic — the hash can be worked out without writing anything, and a test proves it equals the real round
trip for every standard in both directions.

Where the second file goes was Nigel's call, given three options:

> **Standard in the name** — `PCDR014 Drums GM1.XML` beside `PCDR014 Drums.XML`, same folder

A pattern sent in its own standard keeps the name it has always had, so nothing already on his card is renamed,
and a file 1.20 left at the plain name is renamed to its proper one by the next send rather than needing a
clean-up.

The lesson here is narrower than 1.20's and worth keeping: **the behaviour was wrong in a direction no test
covered, because every test sent in one standard.** Three minutes of running the real call with two standards
found what reading the code had not.

## 1.22 — one send, every standard (3 December 2026)

1.21 was an hour old when its shape showed a gap. Asked whether he would have to send twice, the answer was
yes — and that the setting is sticky, so leaving it on GM1 would keep the MPC's files current while the
Syntakt's quietly fell behind on anything he revised. Offered the fix rather than built on spec:

> *yes, make it multi-select and default to GM1*

So "Send drums to the Deluge as" is a row of tick boxes and `make_plan` takes a list. The structure that made
it small was already there from 1.21: the plan loop was per pattern, and the only change needed was to make it
per **(pattern, standard, file)** — because by then a file's identity was already worked out from the standard
it is written in rather than from the pattern. Deduplication falls out of the same fact: two ticks that name
the same file are one job, so ticking both "each pattern's own" and DRUMS-2 plans a DRUMS-2 pattern once.

GM1 is the default because the MPC is now the drum machine. That is a change in what an untouched install does,
and it is deliberate; a 1.20 setting is carried over, so a chosen standard stays chosen.

One bug, caught by the tests in seconds and worth recording because it will recur: naming the parameter
`standards` shadowed the `standards` registry module inside `make_plan`. The module is imported as `S` in that
file now, with a comment saying why.

## 1.22.1 — the window hadn't caught up (3 December 2026)

> *where does it show that i have two or more files on the deluge for the same pattern?*

Nowhere, and that question found a bug I had shipped twice. `deluge_files_for` matched a card file by the
pattern's own hash, which was right while a pattern had exactly one file and wrong the moment 1.21 gave it two:
the GM1 file was invisible in the inspector, and a pattern sent **only** in GM1 read "Not on the Deluge. Send to
Deluge copies it." — while the dot in the list, which goes through `match()` and was fixed in 1.21, said it was
there. The two halves of the window disagreed and the wrong half was the one with a sentence in it.

The lesson is the same shape as 1.21's and worth saying twice: when identity stops being one-to-one, every
place that assumes one-to-one is now wrong, and the ones that *look* right are the ones that silently show the
first match. Grep for the old identity, not for the new feature. Three call sites here — inspector, list column,
TARGETS list — and only the first was broken; the other two were merely silent, which is its own kind of wrong.

## 1.23 — a design review, and the five things it found (3 December 2026)

> *review the specs for design consistency, ease of use, correctness, ease of maintenance, and ease of adding
> features*

The spec was brought up to 1.22 first, then read against this file and CLAUDE.md. The review found six things;
Nigel took the first five and held the sixth.

Three of the five were faults the previous three releases had introduced that same afternoon, which is the part
worth remembering. Each came from the same shape of mistake: **when identity stops being one-to-one, every
place that assumed one-to-one is now wrong, and the ones that look right are the ones that silently show the
first match.** 1.21 gave a pattern more than one file on the card. The send was fixed, then the grid, then the
inspector — and search was still answering "on the Deluge" with one state per pattern, so the question Nigel
would actually ask every day (*what is the MPC still waiting for?*) had no answer at all.

The five:

1. **Search knows about the second file.** `missing` and `in:<standard>`, and a smart list. `search.run` takes
   the standards each pattern is on the card in and the standards a send would write.
2. **What a pattern suits is derived, not stored.** The review first said the `standards` field was never read;
   that was wrong — `check_pattern` verifies it when a pattern is saved, which is a real guard on what Claude
   writes. What was missing is that nobody could *see* it. `model.fits(p)` works it out from the registry as it
   stands, and the inspector shows it. The stored claim stays as Claude's declaration.
3. **One trash name.** `SM_TRASH`, with `PM_TRASH` and `DSM_TRASH` read for ever and skipped for ever.
   Deliberately **not** a migration: moving a card's trash is the one operation that could lose a file.
4. **The card says what it can do with each standard.** `KINDS` has four entries — rows, notes, tracks, pads —
   and only a Deluge kit can be written. `tracks` has one writer (the Syntakt demo) and `pads` has none, so the
   card was quietly inviting a column the app could never send to.
5. **Two rules that read the source.** No card file compared against `p.hash`; one trash name written. The
   second found a stale comment the moment it was written, which is exactly the point of it.

Held back, at Nigel's choice: **one card abstraction shared by Patterns and Samples.** Both sit on the same
`sm/usb/link.py` and duplicate everything above it — two safe-write paths, two journals, two undo stacks, and
two different experiences for writing the same SD card. It collapses a lot, and it wants a release with nothing
else in it.

## 1.24 — the MPC, and two facts that had to be looked up (3 December 2026)

> *Apparently Akai is now defaulting to chromatic c1 mapping*

That one line undid the advice given a few hours earlier. The morning's answer — set the send standard to GM1
and a stock MPC kit will play — rested on the old Classic MPC pad map, whose note *numbers* are General MIDI's.
Akai changed the default to **chromatic C1**: pad A01 is note 36 and the pads run chromatically up. GM notes
still arrive, but they land on pads by position rather than by sound, so a GM1 pattern plays a stock kit in the
wrong order.

The useful half of that: **a pad and a note are now the same thing**, so the MPC is a `notes` standard, not a
`pads` one — and a `notes` standard with a base note is already sendable. The thing the 1.23 review had called
out as a gap (`pads` has no writer, so the card invites a column the app can't write to) turned out not to
block the MPC at all.

Then the condition that decided the shape of it:

> *As long as this works with the built-in MPC kits. My goal is to produce a pattern in Studio Manager, load it
> on the Deluge for sequencing, then just play it without having to touch the MPC*

A first attempt had the standard in DRUMS-2's own order — kick A01, rumble A02, snare A03 — which is tidy, puts
every voice on a pad, and **requires laying out the kit by hand**. That is the one thing he had just ruled out,
and it was caught before it shipped only because he stopped the build to say so. The second lookup settled it:
Akai's factory kits put kick, snare, closed hat and open hat on A01–A04, the clap usually A05 and a cymbal often
A08, and agree on nothing else.

So `MPC Factory` places six voices and leaves twelve unplaced with a reason. Offered three ways round that —
ship both standards, ship the factory-safe one only, ship the full one only — he chose **factory-safe only**:
the promise is that a stock kit plays, and a send names on its line exactly what the MPC will not play.

`DEFAULT_SENDS` changed from GM1 to MPC Factory for the same reason the whole release exists. A default chosen
from an assumption about hardware is worth as much as the assumption.

The lesson, and it is the Syntakt's and the Take 5's lesson again in a third costume: **look up how the device
actually behaves before building the thing that talks to it.** Both facts here took one search each. The first
cost a wrong answer that stood for an afternoon; the second was caught only by Nigel interrupting a build.

## 1.24.1 — a message that sent him the wrong way (3 December 2026)

A screenshot, and one line: the Deluge wouldn't read, and the dialog said *The Deluge needs Community
Firmware 1.3 or later*. His Deluge had been serving files all week.

The log told the story the dialog could not. The Deluge last answered at 13:35:45 and every attempt after it
failed at `link.connect()` — including one at 14:59, before 1.24 was installed, so none of the day's releases
had caused it. `frozen.txt` was a red herring: it is append-only and its two stack dumps were both from
2 December, before the lock.

The wording was the real fault, and the shape of it is worth keeping. `connect()` collected a `problems` list
as it tried each port pair, and read an **empty** list as *no fault found, therefore the firmware must be too
old*. But empty does not mean nothing was wrong; it means nothing **complained**. The ports were found, they
opened, and no ping ever came back — a Deluge that is off, asleep, or on a charge-only cable. The one
explanation the message gave was the one that could not be true for an instrument the app had read an hour
earlier.

Worse, a failed connect wrote nothing to the log at all, while a successful one wrote which pair it chose.
That is backwards: success needs no evidence. It now logs the pairs tried and every MIDI port name the PC is
showing, which is the single line that would have shortened the six-release hunt of 1.18.

The general lesson, and it has now been paid for twice: **an error message is a diagnosis, and a diagnosis
from an empty list is a guess.** When the app has nothing specific to say, it should say what it saw and what
it tried, not pick the most technical-sounding cause.

Shipped alongside: two places still described the printed mapping card as a one-page PDF, which stopped being
true when the fifth standard arrived.

---

## 1.30 — being able to take something out again (7 Dec 2026)

Nigel: *I need the ability to delete artifacts that i create, such as patches and songs, from the library.*

Every section's rules said the opposite, and for a good reason: the libraries on Drive are the only copy of
his work, so "the library is never written except new reads" and "never delete a card file" had been true
since the apps that became these sections. The question was not whether to allow it but what *delete* should
mean here, so he was asked three things, and his answers are the design:

- **Where the files go** — a Trash folder in the library, with Undo, over a plain Windows delete that would
  have leant on Google Drive's own 30 days. The trash lives at `<library>\_Studio Manager\Trash\<date time>\`,
  which costs nothing to make safe: that folder is already in every scanner's skip list and behind
  `freshness.py`'s `_` prefix, so a deleted thing cannot be read back as a source and a delete doesn't even
  register as the library having changed. The move is a rename inside one library root, so a song folder full
  of recordings moves instantly.
- **What may go** — only what he made. Factory, Paid and Free stay locked. A locked path is *not* quietly
  dropped from the plan: it comes back under "Left alone" with its reason, because a delete that silently
  does less than you asked is worse than one that explains itself.
- **A song's copies** — listed and tickable, rather than always taken or always left, so the song can go while
  a pattern or a kit worth reusing stays.

Two rules were kept from elsewhere rather than invented. **An ID is never freed** — nothing in the delete path
touches ids.json or a `*_last` table, so PG04 stays used after the song is gone, exactly as Change genre keeps
the old number used. And **Undo never overwrites**: if something is at the path again, it is newer than what is
in the trash, so it wins and the record says what was left behind.

`empty()` is now the only code in the app that really deletes anything, and only when asked.

### What the survey turned up

Patches already had a delete, and it was the wrong shape: `Delete user source…` called `shutil.rmtree` on a
User pack and told you to look in Google Drive's trash, behind a type-the-name-to-confirm box. It covered one
case out of five, it could not be undone in the app, and the confirmation was friction standing in for safety.
It is gone, folded into the one path, and it now covers AI sources too.

The second find was worse and had nothing to do with deleting. **Change genre had been renaming nothing in any
library since 1.1.** `regenre._copy_dirs` looked for a song's copies at `Patterns\Songs\PG04`, the bare ID,
while every library names that folder after the song — `Patterns\Songs\PG04 Ember Gate` — because
`songcopy.folder_for` and its three equivalents keep any existing folder whose name merely *starts* with the
ID. So the plan found no copies, said so by showing none, and renamed only the song's own folder.

Its tests passed because they built the folders with bare-ID names. **That is the 1.18.1 port-name trap
again**: a test that constructs its fixtures the way the code expects rather than the way the app writes them
can only ever confirm the code's own assumption. The rule already in CLAUDE.md for MIDI port names — use the
real ones, enumeration numbers and all — is a general rule, and this is the second time it has been paid for.
Where a song's copies live is now one shared function in `sm/songcopies.py`, used by both the rename and the
delete, matching the ID up to a separator so `PG041 Other` is left alone.

### Proving it

The engine has its own tests, and the locks are parametrised over every area of every library so a new source
type cannot quietly become deletable. One test asserts that the trash sits inside what the scanners skip, and
another that `freshness.signature` does not see it — those two are the difference between a safe feature and
one that refills the library behind you, so they fail loudly rather than leaving it to be noticed.

The self-test now deletes a song, undoes it and empties the trash, which means the clean-PC job proves the one
operation that takes files out of a library on a real install before the release is published.

---

## 1.31 — the MPC as a third target (7 Dec 2026)

Nigel: *would it be possible to add mpc samples and kits to sample manager.* He chose to have the plan written
into the spec first and built after reading it (Section 28 of v1.30), and then said go for the samples half.

**It is the simplest device the app has.** The Deluge is reached through Community Firmware's SysEx file
commands, a block at a time, every block a round trip. The Syntakt is an Elektron protocol with slots and a
footer in its own message. The MPC is a drive letter with folders on it, because of a chain of Akai facts:
the One's internal drive never appears on a computer, content has to arrive on removable storage, and of the
two kinds it takes **only an SD card mounts in controller mode** — a USB stick does not. So there is no
protocol at all to write, and the whole target is file copying.

That simplicity is the trap. **A drive letter is not proof of what is on the end of it**, any more than a ping
was proof of the right Deluge port in 1.18.1. In controller mode the card appears and disappears with the
cable, and Windows reuses letters freely — the same letter could be a phone, a camera or the Deluge's own card
the next time the app looks. So a drive is ours only once it carries our marker, `claim()` is always asked for,
and everything the app writes lives under a single `MPC/` folder, which puts Akai's own projects and expansions
out of reach by a prefix check rather than by care.

Two smaller decisions worth the note. **Names are not the Deluge's.** The layout is the Deluge card's, so one
habit covers both instruments, but `naming.card_name` truncates and uppercases for the Deluge's sake and the
MPC has no such limit — so the ID label is kept as it reads. That is also what makes the second decision work:
**samples are matched to the library by the ID in the file name, not by hashing the card.** It is quick on a
card of tens of thousands of files, and it sidesteps bench check 38, which asks whether the MPC rewrites a WAV
when it loads one. Hashing would have made the answer to that check load-bearing before anyone knew it.

The kits half is not built and is not guessed. Akai moved program files to JSON under the same `.xpm` extension
in MPC Series 3.9, so the format depends on firmware, and the only honest route is the one the Syntakt, Sub 37
and Take 5 all took: derive it from a real file off the real instrument, then prove it by writing one back.

A small thing the first screenshot caught: a card file whose ID is not in the library was given a type label
invented from its folder name, which matched nothing in the real type list, so it vanished from the tree
entirely — five files on the card, four in the branch. It now falls back to Unknown, and a test walks every
type folder the app can write and asserts each one maps back.

---

## 1.32 — the sources were on the destination (8 Dec 2026)

Nigel: *We have an interesting samples situation, on the MPC the sources are on the destination. Would it make
sense to keep the master copy in the app even though they are initially installed as packs on the MPC.*

It is a good observation and it names something real. Every other device the app talks to is downstream: the
library holds the masters, the Deluge and the Syntakt get copies. The MPC arrives with two gigabytes of Akai's
content already on it, so for that content the instrument is upstream.

**The app had already solved this once and nobody had noticed.** The Deluge also arrives with factory samples
on its card, and `sm/samples/edit/factory.py` copies them into `Factory\Deluge\` and keeps a record mapping
each card file to its library copy. Asked the question, the right answer was not to design something but to
find the existing shape and follow it.

Asked what the import was *for*, he picked reuse — Akai's kicks and snares usable on the Deluge and the
Syntakt — and asked for all of it, from the card and the internal drive. That second answer forced the one
real departure from the Deluge's version: **reading and writing are now different lists.** Most of Akai's
content is on the internal drive, which has about 2 GB free and which the app had been promised would never be
written to. So an import reads from *places* — any drives or folders, no marker required, because nothing is
written there — while sending and removing stay bound to the one card carrying the app's marker.

Three things the build turned on.

**The record is not bookkeeping, it is the only thing that prevents a round trip.** Import Akai's
`RnB-Kik-Deep1 SFM.WAV`, and the library gives it an ID. Send the library to the MPC and the app would write a
second copy of that same audio onto the same card under its ID name. Matching by the ID in a file name — the
scheme that works so well for the app's own files — cannot catch it, because Akai's original carries no ID.
Only a record of audio identity can.

**Duplicates had to be read once or the size would have been absurd.** Akai's kits share the same WAVs
liberally; one kick sits in many `_[TrackData]` folders. `getdevice.find_new` already compared identity against
the library and against everything seen so far, and that carried over directly.

**Grouping one level deeper is what made the plan honest.** The first version grouped by top-level folder, so
the whole of `Expansions` was one line — but on the internal drive that is Akai's own content and on the card
it is whatever was bought, and no single guess is right for both. Grouping inside the containers lets
`Expansions/MPC Factory Kits` guess Factory while a bought pack beside it guesses Paid, and lets either be
re-pointed. The guess is a default, never a decision: a judgment about someone's licence is not one to make
silently.

## 1.33 — the kits are aligned by the app, not by hand (8 Dec 2026)

> *the MPC is a drum machine (no sequencing) and sample player*

1.25 had settled the mapping question with a promise: *i will make sure the kits align with that*. Aligning a
drum kit by hand means opening a program on the MPC, dragging pads, and saving — 441 times, across eight packs
on the card and Akai's own content on the internal drive. The promise was sincere and the work was never going
to happen, which is the normal fate of a plan that asks a person to do by hand what a program can do by rule.

So the app does it. `kits/library/mpcnorm.py` rewrites each program's pad-to-note map so that every voice
sounds on one agreed note whatever pad its sample sits on, and the agreed notes are the new `MPC DRUMS-2`
standard. Thirteen of the fourteen are General MIDI's own.

Four things the build turned on, each of them a fact about Akai's files rather than a design choice.

**Three containers, not one.** `.xtd` is gzipped JSON behind a five-line header; `.xpm` from MPC 3 is the same
envelope with a different header; the older expansions ship plain XML `.xpm`, with pads numbered from one
instead of zero. All three had to be read and written, and the third was not in the spec's survey at all.

**The JSON is patched as text and never re-serialised.** Akai writes `0.49900054931640625`; `json.dumps`
writes `...627`. A re-encoded program differs in thousands of places that have nothing to do with the map,
which makes the diff useless and the write unreviewable. So reading parses and only writing is surgical.

**The classifier is Nigel's sample type registry, not a word list.** Three rules stay in the kit module
because they are about a kit rather than a sample, and each was paid for. The lowest kick-family pad is the
kick whatever it is called — F9's Townhouse ships its only kick named "Kick2", which the registry rightly
reads as a rumble, and reading it that way refused the whole kit. Two unnamed hats are closed then open by pad
order, which 27 of 27 kits whose names said so agree with. An unlabelled cymbal is the ride.

**Two fingerprints per kit, not one.** `rewritten` — something saved the file but the map still holds — has to
be told apart from `lost`, where an update put Akai's map back. Only `lost` calls for action, and a single hash
cannot distinguish them.

Perc is the one voice with no right answer. GM1 puts perc on 75 and its third perc on 56. One number had to be
written into 441 files, and 56 is the one that was written, so 56 is what the standard says. Changing it now
would mean rewriting every kit rather than editing a line — which is the useful shape of that kind of
decision: once a number is in the files, the files are the authority.

## 1.33.1 — what a send actually sends (9 December 2026)

> *why does drums-2 send gm1 75*

Six words, and the answer took three attempts because each attempt read the wrong thing. DRUMS-2 sends no
notes at all: it is a `rows` standard and its perc is row 8. 75 is GM1's number for perc. But the claim that
therefore *nothing* sends 75 was wrong too, and wrong in a way that nearly cost a bad commit — the plan at
that point was to strip `base` off the new standard as a bug.

`base` is the mechanism, not a bug. A Deluge kit row can be a `<midiOutput channel note>` row, so the Deluge
sequences and the MPC makes the sound; `row_for` turns a note into a row by `note - base`, which is why
`is_deluge_kit()` accepts a notes standard carrying one. It was added in 1.20 for exactly this, on one line
from Nigel: *I may have gm kits on my gear*. So a standard's notes never leave the app as notes — the ROW
leaves, and the kit loaded on the Deluge decides the note. The sparse rows that looked like junk output are
correct: GM1's perc at note 75 is row 40 of a kit ascending from 35, and the empty rows between do not play.

Three wrong answers in a row, all from reading the `places` tables as note output instead of reading the eight
lines of `row_for` that consume them. The tables are the vocabulary; one function is the grammar. That is
written at the top of the Patterns notes now, and the test for the default send asserts both halves of it, so
the near-miss fails the suite rather than a release.

The release itself is one line. `DEFAULT_SENDS` becomes `["MPC DRUMS-2"]`, because 1.33 stopped waiting for the
kits to be aligned and aligned them, and that standard is what they answer. A DRUMS-2 send wants a sixteen-row
MIDI kit laid out by hand — the thing 1.33 exists to avoid. An MPC DRUMS-2 send is rows in note order from 35,
which a plain Deluge MIDI kit already is, and its perc is 56, where the kits have it.

## 1.33.2 — one MPC standard, called MPC (9 December 2026)

> *We can get rid of MPC Factory, that was only there before we did the normalization - now we don't need it.
> MPC Drums-2 can then just become MPC, because drums 2 is the standard*

Both halves are consequences of 1.33 that had not been drawn. `MPC Factory` existed to keep one promise —
*just play it without having to touch the MPC* — under a constraint that no longer holds: Akai's factory kits
agree on six pads, so six voices were placed and twelve were reported as unplayable. Once every kit on the
card and the internal drive answers the full map, a guess at six pads has nothing left to do. And the
qualifier in `MPC DRUMS-2` distinguished it from a sibling that no longer exists; DRUMS-2 is simply what the
app writes in, so the MPC's standard is what the MPC answers, and is called MPC.

The work was in what carries a name, which is three things rather than one: a `.pmpat`'s `standards` claim,
a saved `send_standards` tick, and **the file name a send gives a translation on the card**. So `OLD_NAMES`
and `resolve()` go in beside `marker.OLD` and `trash.OLD`, under the same rule — the table stays for ever,
and nothing compares a standard's name by hand.

Two details that only showed up by writing the tests. Two old names now resolve to the same one, so a tick
list holding both would plan the same file twice; `chosen_standards` de-duplicates after resolving. And
resolving at the lookup is not enough: `make_plan` was translating a stale tick correctly and then naming the
output `<pattern> MPC Factory.XML`, a file for a standard the app no longer has. Resolving at the plan
boundary — the one seam every send passes through — fixes the name as well as the map.

Nothing had to be migrated. `mpc-normalized.json` stores `"standard"` per kit, 441 times, but only ever
writes it: `state_of` compares the recorded notes against `notes_of_standard()`, never the name. And
`load_pattern` does not run the checker, so a pattern claiming `MPC Factory` still loads. A rename is cheap
exactly when names are not load-bearing, which is worth knowing before the next one.

## 1.33.3 — the suffix was for two files (9 December 2026)

Of the release note for 1.33.2, which said a send would now write `PCDR014 Drums MPC.XML` beside the existing
`PCDR014 Drums.XML` and that the old ones could go afterwards:

> *Is this necessary?*

No — and the answer was in the rule's own docstring, written in 1.21: *so the same pattern can sit on the card
in DRUMS-2 for the Syntakt and in GM1 for the MPC at the same time.* Two devices, two layouts, two files. The
Syntakt kit side went in 1.26, and from 1.33.1 `DEFAULT_SENDS` is a single standard. So the suffix had stopped
telling two files apart and started doing the only other thing it can do: give every pattern a second file,
with the first one stale.

The rule now matches what it is for. `translated_name` takes `many` — whether this send writes more than one
standard — and `make_plan` works it out **after** resolving and de-duplicating the ticked names, so the two
old names for the MPC standard count as one and do not conjure a suffix onto a send that writes one file.
With one ticked, a pattern takes the plain name whatever standard it holds, and a send replaces the file
already there; the old one goes to the card's trash like any replacement. Tick a second and the suffix comes
back, because then it is doing its job.

What is given up is small and worth saying: the file name no longer says which standard a file is in. But it
never decided that — a file is matched by `model.translated_hash(p, std)`, the hash of what was written
(1.21), so the app always knew. Only a person reading the Deluge's screen loses the label, and with one
standard there is nothing there to tell apart.

The timing was the whole value of the question. Asked after the first MPC send, this would have been a
change plus seventeen duplicate files to clear off the card. Asked before it, the card never grows them.

Three releases in one evening, and two of them came from Nigel reading a release note closely rather than
from anything the tests could have caught. A rule that was right when written goes wrong quietly when the
thing it was written for is removed, and nothing fails: 1.26 took the Syntakt out and left this behind for
seven versions.

## 1.33.4 — the app did not recognise its own handwriting (9 December 2026)

> *the brickwall pattern says its blocked*

Six words again, and this time they found a bug that had been in the app since 1.25 and would have gone on
hiding. The evidence was all on Nigel's PC: `history.json` recorded two Brickwall files written to his card,
and the plain one — `DBDR001 Brickwall Breaks.XML`, hash `4513acb0…` — matched none of the four hashes the
library can compute for that pattern today.

The pattern had not changed; its `.pmpat` mtime is 85 seconds *before* that send. **DRUMS-2 changed.** The
file went to the card on 1 December, when DRUMS-2 was fourteen rows. 1.25 made it sixteen on 3 December,
moving TRIG from 14 to 16 and adding Vocal at 15. Same notes, different row numbers in the written file,
different hash. So `ours_hashes` — built from each library pattern's hash in every standard, plus the
Archive revisions — could not account for it, and the plan reported the app's own output as *"a file of
yours with that name; it is left alone."*

The rule that produced that is a good one: never overwrite something Nigel saved on the Deluge. The failure
was that the app had the proof and did not look at it. `history.json` is its own signed record of writing
exactly that hash to exactly that path, kept for the History view and read by nothing else. It is now folded
into `ours_hashes`, so Brickwall reads *"replace — an older revision, in place"* and the stale file goes to
`SM_TRASH` like any replacement.

Three things worth keeping.

**Trusting the history cannot make the app less safe.** Every hash in it was produced by this app. For one
of Nigel's own files to match, he would have had to write a byte-identical one — in which case overwriting
it changes nothing. That is why undone runs and failed lines count too, and why only `WROTE` kinds do:
`blocked` recorded a hash it never wrote, and letting that count would make the next run willing to
overwrite whatever is actually sitting there. There is a test for exactly that.

**This was never about the MPC, and it predates the release that surfaced it.** A plain DRUMS-2 re-send
would have hit the same wall any time since 1.25. 1.33.3 pointed the MPC send at the plain name, which is
the only reason it was walked into tonight rather than next month.

**A standard changing shape silently invalidates every card file written in it.** 1.25 widened DRUMS-2
and nothing failed, because nothing compared old output to new definitions until a send tried to replace
one. The history is the only record that survives a change like that, which is an argument for not letting
anything else become the sole proof of authorship.

## 1.33.5 — the card was there all along (9 December 2026)

> *when i click on mpc kits in kits, a message comes up saying no mpc found*

Then, after a first diagnosis that got the central fact wrong:

> *E: is mounted*

It was. It was also claimed — `E:\Samples\_Studio Manager\card.json`, written days earlier — and in daily
use from Samples. The app simply could not see it.

`candidates()` found MPC cards by walking `deluge_card.find_cards()`, which returns only drives carrying
**both** a `SAMPLES` and a `KITS` folder. That is the Deluge card's signature. An MPC card has no `KITS`
folder at all: Akai imposes no layout, and the app's own samples live in `Samples/`. So E: was never a
candidate, `is_ours` — which would have said yes immediately — was never asked, and the one function that
knew how to recognise an MPC card was never reached. Samples survived this only by accident of order:
`_mpc_open` tries the remembered `mpc_card` setting first and falls back to `candidates()`, so it had never
needed the discovery to work. Kits copied the discovery half and not the remembering half.

The lesson is the specific one, not a general one about copying: **a device is recognised by its own marks.**
The marker exists precisely so a drive letter and a folder layout do not have to be trusted, and then the
code reached past it for a layout check belonging to a different instrument.

Two more things came out of the same hour.

**The internal drive exception was withdrawn before it was ever used.** 1.33 could write to one folder there,
`Expansions`, behind a `mpc_expansions` setting — a setting with no UI anywhere, read in one line and written
nowhere, so the dialog told Nigel to go to a Settings page that did not exist. Before that could be built he
said: *remove the exception for writing to the internal drive. I just moved all the expansions from there to
the SD Card.* So the setting is gone rather than fixed, and `places()` now takes no arguments at all —
nothing can point the app at that drive again. A capability nothing needs is better removed than left
switched off.

Moving the expansions cost nothing, which was luck earned earlier: the record keys a program by
`key_of(pack, name)` rather than by its path, because *the same card is D: one day and E: the next, and the
same pack sits on the card and on the internal drive*. All 441 entries still match at their new home.

**And walking the whole card found the backups.** `MPC originals` holds the un-normalized copy of every
program the app has rewritten, and on Nigel's card it sits under `Samples\_Studio Manager\`. `plan_folder`
skipped `[Previews]` and `_[TrackData]` and nothing else, so every backup was listed as a kit to normalize —
and normalizing a backup overwrites the one thing Revert depends on. It now skips `marker.SKIP`, the rule the
rest of the app has always followed. That bug shipped in 1.33 and was only ever harmless because the dialog
it lived behind could not open.

## 1.33.6 — what a kit *is* (9 December 2026)

Nigel asked for six changes so the MPC's kits could live in the library, and the first of them — a progress
bar — turned out to be the smallest thing on the list. Reading his record to plan the rest showed **655
entries for 432 kits**, and the reason was the answer to a question 1.33 had never really asked: what
identifies a kit?

It had answered "its parent folder and its file name", and that was wrong in both directions at once.

**One kit looking like two.** The internal drive's place label was part of the pack, so moving the expansions
onto the card re-keyed 90 kits. They looked new, were normalized a second time with a classifier that places
more voices, and — because `keep_original`'s "never overwrite" guard *also* worked off the pack folder — the
guard was looking in a folder that did not exist yet and saved the already-normalized file as the original
for 87 of them. The protection was real and it was keyed on the thing that moved.

**Two kits looking like one.** Akai nests: `Infinite Escape - MPC Expansion\Drums\` and
`Lone Forest - MPC Expansion\Drums\` both keyed as `Drums/`, so two different packs' kits with the same file
name collapsed into one entry and the second normalization silently overwrote the first's bookkeeping. 74
records were filed under a pack called "Drums" — a pack that does not exist.

The fix was to stop inventing an identity and read the one Akai ships. Every pack carries an `Expansion.xml`:

```xml
<identifier>com.akaipro.mpc.expansion.f9neptune</identifier>
<title>F9 Neptune</title>
<manufacturer>Akai Professional</manufacturer>
<separator>-</separator>
```

The identifier is unique across all twenty of his packs. The **title is not** — `MPC Demos and Templates` and
its 2026 edition declare the same one — so the title can never be the key, though it is still what names the
originals folder, because a human has to find that. And the separator is the thing that makes
`HipHop-Kit-F9 Belmont Kit 98` readable as `<genre>-<type>-<name>`, which answers the genre question the rest
of the list depends on without a single guess: 360 of 432 carry a genre, 29 distinct values, and the 72 that
start with a type word get nothing rather than something invented.

Three decisions inside the rebuild are worth keeping.

**Identity is content, not naming.** `rekey` matches each kit by `written_sha1` — what the app recorded
writing — before it looks at names at all. A file whose hash still matches is certainly that entry whatever
it used to be filed as. Only then by name, and a name that could be two old entries is reported rather than
guessed. On Nigel's record: 461 matched by content, 194 superseded, nothing vague.

**The earliest record holds the real original.** A later entry's "original" may be an already-normalized
file, which is exactly what happened to those 87. Taking the earliest recovered Akai's untouched copy for
119 kits — more than the 87, because the rule also found originals filed under other pack names.

**Copy, never move.** A kept original is a couple of hundred KB and it is the only thing Revert rests on. A
move interrupted halfway leaves some in the old folder and some in the new; a copy leaves both.

And the rebuild is asked for rather than done quietly, because it rewrites the bookkeeping the whole feature
depends on — and it has to run *before* the survey, or every entry would read as never normalized and the
window would cheerfully offer to normalize all 432 again.

`_[ProjectData]` is skipped now too, beside `_[TrackData]`. A program inside one belongs to a project, not to
the kit library: the MPC embeds its programs in the project and saves them there, so rewriting one changes a
song rather than a kit. Ten of the 655 were Akai's demo projects.

The lesson is not about the MPC. It is that **a derived identity is a decision, and this one was made by
accident** — `basename(dirname(path))` looked like a detail in a constructor. Everything downstream inherited
it: the originals guard, the drift check, Revert, and the library views that were about to be built on top.

## 1.33.7 — a merge that made forgetting impossible (9 December 2026)

> *ok i ran the rebuild*

He had. The dialog reported what it meant to do, he took it, and the record on Drive came back with 1,110
entries and all 655 old keys still in it. Checking the file rather than taking the dialog's word for it is
the only reason this was caught in forty minutes rather than on the next open.

`Record.save()` merges with the copy on disk before writing, so that a second PC which normalized a kit does
not lose it when this one saves. That is a good rule and it quietly made **forgetting impossible**:
`apply_rekey` dropped 655 superseded entries from memory, `save()` read them straight back off the disk, and
the record was exactly as double as before. Worse, the rebuild triggers on entries that lack `pack_id`, so
it would have offered itself every time the window opened, for ever, achieving nothing each time.

`save(drop=keys)` retires keys explicitly. The merge still protects concurrent work — only what the caller
deliberately retired is taken out.

Two things fell out of fixing it, and the second was nearly a data loss.

**A move leaves its old key behind.** `retire` started as just the orphans, which was wrong: an entry that
was matched and re-keyed is *consumed*, not orphaned, and its old key is every bit as stale. The first test
written for this caught it immediately.

**And "unmatched" is not "superseded".** The first fix retired every entry the run did not match — which
would have deleted the bookkeeping for any kit on another card, on a drive that was not plugged in, or
normalized by a second PC. The test that asserts a second PC's work survives a rebuild failed, which is
exactly what it was there for. An entry is only superseded when this run re-keyed **another entry for the
same file name**; anything else is reported as `absent` and left alone. On Nigel's record that is 10 entries
kept rather than deleted.

The ordering wrinkle went too: `_adopt_by_hand` now runs after the rebuild rather than before. Adopting
first adds an entry per kept original under the new keys, which is what took his record from 655 to 1,108
between one message and the next.

Three releases in a row where the bug was in the *bookkeeping* rather than in anything that touches a kit —
the maps on the MPC have been right throughout. Worth noticing: the risky operation is well guarded, and the
record that describes it has been where every mistake landed.

## 1.33.8 — the same mistake, in a second place (9 December 2026)

> *I just ran it*

The 1.33.7 rebuild did what it said: 1,110 entries down to the right ones, the ten demo-project entries
correctly kept because those kits are not on the card. Then the step that runs straight after it put 411
kits back under a second set of keys, and the record was double again.

`_adopt_by_hand` searched for each live program with a raw `os.walk` of the whole card — **including the
app's own folder**. For a kit whose pack folder had since been renamed, the first match it found was the
BACKUP in `Samples\_Studio Manager\MPC originals`, and it adopted that as though it were the kit on the
card, keyed off the originals folder name.

That is exactly the bug fixed in 1.33.5, in a different function. `plan_folder` was taught to skip
`marker.SKIP` then, and the rule is written down — but writing a rule down does not find the second place it
applies. The fix is not another skip list: `_adopt_by_hand` now gets its live programs from `plan_folder`,
which already skips the app's folders, `_[TrackData]` and `_[ProjectData]`, and resolves each program's real
pack. One place decides where kits live.

The second half was subtler. Adopt asked *"is this KEY in the record?"* to avoid adopting twice — which was
true until something re-keyed the record, and then it stopped recognising work it had done itself. It asks
the file now. A content hash survives a re-key, a pack rename, and a drive letter; a key survives none of
them, which is the whole reason the key was being rebuilt in the first place.

Four releases in a row on the same afternoon, every one of them in the bookkeeping rather than in anything
that touches a kit. The pattern is worth naming: **the dangerous operation was designed carefully and has
never gone wrong, while the record describing it was changed casually four times.** Identity, idempotence
and what counts as "already done" turn out to be where the difficulty actually lives.

## 1.46 — one drum machine (10 December 2026)

> *time to streamline the code. remove everything from the app that applies to the syntakt and the roland. I
> have finally landed on the only drum machine I'm going to use - the MPC*

> *also check for dead code*

> *also clean out any unnecessary test cases*

The TR-8S had arrived that morning and been mapped the same day (1.44), and TARGETS › TR-8S for samples
shipped in 1.45. Both went the same evening. That is not waste: 1.44 and 1.45 are what made the decision
possible, because mapping the machine is what showed what keeping it would cost — **the TR-8S wanted a Deluge
kit of its own**, and the cost of leaving it stock was a second kit to keep in step for ever.

### What the removal took

About 3,100 lines across sixteen whole files — the Syntakt's Elektron SysEx protocol and `+Drive` sample
transfer, its patch driver and bank-H slot writes, TARGETS › SYNTAKT and TARGETS › TR-8S, the TR-8S card
module — plus 268 KB of SysEx bench captures and edits in another fifty-odd files. Twenty test functions and
six test files went with them.

### The three things that were kept, and why

**His files on Drive were not touched**, by his instruction when asked. `Studio\Patches\Syntakt\`,
`Samples\Factory\Syntakt\` and the backups are all still there. `Factory\Syntakt` is still *scanned*, because
whether a folder is read comes from `SOURCE_TYPES` and not from a list of device names — so the samples in it
are still in his library. What changed is that `make_library` no longer *creates* those folders for a new
library: an empty folder is a promise.

**Three recognition points stay for ever**, the same rule as `marker.OLD` and `trash.OLD`: the
`studio-manager-syntakt-kit` format string, so a kit.json left on Drive is listed with its reason rather than
half-read; `ids.SYNTH_CODE["syntakt"] = "SY"`, so an existing `PCSY001` still reads as an ID and its number
is never handed to anything else; and `SYNTH_DIR`/`SYNTH_LABEL`, so a path out of a Syntakt folder resolves
to a readable label instead of to nothing. Removing recognition is how a stray file gets misread.

**Two bench captures named after the instrument stay too**, and this is the one that looks like an
oversight. `tests/data/kits/Syntakt.XML` and `tests/patterns/data/bench/Test Syntakt.XML` are captures of
what **his Deluge** wrote — Deluge kit and pattern format evidence, with nothing Elektron inside them. The
first is one of the five files the whole kit reader was proven against and the only one with fourteen MIDI
rows, which is also the only place two rows sending the same note is exercised. Renaming a bench capture
would stop it being one. They were deleted and then put back during this release, which is why it is written
down here.

### The song cards

He chose to have the Syntakt's **sound lines stripped** from the song cards rather than left in place unread,
which is the opposite of what 1.26 did with the old `syntakt` kit block — and that block is still in the
files, still unread, because a kit is not a sound line.

So `migrations._syntakt_sound_lines` is the first migration that edits a song card. A card is the only record
of which sound a song used on which synth, so **what it removes is written to
`Songs\_Studio Manager\syntakt-sounds-removed.json` before any card is saved**, keyed by song ID and holding
the lines exactly as they were. A card with nothing to change is not rewritten; a card that will not parse is
listed with its reason and left alone.

The patch database got the same treatment from the other side: `DB._drop_syntakt` replaces 0.7.1's
`_migrate_identity` (which re-hashed Syntakt sounds so their identity left out the pool slot — there is
nothing left to re-hash). It is safe to delete from because the database is *derived* from the files that are
staying on Drive. The journal is not touched, because it is the record of what the app did to his synths and
a record is not edited because the instrument left; and `pid_last` is not touched, so a Syntakt patch ID can
never come to mean a Take 5 sound.

### What the dead-code check found

Less than expected, and the one thing it looked like it had found was wrong. A first crude pass listed twenty
modules as never imported; a proper dotted-path search narrowed it to ten, and checking each one showed **all
ten are imported** — deferred imports inside functions, `from .readkits import ReadKitsDialog` and the like.
**There are no orphan modules.** Worth remembering as a method note: "grep for the module name" and "find out
whether anything imports it" are not the same question.

What was real: `genres.SYNTAKT_KITS`, `GENRE_KIT`, `kit_for`, `kit_label`, `set_kits` and `MOVED_KITS` had no
callers anywhere outside their own module — dead since 1.26. `layout.DEVICES` in Samples had no reader at
all. `model.SYNTAKT` and `SYNTAKT_KITS` were empty compatibility stubs that only the tests still looked at.
The **`tracks`** standard kind went too, and it is the clearest case: the Syntakt was its only device and Send
demo its only writer, both gone in 1.26, so for three releases a `tracks` standard could be created in the
dialog and then do nothing whatever. The `"demo"` reach went with it. Re-add that kind with its writer, not
before.

Separately, 56 unused imports and five unused locals were measured and **deliberately left** for a release of
their own: the removal was large enough that a regression needed to be attributable to one half or the other.

### The one thing that was nearly got wrong

`on:syntakt` was a search filter in Samples, so the obvious move was to swap it for `on:mpc`. That was
written, and then checked: the set those filters match against is built in `ui/tags_ui._ctx` and has only
ever held `deluge` and `syntakt`. **`on:mpc` would have matched nothing, silently** — advertising a filter
that does not work is worse than removing one. It accepts `deluge` and `any` now, with a comment saying why
`mpc` is not there. Making it real is a two-line change in `_ctx` and belongs in a release that says so.

A smaller version of the same thing: `PLAYS_ON` in `request.py` told Claude that drums play on "the SYNTAKT
kit". That is a **Deluge kit named SYNTAKT**, on his card — the name is a string on the Deluge, not Syntakt
code, and the app never writes it. It now says the MPC, which is the truth; renaming the kit itself is his to
do on the instrument, and the app follows either way.

## 1.48 — the card reads the instruments (12 Dec 2026)

Nigel, 12 Dec 2026, in one message that set out a whole workflow:

> Get the key and scale selections from the actual ones on the deluge. There will be an MPC song whose first
> few characters will match a song name. The MPC kit should not be a drop-down but a read-only id and name
> from the actual kit in the MPC project with the song name (there will only be one kit). If the MPC uses an
> instrument, get that and the preset. If the MPC uses a sample, get that as well. Patches on the Sub37,
> Take 5, and Iridium will all have patches with the song id, so bring those in as well.

This release is the first two parts. Patches by song ID and the Iridium are their own work.

### The key and scale

Straightforward once the two attributes are read for what they are rather than what they look like.
`rootNote` is a MIDI note number, not a pitch class, and the scale is a list of intervals rather than a
name. His PT01 gave the proof: 66 with `[0, 2, 3, 5, 7, 8, 10]`, which is F# minor exactly.

The decision worth recording is that the interval match is **exact**. Nearest-match is tempting and wrong:
the Deluge lets any note of the scale be switched off, and `studio.misfits` compares the card's scale
against each pattern's by name, so rounding an unnamed set to minor would make every pattern read as a key
misfit against a scale the song is not in. An unnamed set takes the root and leaves the typed scale alone.

Writing the test for that was instructive. Two drafts picked a "nearly minor" set by hand and both failed by
correctly reading another scale — dorian, then harmonic-minor. Eight of the twelve one-note moves off minor
land on something else in the table. The test now computes an unnamed set and asserts it is unnamed, which
is what makes it a test of the reader rather than of arithmetic.

### Read MPC

All twelve of his projects were read before any of this was designed, and five are now in
`tests/data/mpcprojects` because each is the only example of something. Nearly every reasonable assumption
turned out to be wrong somewhere:

- *"There will only be one kit"* — `HT01` has two drum programs, because the MPC puts an empty `Drum 001` in
  every new project. The kit is the drum program that has samples.
- *A project has a kit* — `TR01 HIGH CIRRUS` has none; its `Drums` track is a MIDI track, because that
  song's drums were an external machine.
- *A song has a project* — `IM02` has two, `Electric Choir` and `Glass Choir`. So picking one is a choice,
  the newest wins, and the card names what it passed over.
- *The project knows its key and tempo* — it does not. `data["key"]` is `"C Major"` in all twelve and
  `masterTempoEnabled` is false in nine. Reading either would have overwritten a correct answer from the
  Deluge with a default. They are deliberately not read.

The kit's name was the subtlest part. A project embeds a copy of the program, so the name in it is whatever
the program was called when the project was saved, and all three shapes are in his projects: one carrying
its ID, one under Akai's name from before the 1.37 rename, and one he built himself that is in no pack at
all. `mpcrecord.by_program_name` resolves the first two.

The MPC appends `-1` on a name collision, and the first version handled that by trying the whole name first
and the stripped name second — with a docstring claiming this protected `Techno-Kit-1`, a real kit name
ending the same way. **The test written to prove that claim disproved it**: a record holding `Techno-Kit`
matches the stripped form and hands back an unrelated kit. The rule is now that the suffix is stripped only
when the name carries a kit ID, which is the evidence that the app wrote the name and a trailing `-N` is
therefore the MPC's addition. Worth remembering that the claim was written confidently and was wrong, and
that writing the test is what found it.

`presetEdited` is carried onto the card because a preset name is a wrong answer once the sound has moved off
it, not an approximate one — his `Psychill` project has a Jura on *Dejavu* that is edited.

The state that took the most care is the one that is not a state at all: **nobody looked**. "No MPC project
for this song" is a claim about the instrument, and it is a lie when nothing was plugged in. So
`apply(..., looked=False)` writes nothing, `_mpc_read` writes nothing when no drive was found, and the card
distinguishes four kit states rather than two.

### The dropdown, one release old

1.47 shipped a genre-filtered dropdown of MPC kits, built the previous afternoon. It is gone: the instrument
is a better answer than a list, because a project embeds the kit it actually plays. `_kits_for_song`,
`kits_for` and `_kits_fn` went with it. The field is a read-only label, and `_save_fields` must never write
`d["kit"]` — otherwise editing any other field with the MPC unplugged would blank what the last read found.
The test for that drives a real save rather than reading the source, because a source-text assertion would
pass on a `_save_fields` that wrote the kit under another name.

### The Iridium, and why it is not in this release

He chose to read its patches over USB. **That is not possible**, and the evidence is in his own manual,
which he pointed at. Across 236 pages the only mention of SysEx is a list of MIDI 2.0 UMP message types the
instrument carries, and the Computer USB port is explicitly MIDI only — the PC never sees the instrument's
storage. Waldorf publishes a manufacturer ID but no model ID for the Iridium or the Quantum, so a message
cannot be constructed even in principle, and unlike the Sub 37 there is not even a known-safe opcode to
vary. The documented route is `Load > Actions > Export` to a USB stick or MicroSD card. That is a file
library, like the Take 5 and Sub 37 Sources, and it waits on a real export to build against.

### The screenshot earned its place again

Three faults, none of which any test would have caught: the new table never called `_fit` and sat at its
default height under two rows; `setup_line` still said "kit" rather than "MPC kit", which the 1.47 relabel
had missed; and the sixteen sample names were being counted rather than shown.

## 1.48.1 — two things that were not working, and one claim that was wrong (12 Dec 2026)

Nigel, an hour after 1.48 shipped: *Read MPC is not working, and the pattern matching for drum patterns is
poor.*

### Read MPC found the wrong folder

`mpcprojects.places()` looked only under `MPC Documents\Projects`. That was right when it was written on
9 December, when his projects were on `F:`. By 12 December they were on the SD card at `E:\Projects` — the
card root, because an SD card has no required layout and the MPC writes where it is pointed — and
`F:\MPC Documents\Projects` still existed and was **empty**. So the look succeeded, found the empty folder,
read nothing, and reported "Read 0 projects". A status line, not an error, which is exactly why it read as
"not working" rather than as "no projects here".

Both layouts are searched now, every candidate that exists is returned rather than one per drive, and an
empty place is deliberately kept in the list: a place that was looked in is what lets the caller tell "no
projects" from "nowhere to look". The message names the folders it searched.

**Check MPC projects, shipped in 1.41, had the same bug** and had been silently finding nothing since his
projects moved. One function, two features, and nothing said so — the docstring even recorded "his projects
are on F: and his kits on E:" as though which drive held what were a fact about the world rather than a
fact about that week.

### The drum patterns: TRIG

This one is tidy once seen. Every drum pattern he owns carries 16 notes on the `trig` row — DRUMS-2's row
15, which existed to trigger the Syntakt. The Syntakt went in 1.26 and 1.46. His Deluge clips have not
carried that row since, so each clip was sixteen notes short of its own pattern, in a row that plays
nothing, and the 1.47 content hash missed every one of them. The card called his entire library "not in the
library".

`without_triggers` drops the trigger-row **notes and never the row** — DRUMS-2 keeps `trig` last at row 15
but DRUMS-1 has it at row 8 of 13, so removing the row itself would shift every voice above it and match
nothing at all.

`content_hash` was deliberately not touched. It answers *is this card file the one we wrote?*, the send
history is full of its values, and a standard changing shape under it already cost a release in 1.33.4.
Song matching is a second index for a second question.

Two further steps were added while the matcher was open, both cheap: the same note positions (a safety net
for velocity edited on the instrument), and the nearest pattern above half. "Closest to PCDR002 Velvet Drop
(84%)" tells him he edited something; "not in the library" does not.

### The claim that was wrong

The first diagnosis also reported that the Deluge hands back different velocities and probabilities —
"velocity 116 where the pattern says 120, probability 80 where it says 85, in every note" — and that was
told to Nigel as fact. **It was not true.** The measurement had compared a clip against the wrong pattern:
the third *drum* pattern in the set rather than the set's third pattern, two unrelated grooves. With the
right pattern the clips match exactly in every field once TRIG is out.

What caught it was writing the test. The assertion that velocity differed failed, because it did not.

A second fixture bug sat underneath: patterns built from a `.pmset` by hand kept the iteration code as the
string `'2,4/4'` where the Deluge stores the integer `1034`, which looked like a mismatch that was not
there. The fixture now goes through `model.to_tuple`, the app's own converter — the same lesson as 1.42's
fake program files, in a new place. **A fixture that does not use the real converter is testing the
converter it replaced.**

The velocity step stays in the matcher, because editing velocity on the instrument is a real thing to do.
It stays as a safety net that his files have never needed, which is a different claim from the one first
made for it, and the docstring says so.

## 1.49 — the Iridium becomes a library (12 Dec 2026)

Nigel: *I have added the Iridium preset library to patches sources.*

He had put 1,248 `.qpat` files into `Patches\Iridium\Sources\Factory`, following the app's own layout
without being asked to. That is the whole reason this release is small: the earlier finding — that the
Iridium has no SysEx route and its patches are files — had already settled what the shape would be, so
there was nothing to design, only a format to establish and a synth to register.

### The format, measured rather than assumed

A third-party specification existed and was useful for knowing where to look. It was also written against
format version 15, and his library holds 6, 8 and 9. Taking it on faith would have been wrong in exactly
one place and right everywhere else, which is the worst kind of wrong to inherit.

So it was measured: 32 files chosen to span every distinct file size in the library, and the check that
matters is that the parser **accounts for every byte of all 32**. `512 + 68 × count` plus the resource
table's extent lands exactly on the end of the file, or exactly on the start of the next layer. That
arithmetic is what makes the header offsets evidence rather than a story, and it holds per file rather than
per version — which is why nothing in the reader branches on the version at all.

The place the spec was wrong: it puts layer offsets at 428/432/440/444. On his files those bytes hold 25120
and 28016, which are neither offsets nor modes. Walking the magic to find the next layer works on every
version, needs no table, and cannot disagree with itself. Two of his patches are two-layer.

### The attributes, and two things that nearly made them worse

He chose to type patches from the file's four attributes rather than from the name. That is obviously
better data — Waldorf or the patch's author wrote them — but the first implementation made two patches
worse, and both were caught by running it over his real library rather than reasoning about it:

**Taking the first matching tag.** `Roslin Pad` is tagged Granular, FX, Pad, Synth. First-match gave FX
alone, where the name gives Pad. A patch that says it is both is both, so every type the tags name is kept,
sorted into a canonical order so one patch is not stored as "FX,Pad" and the next as "Pad,FX".

**`atmos` versus `Atmo`.** The Pad rule matched "atmos" and his files say "Atmo". Two of the 32 typed as
Unknown for want of one character. That rule change touches every synth, which is what `RULES_VERSION` is
for.

The author and the bank are kept apart from the type guess on purpose — stored with origin `"meta"`, which
`update_type_guesses` does not read. They are worth finding a patch by, and a bank called "Community
Patches" has no business deciding whether something is a pad.

### What the screenshot caught, again

Two things, neither of which any test would have found, because both were about what the window *promises*:

**TARGETS listed "IRIDIUM (0)".** A target is a device the app reads from or writes to. There is no route to
this instrument at all — that is the whole finding of the day before — and listing it there, even as zero,
says the opposite. It belongs under LIBRARY and SOURCES and nowhere else.

**The audition panel said "This item is not a single sound, so it cannot be auditioned."** That is the
fallback for anything not in `AUDITION_SYNTHS`, and it is false of an Iridium patch: it *is* a single sound,
and the app simply cannot send it anywhere. A wrong reason is worse than no reason, because it sends him
looking for a fault in a file that has none. It now says why, and what to do instead.

Both are asserted in `tests/patches/test_qpat.py`, along with a guard that no Iridium driver module exists —
a finding that there is no SysEx dump is only worth writing down if nothing quietly adds one later.

## 1.50 — TRIG, DRUMS-1 and GM1 (12 Dec 2026)

Three instructions in eight minutes, each one narrowing the app to what he actually uses:

> *also, remove the TRIG row, I'm never going to use it*
> *remove trig from drums-1 as well. Also, why are we keeping drums-1?*
> *also, get rid of gm, i'm never going to use it*

The registry went from four standards to two: **DRUMS-2** and **MPC**. That is the whole of what his studio
is — the Deluge sequences, the MPC makes the sound — and it has been since 1.46.

### TRIG was a row that played nothing for six releases

TRIG triggered the Syntakt. The Syntakt went in 1.26 and the last of it in 1.46, and the row stayed. His
library carried **219 TRIG notes across seventeen of his nineteen patterns** — and they were not harmless:
they are the entire reason 1.47 reported his whole drum library as "not in the library", which took 1.48.1
to diagnose. Taking the row out removes the cause rather than working around it.

DRUMS-2 is fifteen rows now, topped by the vocal row.

### Why DRUMS-1 was retired instead of edited

He asked for TRIG to come out of DRUMS-1 too. It cannot, usefully. DRUMS-1's TRIG sits at **row 8 of 13**,
with Perc / FX 1–3 and the kick click above it, so removing the row shifts all four down one — and DRUMS-1
exists for exactly one purpose, which is to read patterns written before 1.1 correctly. **A DRUMS-1 that
cannot read a DRUMS-1 file is worse than no DRUMS-1 at all.**

So the honest options were to leave it frozen or to retire it, and the check that settled it was asking
whether it was reading anything of his: it was not. His one layout-less pattern, TMBS001, is melodic, and a
drum layout never applies to a melodic pattern. He chose to retire it.

Only two of DRUMS-1's thirteen rows agree with DRUMS-2 — the kick and the shaker. Read as DRUMS-2, a
DRUMS-1 file plays its snare as a rumble and its kick click as a crash. That is why the row order is frozen
in `standards.D1_ROWS` with TRIG still in it: it is the only thing that can bring such a file across.

### GM1's note map was load-bearing and almost went with it

`midifile.py` built its note → voice table from the GM1 standard, with a `.get("GM1", {})` default. Dropping
GM1 from the registry would not have crashed anything — it would have left that table **empty**, and every
MIDI file he imported from then on would have had its drum notes land nowhere, silently.

GM note numbers are what the drum notes in any MIDI file *mean*. They are not a device anyone chose. So the
map is frozen in `standards.GM_ACCEPTS` and the import reads it there, whatever the registry holds.

### Recognise, don't refuse

The first implementation made `check_pattern` reject a file with a TRIG note. Every test passed. What it
would have done to him: every Archive revision, every pattern restored from a library's trash, every old
file under Imported or User, and the `PC01.pmset` that ships for the self-test would have become unreadable,
and the migration would have been a condition of opening the app rather than a tidy-up.

A pre-1.50 file is brought across on the way in instead — `model.bring_forward` for a `.pmpat`,
`convert_d1_to_d2` for a `.pmset`. The names stay recognised for ever, and a retired name in a `standards`
claim is a **warning** while an unknown one is still an error: unknown means a typo, retired means
recognised.

### The property that made it safe

A standard changing shape is the thing CLAUDE.md warns hardest about, because it already cost a release:
1.33.4, when DRUMS-2 went from fourteen rows to sixteen and the app stopped recognising its own handwriting
on the card.

So the measurement this release rests on is that **a pattern's hash does not move**. TRIG was never part of
what a pattern plays, so dropping those notes must not change what the pattern *is* — and for all nineteen
of his, it does not. A PC that has migrated and one that has not agree about every pattern, and nothing
already on the card is orphaned. `tests/test_trig_removal.py` asserts it first, before anything else.

Two things carry that: the migration leaves Archive folders alone, because those revisions are what
`deluge.match()` names a card file by; and `standards.WAS_TRIGGER_ROW` keeps `model.trigger_rows` answering
for a file written before 1.50, without which 1.48.1's fix would have silently undone itself.

**`D1_TO_D2` maps TRIG to `""`.** Until now anything DRUMS-2 could not place fell back to the kick — correct
for the kick click, which belongs in the kick sample, and wrong for everything else. With TRIG unplaceable
that fallback would have turned all 219 of his TRIG notes into kick hits.

### A note on measuring against the wrong thing

Three times in this session a comparison was made against the wrong pattern — once matching Deluge clips by
note times, which collide; once taking the first drums pattern in a file instead of the one for the section
being tested. Both produced a confident, wrong difference. It is the same error that produced the false
velocity finding on 12 Dec, recorded above. **Pair by identity, never by content that can coincide**, and
`tests/patterns/test_model.py` now says so where it picks PC01's patterns apart.

## 1.50.1 — a table keyed by synth that did not cover every synth (12 Dec 2026)

Nigel updated to 1.50, the migration ran perfectly — all seventeen patterns, every one logged — and then
the app died with `KeyError: 'iridium'`.

**It was a 1.49 bug, and 1.50 is only what uncovered it.** `rebuild.EXT` maps a synth to the extension its
patch files carry, and 1.49 added the Iridium to the library, to `layout.SYNTH_ORDER` and to four other
tables but not to that one. `targets()` does `EXT[w.synth]`. Every test passed, because no test ever ran a
rebuild over a library that actually held an Iridium patch — the same shape as 1.31.0, where a UI harness
with an empty library proved nothing about a loop over library rows.

What made it fire now: the TRIG migration marked every section stale, Patches reread its folder, the scan
finished, and `_scan_done` offered a rebuild. That path had not run since the Iridium arrived.

**The Iridium is not rebuilt at all now.** Once the crash was understood the question was whether to add the
extension or to leave the synth out, and 1.49 had already answered it for TARGETS: a rebuilt
`Patches\<Type>` view is the by-type copy you would browse or carry to a device, and there is no route to
this instrument. His library is 1,248 files and **152 MB**, so rebuilding would have written a second 152 MB
onto Drive for a synth nothing can be sent to — while the Patches section already lists it by type without
copying a byte. `layout.REBUILT` is the list, beside `SYNTH_ORDER`, the same split Kits made in 1.38 between
`SYNTHS` and `SCANNED`.

The extension went in anyway, because the rule worth keeping is wider than this instrument: **a table keyed
by synth covers every synth in `SYNTH_ORDER`**, and `tests/patches/test_qpat.py` asserts it rather than
trusting it.

## 1.50.2 — the sets in the Archive (12 Dec 2026)

"The library couldn't be read. ValueError: 'trig' is not in list."

1.50 handled a set in a **retired** layout — `set_from_dict` sends it through `convert_d1_to_d2`, which maps
the rows and drops the TRIG notes. It did nothing at all for a set in a LIVE layout, on the assumption that
a DRUMS-2 set would not be carrying TRIG notes.

Both of the sets he actually has do. His archived **PT01 is DRUMS-2 with 88**, and `PC01 r2` is DRUMS-2 with
65. `to_tuple` then tried `rows("DRUMS-2").index("trig")` and raised, and one `ValueError` became the whole
library failing to read.

**The assumption had it backwards.** The migration leaves Archive folders alone deliberately — they hold the
older revisions `deluge.match()` names a card file by, and rewriting them would change the hashes that do the
recognising. Sets were retired into `Claude\Archive\Sets` in 1.19. So Archive is precisely where a set with
TRIG notes still lives, and that path is the normal one for a set rather than an edge of one.
`drop_set_triggers` now runs on every set that is not converted, and returns the dict unchanged when there is
nothing to drop so an ordinary set costs one pass and no copy.

**The second fix is the blast radius rather than the cause.** `to_tuple` raised a bare `ValueError` straight
out of `.index()` — a message that named neither the file nor the layout, and that stopped the entire library
read rather than the one pattern. It raises `SetError` naming the row and the layout now. That is the same
lesson `model._notes_in` learned in 1.47, applied to the other converter; the pair of them are the only two
places a row name becomes an index.

Three releases in an afternoon, and all three were the same shape: **1.50 changed a standard, and every place
that had quietly depended on its old shape failed one at a time.** The pattern files were found by the
migration, the rebuild by a crash, the sets by a second crash. What would have found all three at once is
reading every file Nigel owns through the app's own readers — which is what was done after this one, and all
21 patterns and 4 sets now load.

## 1.51 — a pattern is written for a song (12 Dec 2026)

> *I want to change my approach to building patterns. I want to move away from generic genre-based patterns
> to song-specific patterns. My workflow would be to request a pattern for a song, save it to the deluge,
> try it out, then either keep it or delete it. The pattern may be for a song sketch with zz.*

The library was built on the opposite idea: a pattern is written for a GENRE and any song in that genre can
use it. Measured against his actual songs, that idea did not pay. Nineteen library patterns, and across all
six songs with Deluge captures there is **not one exact match** — three near ones at 92%, 93% and 98%, which
is what a pattern looks like after it has been edited on the instrument to fit the song it is in.

So the request is for a song now. It names the song, takes the key, scale and tempo off the card, asks for
the files in `Patterns\Songs\<song>`, and points at that song's own feedback.json. The genre, key and scale
boxes grey out while a song is picked, because the card already answers all three — and a pattern written in
a key the song is not in is a misfit `studio.misfits` would report straight back at him.

**What is typed still wins, and says so.** A typed tempo reads "Tempo: 120 BPM"; the card's reads "143 BPM —
the song's own". A test caught the first version captioning a typed key as the song's, which would have been
a small lie told in every request.

**A song's pattern is named after the song** — `PT02 DR`, `PT02 DR2` — not `PTDR001`. The library mints per
genre, and a song's pattern belongs to one song.

### Why ZZ is a genre and not a flag

A sketch is a song that does not know what it is yet, and he wanted to start writing for one before naming
it. The cheap answer would have been a "sketch" flag on the card. The reason it is a genre instead: a song's
ID says its genre, and **everything in the app is built on that** — `next_id`, the folder names, the song
copies in five libraries, and `sm/regenre.py`, which already renames a song and everything named after it
when its genre changes. Make ZZ a genre and `ZZ01` → `PT04` is that rename, unchanged. Make it a flag and it
is a second mechanism that has to learn the same five libraries.

It is added to his `genres.json` once, through `save_genres` rather than by writing the file — the one path
that checks the list against the codes IDs already use, and the one that does not lose the race with
Settings › Genres… holding the list in memory. It goes in **unused**, so he can rename it: a genre locks
only once an ID uses it, and "Sketch Idea" is a guess at what he would call it.

It is last in `DEFAULT_SUBS`, which three tests had to be told about: they all used `ZZ` as their example of
a code the genre list does not have, and it is a real genre now. They use `QQ`.

## 1.52 — variations (12 Dec 2026)

> *I might ask for a drum pattern for a song and i like it, then i can ask for variations on that pattern
> for scenes like intro, break, rise, chorus, verse, etc.*

Request patterns gained "Variations of <pattern>" beside "Revise", a row of section tick-boxes, and one ID
per ticked section.

**It was built with a new `scene` field and he said: *use section*.** He was right, and the reason is worth
keeping: a song card already carries `section_names` and an `arrangement`, and a `.pmset` numbered its own
sections — so "section" was already the app's word for this in two places. `Pattern.section` held a set's
section id, and sets were retired in 1.50, which is exactly what left the field free. A second word would
have meant two names for one idea and a card and a pattern that could not be compared without a translation.

**The section is in the NAME, not only in the file.** `PT02 DR Break`. The Deluge's own file list is where
he picks a pattern to load, and nothing there opens a `.pmpat` to tell him which of four drum patterns is
the break.

**A variation is not a revision**, and the app must not blur them: a revision replaces a pattern, keeps its
ID and sends the old one to Archive; a variation is a new pattern whose `from` points at the parent it keeps.
Both are in the Request box, one entry each per pattern, and a test asserts the two requests never share a
shape.

**A variation belongs to its parent's song**, which the dialog enforces rather than trusts: picking one moves
the For song box to the parent's song. The IDs are minted inside that song's folder and the files are saved
there, so a picker left on another song would have filed a variation under that song's name — found only
later, by hand.

## 1.53 — keep it or delete it (12 Dec 2026)

The other half of what he described on 12 Dec: *My workflow would be to request a pattern for a song, save it
to the deluge, try it out, then either keep it or delete it*, and *The create pattern, listen, and assess
cycle should be a natural workflow within the app so i can also give feedback such as: too busy, not enough
percussion, etc.* — with one correction that shaped the whole thing: *No not listen in the app, i would first
copy it to the deluge to audition.* So the app never judges a pattern and never plays one. It does the two
ends: put it where he can hear it, and take the verdict and his words afterwards.

**It started as a bug, not a feature.** 1.51 and 1.52 both end their request with "read the feedback.json in
that song's folder" — and nothing wrote one. `library.write_feedback` only ever wrote
`AI\Claude\<Genre>\<Sub-genre>\<Part>\feedback.json`, and the window's `_write_feedback` began with a return
for anything whose source was not `claude`, which is every song pattern there is. Two releases pointed Claude
at a file that did not exist, and nothing failed, because the instruction was in prose for a human-shaped
reader to follow. `test_the_request_points_at_a_file_that_now_exists` is the test for that, and it is the
first one in the file.

**A verdict is "kept" or "gone", with his own words.** It is keyed by pattern ID in `db.verdict`, next to the
ratings and notes that were already there, and copied into `Patterns\Songs\<song>\feedback.json`, which the
scan reads back. The file is the copy that counts, the same arrangement Samples has with tags.json.

**The gone entry is the point of the release.** A deleted pattern's file is in the library's trash, which
every scanner skips, so nothing can rebuild "PT02 DR2 — hats too busy" from the disk. That one line is worth
more to the next request than any of the kept ones, because it is the mistake not to repeat. Three rules
protect it, and each was arrived at by getting it wrong first:

- **`gone` is merged from the file, never rebuilt from the live patterns.** The live patterns say nothing
  about a pattern that is not there any more, so a write on a second PC — or after a lost database — would
  have quietly erased every reason he had ever given.
- **The record goes down before the file moves** (`write_song_feedback`'s `going`). The first version wrote
  it and then deleted, which looks right and is not: at write time the file is still on the disk, so the
  pattern reads as live and its entry went under `patterns` instead of `gone`. It would have been corrected
  by the next write for any reason at all — and until then `request.verdict_lines` would have read an empty
  `gone` and the request would not have mentioned the pattern he had just thrown away. The whole release,
  silently not working. My own test caught it.
- **The write never drops a gone verdict, and the SCAN is what clears a stale one.** The second version
  cleared the verdict for any live pattern, as the self-heal for Undo. That makes forgetting `going` destroy
  the record, silently, which is the same class of fault again one layer down. Only the scan can tell "the
  file came back" from "the file is on its way out", because only there is the disk the truth. Moving it
  there is also what makes **Undo need no code of its own**: the file returns, the scan sees it, the verdict
  goes, and the inspector stops calling a pattern he can see "deleted".

**Every delete path leaves a record, not just the button.** `_delete_patterns` is the right-click route and
it files whatever is in Your notes for any song pattern it takes. A feature whose value depends on the user
having used one particular button is a feature that will be missing exactly when it matters.

**"Waiting on a verdict" is on the Deluge and unjudged.** Being on the card is what makes a verdict due,
because that is his workflow; a pattern he has not sent is not waiting on him, and "Not on the Deluge"
already found those. No new manual state to set, and so none to forget. The library's own patterns are never
waiting: they are not auditioned and thrown away, they are the library.

**The request names them inline as well as pointing at the file.** "Read the feedback.json" is a step that
can be done loosely; a line in the request itself cannot be missed. The thrown-away ones come with his
reasons under "don't write these again", the kept ones under "the feel to stay with".

**And two stub databases in `tests/patterns/test_standards.py` became the real one.** Both were two-method
fakes, and adding `all_verdicts` to `search.run` broke both — the fake had drifted from the class it stood in
for, which is the trap this file already records three times in `mpcnorm`. The subject of those tests is
standards, so a real `DB` in a temp folder costs nothing and cannot drift.

## 1.54 — the song name, and the rename that reaches the Deluge (12 Dec 2026)

The last piece of what he asked for on 12 Dec: *Also, the song name in the app should be read only with an
edit button. When I change the name, a confirmation should be shown because it will rename all references to
that id/song in the app and on the deluge.*

**The last four words were the whole thing, and the first reading of them was wrong.** It looked as though a
name change was a Drive-only affair — the Deluge's pattern files are named by pattern ID, and a pattern ID
carries the song's ID, not its name. Then `send.target_path` turned out to put a song's pattern in
`PATTERNS/RHYTHMIC/KIT/<the song's whole label>/`, folder and all. So the name is on the instrument, in the
one place he actually reads when he picks a pattern, and a rename that stopped at Drive would leave the song
there twice — once under each name — the first time he sent anything afterwards.

**Which turned up a bug that had been there since 1.15.** Change genre has always moved the ID through every
file name on Drive and the song-copy folder in every library, and has never touched the card. Every genre
change he has ever made left the song's pattern folder behind on the Deluge under its old ID. It takes the
same fix, so it got it in the same release.

**The card half is `send.Plan` rename lines and nothing else.** A rename line is already what
`send._apply_line` carries out, what `send.record` writes to History and what `undo_plan` reverses, so moving
a song's folder on the card cost no new write path and inherited the read-back discipline. Writing a second
mover would have made four things in this app that write to that card.

**The order is the Deluge first, and that is a decision rather than a detail.** His answer when asked was to
refuse until the Deluge is connected, and reading the card first is what makes that true: the common failure
is that it isn't plugged in, and then nothing at all has happened. Done the other way round, the same failure
would leave the app's own record changed and the instrument naming a song the library no longer has — which
is the state the release exists to prevent, arrived at by the release itself.

**`_save_fields` stopped writing `d["name"]`**, which is the rule `d["kit"]` already keeps two fields below
it in the same function: a field that is filled from somewhere other than typing must not be written back on
every save, or the first time it is set from anywhere else it is silently reverted.

**Three things the tests caught rather than the code.**
`_deluge_read` filled the view unconditionally, and every caller until now was a send or a read started from
a window someone was looking at — so `lib` was always there. Songs can ask for a card folder to be moved
before Patterns has ever been opened, and the first run through crashed on exactly that.
`test_the_card_never_writes_the_kit` used the NAME as its witness that a save had happened; the name is no
longer written, so the witness became tags. A witness that is also the thing under test in another release is
a witness that will fail for the wrong reason eventually.
And the first draft of the rename tests reached for `studio.songs[0]` and skipped themselves when it was
empty: `make_studio` lays down two bare song FOLDERS and no cards. Seven tests passed by not running. They
build their own songs now — a skipped test is worse than a failing one, because it reports as green.

## 1.55 — the library moves into songs (12 Dec 2026)

The last step of the change he asked for on 12 Dec: *I want to move away from generic genre-based
patterns to song-specific patterns.* Nineteen patterns were already in the library under the old scheme,
and his answer to what should become of them was to move the ones a song uses into that song's folder and
get rid of the rest.

**It waited for a Read Deluge, and the read is what settled the shape of it.** On 12 Dec at 16:21 he
updated to 1.54 and read the instrument, and all nine cards came back saying the same thing: **not one of
his songs plays a library pattern exactly.** Forty-two clip lines, zero exact matches, two near matches
(IB01's clip 6 → IBDR001 at 92%, IM02's clip 8 → WEDR002 at 93%) and two typed lines (IBDR001 on IB01,
WEDR001 on WE01). Three patterns named out of nineteen, and none of them by the strongest evidence there
could have been.

So the feature is built around **grading the evidence rather than hiding it**. A line he typed on a card
is his own association; a near match is the matcher's guess; the plan says which, per pattern, and each
row is tickable. A plan that said only "moves to IB01" for both would have been a plan that looked more
certain than the facts.

**`not_in_song` counts as his.** It was tempting to read it as "this song does not use this pattern", and
it says nearly the opposite: the pattern is on the card because he put it there, and the flag records that
the song's clips do not play it. WEDR001's entire case for going to WE01 is one of those lines.

**The card is left alone, and that is a choice.** A moved pattern's file is still on the Deluge under its
old name in its genre folder, and so are the sixteen trashed ones. 1.54 had just built the machinery to
move a song's folder on the card, so doing it here was available — and a bulk move on Drive and a bulk
move on the instrument inside one operation would make the two failures hard to tell apart, with the
instrument's being the one that fails for reasons outside the app. The dialog says how many files are
affected and that sending the moved ones again puts them right.

**Three things about getting the test right, all the same shape.** The window test first built its four
fixture patterns with identical notes, so they shared a content hash and the scan kept one — the same
mistake the 1.53 screenshot harness made four hours earlier. Then three of the four were rejected outright
with *"'WEDR001' isn't a pattern ID"*, because `make_studio` ships the built-in genre list and **WE, IB and
PA are his, not Studio Manager's** — a pattern whose genre code an install does not know is filed as a
problem and never reaches `lib.claude` at all. Both were found by instrumenting the real window rather than
reasoning about it, after two wrong guesses in a row.

**And the one it proves.** `test_not_one_of_his_songs_plays_a_library_pattern_exactly` holds his real card
data and asserts the finding this whole release rests on. If that ever stops being true, the feature needs
a third and stronger grade before it is used again.

## 1.56 — changes made on the Deluge cycle back (12 Dec 2026)

Nigel, after the library moved into songs: *Patterns will be developed and cycled, and at some point will
be modified on the deluge. The changes should cycle back into the original pattern. For example, for IM02,
IM02 DR Drums was slightly modified but is definitely used in the song. There needs to be a way to keep
them in sync.*

He had spotted something the app already knew and was wasting. Read Deluge had been reporting "clip 8 is
93% of WEDR002" since 1.48.1 — which is the app saying *this song plays a changed version of its own
pattern* and then doing nothing whatever about it. The information was on the card; only the offer was
missing.

**Three decisions, asked before any of it was built.** The change lives in the CLIP, not in a pattern file
saved back out on the card — so the source is the song's own XML, which `deluge.keep_copy` has been keeping
a dated copy of since 1.47, which in turn means the offer can be made at any time rather than only in the
instant a read finishes. The old version is ARCHIVED and the ID kept, so `IM02 DR` stays `IM02 DR` and the
song's card goes on pointing at it. And it is offered after Read Deluge, which is the one moment the app
already knows the answer.

**The part that had to be got right is the rows, and it was nearly got wrong.** A send writes the pattern
TRANSLATED — his `DEFAULT_SENDS` is MPC — so a clip loaded from one of those files comes back in MPC's
rows. Measured on his own data: a DRUMS-2 pattern on rows `[0, 2, 4, 5, 6, 13]` goes out on MPC rows
`[1, 3, 4, 7, 11, 16]`. Taking such a clip in as though its rows were the pattern's own would move every
voice in his library by one or more rows, silently, and the result would still parse, still open, still
look like a pattern. It is the worst shape of bug this app can have and it would have been the default
implementation.

So `model.standard_of` MEASURES which standard a clip is in — translating the pattern into each and
keeping the best fit — and `model.rows_back` inverts it. The round trip is exact in both standards, which
is the first test in the file and the one to re-read before touching any of it.

**The inverse cannot be one-to-one, and says so.** DRUMS-2's three Perc / FX voices share one row, so a row
that several voices map onto comes back as the first of them in `VOICE_ORDER` — the same rule `row_names`
already uses to decide which voice names a shared row. A row with no voice at all is reported, not guessed.

**Two things the tests taught rather than confirmed.** `closeness` is shared-over-union, so the SIZE of a
pattern decides what a tweak scores: one moved note in an eight-note fixture is 0.78, which is below the
0.85 tick bar, while one in his real 85-note IM02 is 0.93. The first draft used eight notes and read as
"a tweak looks like a different pattern" — a fact about the fixture, not about the feature. And the window
test runs on `tests/data/real_pt01.XML`, his own song as the Deluge saved it on 28 Nov, because a song file
built by hand would have been testing the builder.

**`model.notes_to_dict` came out of `pattern_to_dict`** so both writers share one encoding. The take-back
rewrites only a file's notes and leaves every other field alone, and a second copy of that loop would have
been a thing to keep in step for ever.

## 1.56.1 — and then the card has to be told (12 Dec 2026)

He ran it the same evening and came back with eight words: *when i take them in, nothing changes on the
song card.*

He was right, and the reason is a seam 1.56 never looked at. A card's pattern lines are written by a READ,
and a read was the only thing in the app that had ever asked which pattern a clip is. So the take-back
could rewrite `PT01 DR` to be exactly what the Deluge plays, and the card went on saying what the last read
had worked out — *Clip 1 (closest to PT01 DR Drums, 99%)*. The one place he would look to see that the two
were in sync was the one place still reporting the drift. The feature worked; it just said nothing.

**It needs no device, which is the whole reason this is small.** `keep_copy` has kept a dated copy of every
song file read since 1.47, and that copy is where the take-back read its clips from in the first place. So
re-matching is a second pass over a file already on the PC: `deluge.rematch` parses it and runs
`_apply_patterns` again, and the line stops being a near miss and becomes the pattern.

**The two have to read the same file.** A clip number only means anything against the file it was counted
in, so `deluge.newest_kept` is now the one finder for the kept copies and `takeback.song_xml` goes through
it rather than keeping a second copy of this module's naming convention. The import is function-local,
because nothing else in `sm/patterns/` reaches up out of the section.

**The trap is the cache, and it is in the tests rather than in a comment.** `Studio.pattern_hashes` is
built once and kept, deliberately — it opens and hashes every pattern, and only Read Deluge needs it. A
re-match that skipped `read_patterns()` would therefore match the clips against the library as it was
BEFORE the take-back and change precisely nothing: the same bug, moved one step along and much harder to
see. `rematch_songs` re-reads once, before it looks at a single card, and `tests/test_rematch.py` asserts
the stale-cache version fails.

**Two things are deliberately left alone.** A song with no kept copy has never been read, which is not the
same as a song with no clips, so its lines are not touched; and a kept file that will not parse is treated
the same way. Blanking a card because a file was unreadable would be the app forgetting what it knew.

## 1.57 — DRUMS-3 (12 Dec 2026)

Nigel: *Migrate to the drums-3 standard.* The brief is `claude/drums-3-migration-brief.md` in the Music
Studio project, and every rule below was settled by ear on his MPC that afternoon, one kit at a time.

**The first attempt rewrote the note map and failed the tap test.** It was 1.33's approach with a new table:
leave every sound on its pad and point notes 36-51 at the right ones. On the four test kits he reported *not
in the correct sequence* — the drums answered the right notes, but a player tapping A01 to A16 heard Akai's
order, which is what he actually plays. So DRUMS-3 **moves the sounds**: the instrument on a pad, its pad
group, its colour, every per-pad Q-Link, and the mute and simultaneous-play targets that point at it, and
sets the map back to Akai's chromatic default. `sm/kits/library/mpcmove.py` is that move. A mute target is a
1-BASED pad number with 0 for none, which is why the first dry run refused 69 kits; a pad with no sound that
only mutes others is a **stop pad** and is carried with the leftovers, because it is a control, not a gap.

**Bank B is bank A again, and the rest follows on** (his two answers, in that order): a second kick, snare
or hat goes on the bank-B pad matching its bank-A one, and everything left goes immediately after the last
mirrored pad, into bank C only when B16 is taken. Perc / FX 2-4 fill from the kit's extra percussion in pad
order, and **"RS" is a rimshot** — as a whole word, so `CRS` is not.

**Akai's type word is evidence when a name says nothing else.** Three kits named their kick `Kik-Groove`, and
the spelled-out *Groove* outranked the short form, so they placed no kick and were refused. `akai_type_word`
reads the `<genre>-<type>-` slot Akai writes into every sample name, only when the whole name has placed
nothing. 491 of 491 recorded kits then converted and proved in the dry run
(`claude/drums-3-dry-run-2026-12-12.md`), with exactly those three changing.

**Every write is proved, not trusted**: the result is parsed and compared with the permutation the plan
intended, the JSON is patched as text so Akai's floats survive, and the older MPC-V XML programs (F9 Neptune,
the Techno packs) go through their own path with the same proof.

**A chromatic map stopped meaning anything, which is the part that touched the rest of the app.** Since
1.41.2 `looks_normalized` refused Akai's default map, because 33 kits restored by the installer had been
adopted as normalized work. A DRUMS-3 kit carries that same map. So the question moved from the map to the
sounds: `mpcmove.is_drums3_layout` is a chromatic map AND a plan that finds nothing to move. An untouched
Akai kit is chromatic and still has things to move, so the 1.41.2 guard holds from the other side.

**Old entries read by their own standard.** The record now stores which standard a kit was written in; an
entry from 1.33-1.56 says `MPC` (or nothing, which means MPC) and is judged by MPC's notes, so updating does
not make 454 kits read as lost on the day before they are converted.

**The send moves once.** `DEFAULT_SENDS` is DRUMS-3, but a saved tick wins and every PC that had opened the
card held `["MPC"]`, so `migrations._drums3_send` moves exactly that choice and records in ui.json that it
has, so MPC ticked again on purpose stays ticked.

**Kick 2 and Vocal hits are dropped from patterns, as the brief says** — the send line names them. Whether a
pattern's rumble should instead play the second kick on B01 was asked and not yet answered.

The batch conversion of the card itself runs outside the app (`tools/drums3`), as he chose, and imports the
kit move from `mpcmove` so the two cannot drift apart.

## 1.57.1 — a rumble plays the second kick (12 Dec 2026)

The one question 1.57 left open, answered in four words: *rumble on second kick*. Kick 2 was dropped from
patterns as the brief said, which threw away every rumble hit in his library; bank B's mirror had already put
each kit's second kick on B01, so the rumble now plays there, note 52, row 16 of the Deluge kit.

**The pad has to be kept even when there is nothing to put on it.** The leftover rule (*anything else
immediately following*) started on B01 whenever a kit had no bank-B mirrors at all, so on those kits a rumble
would have fired a loop or a vocal chop. B01 is now always the second kick's: empty on a kit without one, so
the hit is silent rather than wrong. Over the 491 staged kits this moved exactly the 11 with no mirrors and no
others — including none of the four he had approved by ear — and 385 kits do have a second kick for it to play.

**The Kits window's Voices column stays "of 16"**: it counts bank A, and the rumble is a second kick rather
than a voice the kit must supply.

## 1.57.2 — toms by nearest pitch, and the card converted (12 Dec 2026)

The full run checked every converted kit by planning it again: a kit in DRUMS-3 must plan to move nothing.
Five did not — KEMP007, KEMP008, KEMP032, KEMP078 and YEMP013 F9 Mercury — and all five for one reason: a tom
named with two pitch words (*Mid Low*, *Mid Hi*) was read by whichever word matched first, and a tom that lost
its pitch that way fell into the pad-order fill. Mercury had its mid-low tom on the low-tom pad.

**A named tom now goes to the pad nearest its pitch** (`mpcnorm._tom_score`: low 0, mid-low 1, mid 2, mid-high
3, high 4), and only toms with no pitch word fill the remaining tom pads in pad order. Two drafts before it
were wrong in instructive ways: changing the name tie-break moved 29 kits including the approved HTMP007 and
all twenty BFD kits, and letting mid fall back to a high tom broke bank B's mirror. The rule that shipped
changes exactly those five, leaves all 491 stable under a second plan, and moves none of the four he approved.

The card was converted with this rule, so 1.57.2 has to be what reads it: under 1.57.1 those five plan a
move and `state_of` calls them lost. The kit record was rewritten from the converted files themselves —
`MovePlan(file).identity` and the file's SHA-1 for every one of the 491, standard DRUMS-3 — and the old record
kept beside it. Thirteen kits read back off the card matched what was written byte for byte.

## 1.58 — the library is DRUMS-3, and DRUMS-2 is retired (12 Dec 2026)

Nigel, 12 Dec 2026: *Review Studio Manager for all references to DRUMS-2 and make sure that they are now
DRUMS-3*. The review found DRUMS-2 still doing real work after 1.57: the pattern library was saved in it,
Request patterns asked Claude to write in it, a MIDI import landed in it, Kits judged a Deluge kit against
it, and the sample types and the step view were laid out by it. Asked how far to go, he chose the **full
switch** — the library is written in DRUMS-3, not only sent in it — with DRUMS-2's Vocal notes **dropped**,
and the spec left for later.

**DRUMS-2 was retired the way DRUMS-1 was in 1.50**, not deleted: its rows are frozen (`standards.D2_ROWS`),
a file in it is brought across on the way in, and it stays READABLE (`standards.FROZEN`) because every
Deluge song saved before 1.57 holds its drum clips in its rows. Without that, the first Read Deluge after
the switch would have reported his whole library as missing from his songs again — the 1.48.1 bug by
another route. The PT01 fixtures caught it: the clip matching and the take-back tests went red until
`song_hashes`, `standard_of`, `rows_back` and `Studio.pattern_notes` measured in DRUMS-2 as well.

**The hash moved, and that was the risk worth the most care** (1.33.4). DRUMS-2's names are the voices
themselves, so a converted file keeps every note name; but the snare goes from row 2 to row 1, and the hash
is over the row index. A file sent in DRUMS-3 since 1.57 is unaffected — its hash is now the pattern's own.
A file sent untranslated before 1.58 is recognised as "old" through two routes (the migration's
`drums2-hashes.json`, written before each file changes, and the DRUMS-2 hash worked out at each scan), and
a MIDI import's ID and genre are re-keyed. Two bugs of one shape were caught on the way: DRUMS-3 is a notes
standard, so `place` gives a NOTE, and both the MIDI import and the Deluge kit verdict asked for a row with
it — the import would have put a kick on row 36.

The Deluge kit verdict also learned that DRUMS-3's four Perc / FX rows take any perc in any order (his
template's congas were flagged as wrong for being Perc / FX 3 rather than 1) and that a kit stopping before
the optional rumble row is not short.

## 1.59 — the Request dialog takes the song's facts and the sections (12 Dec 2026)

Nigel: *The genre, bpm, and key should inherit from the song. Sections should be pickable. Number of versions
can be removed because that will come from what is selected in sections. The chorus will always default as
the main pattern, with variations usually built off of that. Make sure that no drums2 wording is in the
request.* 1.51 had greyed out genre, key and scale for a song but left them showing whatever they opened on,
and showed the tempo only as a placeholder — so the dialog said one thing and the request another. Now the
song's values are shown and locked. Sections, which only variations could use, decide what is asked for:
one pattern per ticked section, with Chorus ticked by default as the main pattern and the others written as
variations of it. The request text had no DRUMS-2 wording left after 1.58; a test now walks every mode and
part to keep it that way, and the last mention, in a code comment, went too.

## 1.60 — Request patterns is New or Replace, and sections carry letters (13 Dec 2026)

Nigel, 13 Dec 2026, after using 1.59 on IM02 Glass Choir: *1. When I request a new pattern for another part
other than chorus it duplicates the chorus 2. The first request doesn't name the section 3. The section names
are duplicated, such as intro intro 4. I don't know what the MPC checkbox does. We need to remove the
variation functionality because all requests will be new. Requests that would duplicate a section would have
a letter added, such as Intro A, Intro B. The first request should assume that duplicates will come so always
start with Intro A, Main A, etc. If a pattern is deleted, form example Main A, then reuse the name Main A,
don't create a new one. The request type should be either new or replace. If replace, the drop down should
show the existing patterns for that song and the request should be populated with the selected pattern's
section etc.*

Asked before building: he kept **Chorus** (he had written "Main" by mistake); Replace keeps the ID and
**deletes the old one, no Archive copy**; IDs read `IM02 DR Intro A`; and the patterns already on IM02 were
renamed to the scheme (Chorus -> Chorus A, Chorus2 -> Chorus B, Intro -> Intro A, IM02 DR -> Intro B).

Bugs 1 and 2 were one design: 1.59 ticked Chorus by default and made every other ticked section a variation
of it, and a request with nothing ticked minted a bare `IM02 DR`. Bug 3 was `Pattern.label` = ID + name,
with the ID already ending in the name. Bug 4 was the "Also suits" row, which asked a DRUMS-3 pattern to suit
MPC — the same layout since 1.57.

The one thing his request did not mention and that had to change with it: reusing a deleted pattern's ID
would have let `write_song_feedback` drop the old pattern's gone entry the moment the new one appeared — it
treated a live ID as an Undo. Gone entries carry the pattern's hash now, and a new pattern under an old ID
keeps the old reason as `"<ID> (gone <date>)"`.

## 1.61 — one pattern per part per section, and no letters (13 Dec 2026)

Nigel, the same evening as 1.60: *It's too difficult to keep track of variations on requests. I just want
the request to nail a section, then update the section either by a request or by the deluge section
changing. So no more A, B, C. I also want the ability to remove a section entirely.*

Asked before building, and his answers: **one part at a time**; keep **New or Replace** *just to make sure
I don't do something stupid*, so New now refuses a section the song already has for that part; the app
**warns** before a Replace writes over changes made on the Deluge; **Remove section keeps the clips** in the
Deluge song; and for the sections 1.60 had already lettered, **keep the latest**. He also narrowed a
standing rule while answering: the Studio Cleanup list is only for what the app or Claude cannot delete
itself, so the older lettered patterns go through `sm/deletion.py` rather than onto that list.

What 1.60 had built that went: `letters()`, the letter in `next_song_ids`, the section ticks. What stayed:
Replace keeping no copy, the take-back archiving, and the hash on a gone entry — which matters more now,
because every pattern a section ever has shares its one ID.

The spec PDF was not revised for this release; it has not been rebuilt since 1.33, and this file and
CLAUDE.md are where the design has been recorded since.

## 1.61.1 — Glass Choir's duplicates (13 Dec 2026)

Nigel, straight after 1.61.0: *I still have a ton of duplicate patterns in Glass Choir*. Read off Drive, his
`Patterns\Songs\IM02 Glass Choir` held eight files and four patterns: the 1.60 rename that morning had
written `Chorus A`, `Chorus B`, `Intro A` and `Intro B` beside `IM02 DR Chorus`, `IM02 DR Chorus2`,
`IM02 DR Intro` and `IM02 DR`, byte-identical in notes, and nothing removed the old names (the Drive
connector cannot). 1.61.0's tidy then found `IM02 DR Chorus` and `IM02 DR Intro` already there and, by its
own rule, left both groups alone — so nothing changed.

The fix tells a leftover from a pattern of his own by its NOTES: a plain file that plays the same as one of
the lettered ones is a copy and is written over; anything else is still left alone. And it adds the step the
first version lacked, duplicates by notes in any song folder. Glass Choir ends with one drum Chorus (B, the
newer take) and one drum Intro (B, "Intro (steady)", revision 3, the one taken in from the Deluge); the
other takes are in Patterns' trash, where History › Deleted can bring them back. His eight files ship as
`tests/data/glass_choir` and the test runs on them.



## 1.62 — Effects (14 Dec 2026)

Nigel: *I need a place to save settings for my outboard effects for each song. The printed page would include
settings for all devices on one page by device/effect from the song page. The settings would be managed
individually by device in the app as well as a patch ... It would include all settings, including those that
are secondary on the device. There would be default studio settings, then those that are specific to a song.*
His choices the same day: the three pedals and the CQ-18T's effects and sends, **with fader levels per song**;
room for future pedals; a song's setting a **full copy**; **records only** for now; the spec first (v1.62,
section 30), then *update the app*.

Three decisions worth knowing before changing it. **A song copy's ID is its FILE name, never a field**, and
the card says only `"effects": {"MR": "song"}` — so Change genre and Rename carry the copies through
`songcopies.copy_dirs` with nothing of their own (spec 30.6 showed the copy's ID on the card; the word `song`
is what makes a rename safe). **"Not noted" is a value**: most hold-Bypass settings were never written down,
so a default that guessed them would print a confident wrong answer on the sheet. **The devices are data**:
the four built in are definitions in `sm/effects/devices.py`, and his own in `Effects\_Studio Manager\Devices`
win for a code, the genres.json arrangement again.

The sheet's page break is measured, not guessed: `sheet._splits` lays the document out once at print_'s own
96-dpi page size and, if the mixer's heading and its FX units land on different pages, builds it again with
the mixer on a page of its own (the spec had only the FX units continuing; a channel table cut from its header
is worse).



## 1.63 — Building MPC kits (15 Dec 2026)

Nigel: *I would like the ability to be able to assemble my own MPC kits from samples in the app. It would use
the current drum standard (drums-3) and allow me to select and audition samples while building the kit. I
would then be able to sync the kit with the MPC.* His choices the same day: a built kit is **either** a library
kit with a genre ID (`PGMP012`) or a song kit named for the song (`PG04 Ember Kit`), chosen when it is made;
samples come from the **Samples library**; a pad sets **level, tune, pan and choke**; sync is **two-way**. Then:
a bench check first, the spec (v1.63, section 31), and *proceed*.

**Bench check 37 came first, and it is what the module rests on.** Appendix A had asked since v1.30 whether a
program the APP wrote would load. Nigel saved an empty drum program from the MPC (`ZZ00 Blank`, now
`sm/data/mpc-blank-drum.xpm`), the app wrote seventeen library samples and five settings into it as
`ZZ98 Built Kit`, and on the instrument every pad played its sample and every setting showed and behaved as
written. The fields are in `mpcbuild.apply_pad`'s docstring and the project's
`claude/mpc-bench-test/findings-2026-12-15-built-kit.md`. Two measurements from it matter later: Akai's
default pad level 0.70794576 is exactly −3 dB, so `mixable.volume` is a linear gain; and a dump of the blank
with `indent=4` is the MPC's own text except one float's seventeenth digit, which parses to the same double —
which is why a built kit MAY be re-serialised while Akai's programs (spec 29.2) may not.

Decisions worth knowing before changing it. **An edit only touches what the builder sets**: a kit is loaded
from its own program, and a filter or a second layer set on the MPC survives every save and sync — the app
never rebuilds a kit from what it knows. **Sync is fingerprints, never dates**, and a kit remembers every
fingerprint it has had (`sync.seen`): the first draft knew only the last sent and the last taken in, and after
taking a kit in from the internal drive it read the card's older copy as a change made on the instrument. A
stale copy is something to send over, not to take back. **The card's `Kits\` is the app's**, and the two walks
of the whole card leave its top level out (`mpcnorm.find_programs`, `card.MpcCard.scan`): otherwise MPC kits…
would offer to normalize kits that are already DRUMS-3 and Samples would list their WAVs as Akai's factory
content. **The samples are copies inside the kit**, named by sample ID: a kit keeps playing the same after a
library sample is retyped, renamed or deleted.

## 1.64 — The Syntakt stands in for the MPC (16 Dec 2026)

Nigel, after working out a DRUMS-3 mapping for his Syntakt in chat: *I'm using the syntakt as a substitute for
the mpc at the moment. I indeed need the mapping kept in the app*. Of the two shapes offered — the mapping as a
record on the card, or the record plus the app writing the Deluge kit — he chose the second.

**The mapping is his, row by row.** The Syntakt has twelve tracks (1–8 digital, 9–11 analog drum, 12 the analog
cymbal track) and notes 0–11 trigger tracks 1–12 at their set pitch on a track channel or the Auto Channel. The
first proposal put the toms on analog 11 and the rim on digital 3; he swapped them. Ride and crash share track 12
(*I don't want both to sound together*); the three toms share track 3, Perc/FX 1+3 share 6 and 2+4 share 7, and
the rumble has digital 8. Channel 10, his choice, because the Syntakt is taking the MPC's place. Pitched notes on
a track's own channel were offered as the way to make shared voices sound different and not taken up.

**The Syntakt is NOT a Deluge kit standard**, and that is the design. It has no `base`, so nothing can be sent in
it and `model.LAYOUTS` never sees it. Patterns go in DRUMS-3 as always; `kits/library/drumkits.py` writes a
Deluge kit with DRUMS-3's seventeen rows, each sending the Syntakt note for its voice, so the folding of sixteen
voices onto twelve tracks happens in the KIT. A Syntakt standard WITH a base would have folded the rows of every
sent pattern instead, and a pattern would then need a second file per machine. `mapping.reach` has a third word
for it, `"kit"`. `standards.text` shows `track 9 · note 8 (G#-2)` for a standard with `track_notes`, and
`parse` reads that cell back by its "note", because the first number in it is the track.

**The kit writer is the Patterns send, reused**: `send.Line`/`Plan`/`apply` (temporary name, read back, then
renamed; the replaced kit to SM_TRASH), `send.record`, and `send.undo_plan`/`apply_undo`, which refuses a file
whose hash has moved — a kit saved again on the Deluge. The history is `Kits\_Studio Manager\deluge-kits.json`.
The rows come from a MIDI row his own Deluge wrote (`sm/data/deluge-midi-kit.XML`, the same capture as
`tests/data/kits/Mpc.XML`), the way `tools/drums3/drums3.py` built his MPC kit on 12 Dec. Kits › Deluge drum
kits… writes either machine's kit, so swapping back to the MPC is the same button.

## 1.66.1 — a song copy already on Drive (17 Dec 2026)

ER01's four Effects settings were put on Drive from outside the app, and Make song copy on the card found them
(`make_song_copy` raises FileExistsError, which the card treats as "use it") and pointed the card at them — but
only re-read the library when the Effects section was open. With it closed the card read the cached library,
which predated the files, so every line said the song's copy wasn't there. The card now re-reads the library
after pointing it, whichever way the copy came.

## 1.66 — song files named `<ID> <name>` (17 Dec 2026)

Straight after 1.65, Nigel: *the file name on the deluge should contain the song id and as much as the song name
as will fit. For example, ER01 Iridium.* Asked what limits "as will fit", he chose no practical limit (the
Deluge's FatFs takes 255-character names and its screen scrolls), and asked for every song, not only one being
renamed. So the 1.65 rule, which changed a name only where the file already carried one, became a single name
for every song file, and the Read Deluge catch-up offers it for any file that is behind. The version letters stay,
because they are the only thing telling two saves of one song apart.

## 1.65 — The song file follows the song on the Deluge (17 Dec 2026)

Nigel: *When i read the deluge in the app none of my new songs come in, like sketches*, then *The song is not
being renamed on the deluge*. Change genre and Rename had moved a song's pattern folder and files on the card
since 1.54, but never its file in SONGS. A sketch ZZ03 that became ER01 was still `ZZ03.XML` on the Deluge, Read
Deluge matched it to no card, and nothing said why. Before reaching that, the firmware's USB directory listing
(`smsysex.cpp`, `getDirEntries`) was read to rule out a truncated listing: it pages correctly, and Rohan's FatFs
keeps `altname` filled for every entry, so a short 8.3 name does not end the list early.

He agreed four things: the song file moves on a genre change; on a rename where the file carries the name; both
Deluge-first through the existing rename lines, history and Undo; and a one-time catch-up driven by history.txt,
offered after every Read Deluge, for the songs changed before this release.

## 1.67 — the Iridium as a target (17 Dec 2026)

Nigel: *I really need to be able to manage presets on the iridium. I need to be able to have the same treatment as
the take 5 or sub37.* 1.49 had written the Iridium down as a file library with no route to it, so the first job was
the bench, in a day of checks on his own instrument:

- **USB** was tried first, at his asking (*is there no way to see if there is a way to do this over usb or midi?*).
  The Iridium ignores a Universal Identity Request, answers MIDI-CI Discovery (Waldorf 3E 00 00, model 2C 00,
  firmware 4.0.5.0) with a capability byte of 0x00, and then answers Property Exchange anyway: DeviceInfo,
  ChannelList, ProgramList, X-ParameterList, X-ProgramEdit - **every one `canSet: none`**. ProgramList is 128
  placeholders. ChannelList's `programTitle` is the loaded patch's name, which is the one thing worth having, so
  that is all `sm/patches/midi/midici.py` asks. It needed MIDI USB In AND Out On; it answered in MIDI 2.0 mode.
  Only universal SysEx was ever sent: never Waldorf's 3E, after the Sub 37's opcode sweep.
- **The card** (bench checks 45-50, on a USB stick): Import shows everything, asks a start slot and offers
  *overwrite existing entries*; without it a taken slot pushes the patch to the next free one (8000 -> 8001);
  a renamed first layer is the name the Load page shows, and both layers play; bank Songs is not shown on the Load
  page but the patch is in it; Export needs a folder, makes `export-NNN` in it and names every file
  `<five-digit slot>-<name>.qpat`; **an export is byte for byte what was imported** (SHA-256 checked, even the
  factory file's 2017 date survived), so a file's hash is identity across the trip; and several files import in
  **file-name order** (written 3, 2, 1, they landed 1, 2, 3), with overwrite off and on.

His choices: the microSD card (a USB stick works the same); send, song patches by ID, factory marks and locks; **no
backups**; no program change from the Deluge - he loads by hand; factory patches shown at their factory slots and
the rest of the record kept by hand; and, from *I have been using 7000* and *use 7000s for all of my song slots and
export everything in 7000s* to *I could also import all 7000s, perhaps a way to keep in sync?*, **Sync 7000s**:
export the range, compare by hash against the app's song copies and the last sync, write the whole set back
packed from 7000, delete the range and import with overwrite on. Late the same evening: *I will need to
occasionally refresh a factory slot that i accidentally changed or deleted* - Restore factory slots.

Three things the build had to get right that the plan did not spell out:

- **An old export must never be read as the Iridium now.** After a sync the export on the card predates it, and
  reading it would turn every change made in the app since into "a change on the Iridium" and undo it. Export keeps
  the files' own dates, so `stale_export` compares the export FOLDER's date and remembers the folder it read.
  With no new export the sync refuses, unless he says the 7000s are empty: it deletes the range, so it has to see
  it first.
- **A song copy taken back in replaces the app's copy** rather than sitting beside it, through `sm/deletion.py`
  (Undo works), and `SongLinks.replaced` moves the card's line to the new sound - otherwise the card would point
  at a sound that had gone while `link_patch_copies` added a second line.
- **The slot record lives on Drive** (`Patches\_Studio Manager\iridium.json`) and holds only what is NOT the
  factory layout: the factory slots are read from the factory files' names every time, so 1,248 entries are never
  written down twice and a re-scan of the factory set is the whole of "reset".

## 1.67.1 — the Iridium's slot in the list (17 Dec 2026)

Nigel, the first evening with 1.67: *the patches shown under target for the iridium must show the slot number.*
The list knew only whether a patch was on a synth (shaded) and its places in a tooltip. A **Slot** column now
shows the slots on the patch's OWN synth (`search` `slots`, ordered by bank and slot) and sorts on the first one
as a number (`first_slot`), so 202 comes before 1300. It sits beside the ID, and TARGETS › IRIDIUM opens sorted
by it. The Take 5 and Sub 37 get the column too; their target is the bank grid, so it shows in the other lists.

The same evening: *the rows are also alternating have too much contrast in dark mode. use dark grey (match the
system) instead of white.* Patches painted "on a synth now" rows `#e7e7e7` with dark text in both themes - the
1.0 rule that the app's highlights are light and carry their own ink - and under TARGETS every row is on the
synth, so in dark mode the list was white bars. `theme.picked()` is now the system's Base a step lighter in dark
mode (a true grey) with the system's own text, used by the model and by `paint`; and `style.no_blue` takes the
dark stripe from Base the same way instead of a fixed `#2b2b2b`, and re-applies itself when Windows switches
scheme, since Qt hands over a fresh palette then.

## 1.68 — one menu per synth, "preset", and reading the whole Iridium (17 Dec 2026)

It began with a count: *the iridium shows only 1245 patches in the app, but on the device it shows 3099.* The app
knew only what its factory files and its own sends said, so Nigel asked for the Iridium to be read the way the
others are (*we need to keep the workflow in line with other synths*), and from there for the toolbar itself:
*i want each synth to have it's own item in the menu bar at the top, then include every action that can be taken
from it under that*, shown to him as a mockup before anything was built. Then the words: *Call Read from Iridium...
Get from synth... like the others*; a Back up for the Iridium *now that we have decided to dump all the patches*;
Mark factory presets for it too (*we will be pulling the factory synths from the Iridium just like the others*);
*Change Sync 7000s to Sync song patches*; and *change the word patch to preset universally because it is
confusing*. "Initialize factory presets" was going to become "Restore factory presets" until it was pointed out
that on the other synths it writes nothing - it reads and marks - so it is **Mark factory presets**, and Restore
is the Iridium's own (Waldorf's files back on the card). "Refresh what is on it" and "Rescan" were *unclear*:
**Update the slot list** and **Reload library**.

Three decisions worth keeping:

- **An Iridium read is an Export of every slot** (`iridium.exports`, `read_folder`, `set_whole`). Export writes
  every file by slot and byte for byte, so the folder IS the instrument. A read sets the record to exactly the
  export - a slot not in it is EMPTY - which is what makes the count match. The dialog lists every export folder
  on the card and warns when the one picked does not start at slot 1, because a partial export read as the whole
  instrument would empty everything it left out.
- **Mark factory presets makes the record's `factory` map the factory layout** (`factory_slots(db, rec)` reads it
  before the file names), copies any preset with no Sources › Factory copy into Sources › Factory (that copy is what
  FACTORY_SQL marks F), and **forgets the last sync**: a factory reset clears 7000-7999, so a remembered sync would
  read every song preset as "gone on the Iridium" and drop it. Forgotten, the next sync puts them all back.
- **"Preset" is the word on screen, not on Drive.** Every string the app shows was converted by a script that skips
  docstrings, SQL and one-word keys, and keeps the phrases that name the Drive folder (Studio › Patches, the Patches
  folder, Patches › Iridium › Backups) or the old Patch Manager. The folder, the section's internal key `patches`,
  the database and the code keep their names: renaming the folder would move his whole library for a word.

## 1.68.1 — a sketch's Iridium presets take its new ID (17 Dec 2026)

Nigel, setting up the first full read: *what about sketch songs with zz*. They were fine as song presets - ZZ is a
genre like any other - but Change genre moved the song's preset FOLDER and renamed its FILES, and an Iridium
preset's name is inside the file: it is what the Load page lists and what Sync song presets matches by. So a
sketch that became ER01 would have gone on showing as ZZ06 on the instrument. `regenre.plan` now lists the
Iridium presets named by the song (`Plan.presets`, in the confirmation) and `run` renames them inside with
`iridium.rename`, which re-reads the file and changes nothing else. The rewrite changes the file's hash, so the
card's line takes the new hash and drops its origin, and `Studio.follow_ids` now places a line that has a hash and
no origin once the library has read the new file - rather than leaving it pointing at the old preset, which the
library keeps after its file has gone.


## 1.68.2 — presets under an old song ID catch up (17 Dec 2026)

Nigel, after his first full read: *preset zz06 still has its old name*. ZZ06 had become ER01 that afternoon, under
1.68.0, so 1.68.1's rename never ran for it - and Get from synth then found a preset called ZZ06 with no card of
that name and filed it under `Iridium\Songs\ZZ06`, a song that no longer exists. The Deluge got the same catch-up
in 1.65; this is the Iridium's. Studio's history.txt holds every Change genre, and `songmove.id_changes` follows
them through, so `iridium.follow_name` sends a preset named by an ID with NO card to the ID it became - only if
that one HAS a card, so nothing is guessed. Three places follow it:

- **The library** (`behind` / `catch_up` / `leftovers`, `IridiumMixin.iridium_catch_up`): after Get from synth and
  before Sync song presets, the app asks to rename such a copy inside and move it into its song's presets; the old
  copy, or its folder when that held nothing else, goes to the library's trash through `sm/deletion.py`, and
  `SongLinks.replaced` puts the card on the new one. It says nothing when nothing is behind.
- **Sync song presets** reads the export through `follow_export`, so ZZ06 on the Iridium IS ER01 renamed - in step
  with the app's copy, and the set written back carries the new name. Without it the empty last sync would have read
  ZZ06 as "new on the Iridium" and brought it straight back into the library.
- **Get from synth** keeps an unseen ZZ06A as ER01A, and skips one whose renamed copy the library already has. The
  SLOT record is not followed: it says what the Iridium really holds until the next sync changes it.

Found on the way: `iridium.app_songs` joined the scanner's path onto the library root, but the scanner stores the
WHOLE path, so every song copy's path pointed nowhere - which also meant Sync's take-in (1.67) never moved the
older copy it replaced to the trash. Fixed, and the new test reads a copy through that path.

## 1.68.3 — Sync song presets without a new export, when nothing changed on the Iridium (17 Dec 2026)

Nigel, the same evening: *it identified a song being renamed, but then it doesn't try to send it to the iridium with
the new name*. 1.68.2's catch-up ran when he opened Sync song presets and renamed ZZ06 to ER01 in the library, and
then the sync refused: his ALL export had been spent by a sync at 21:06, and the sync will not plan without seeing
the 7000s as they are now. That rule is right - it is what stops an old export undoing changes made on the
instrument - but it cost a trip to the Iridium when nothing had changed there. So the dialog now offers **Nothing has
changed on the Iridium since the last sync**: the set that sync wrote is still in the card's `Studio Manager\7000s`,
and `iridium.last_set` takes it as what the Iridium holds - only when the folder holds exactly what the record says
that sync wrote (name for name, hash for hash), and only after he confirms, because anything changed on the
instrument since would be lost.

## 1.68.4 — the Iridium's card says which way things go (18 Dec 2026)

Nigel: *the structure of the iridium card is confusing*. It was: his own exports (ALL, FACTORY, SONGS) at the
card's root, the app's files one level down under Studio Manager (7000s, To Iridium), and SM_TRASH at the root -
two directions mixed together and the app's half hidden. Now **1 To Iridium** holds what he Imports (Song presets,
Restore a factory preset) and **2 From Iridium** what he Exports into (All presets, Factory presets, Song presets),
numbered so the Iridium lists them in that order; Studio Manager keeps only the marker and the trash. Every read
starts on the newest export in its own folder and every instruction names it. His card is moved into the layout
once, nothing deleted.

**Whole restores were asked for and then dropped after a bench check.** He wanted 1 To Iridium to hold All presets
and Factory presets as restores; Import's behaviour with gaps was not known, so bench check 51 put
`08000-GAP TEST A` and `08010-GAP TEST B` on the card and imported both at 8000: B landed in **8001**. Import fills
slots one after another, so his factory set (23 runs between 1 and 3099) would take 23 Imports. He chose the
Iridium's own factory reset instead (back up, reset, Sync song presets), keeping Restore a factory preset for the
odd one. **Send to Iridium and Imported… went too** (*I think this is covered with song sync*).

## 1.68.5 — 1 To Iridium › Factory presets (18 Dec 2026)

Nigel: *Just call the Restore a factory preset folder to Factory presets*. The folder is named for what is in it,
the same way as on the From side. A card already laid out by 1.68.4 has the old folder moved by `tidy`, like the
rest of `OLD_PLACES`.

## 1.69 — one module per instrument, and effects that can be retired (18 Dec 2026)

Nigel: *make the app modular and flexible enough to add and remove synths and effects without gutting the app*;
asked how far, *it should include things like the deluge and mpc*; asked whether he wanted to describe a synth
himself in Settings, *I don't need the diy approach, one self-contained module per synth is really good*. Spec
section 33 is the design. Counting the places that named each instrument by its key: Take 5 25 files, Sub 37 23,
Iridium 17, Deluge 40, MPC 23 — which is why the Syntakt took two releases to remove and why the Iridium's first
scan crashed on the one table (`rebuild.EXT`) it had not been added to.

1.69 is the first step and changes nothing on screen except Retire. `sm/instruments` is a registry of five
descriptions, and every table that listed instruments by hand now reads them off the descriptions: Presets'
order, rebuilt set, file types, labels and folders, search words (the Iridium can be searched for by name now),
factory banks, audition and its notes, which synths are read over USB and how, the session's drivers and channels,
USB port words, tags-first typing, song copies and renaming; the song card's channels, clips, slot text and
program changes (and the Sound dialog's synth list, which had left the Iridium out); Change genre's rename inside
the file; Kits' codes and folders, with the Syntakt kept as RETIRED. `tests/test_instruments.py` freezes how many
times each file outside the packages still names an instrument; each 1.69.x step moves one instrument's code
into its package and lowers those numbers. Effects devices gained Retire / Bring back (spec 33.5).

**1.69.1 — the Iridium moved into its package (18 Dec 2026).** `sm/patches/library/iridium.py` became
`sm/instruments/iridium/card.py`, `qpat.py` and `midi/midici.py` moved beside it, and `ui/iridium_ui.py` became
`window.py`. Presets' window lost every `if key == "iridium"`: the description gained hooks (`menu`, `read`,
`row_menu`, `apply`, `presence`, `window_mixin`) and flags (`slots_as_list`, `onsynth_tip`, `copy_note`,
`presence_tips`), and the window mixes in whatever `window_mixin` each instrument returns. `main_window.py`'s count
in `ALLOWED` went from 47 to 35 and four files left it. The song-copy message's stale "Sync 7000s" went with it.

1.69.0 never shipped: its build and tests passed and the installed app hung on the clean PC, because the registry
imports `sm.instruments.<name>` through `importlib` and PyInstaller only bundles what it can see imported. The first
fix, `collect_submodules("sm.instruments")` in the spec, found nothing either, because the build's Python could not
import `sm` to look; a PyInstaller build in the container showed the real error in seconds - ModuleNotFoundError for
`sm.instruments.take5` - which the windowed Windows build had turned into a dialog and a five-minute hang. 1.69.1
imports the five packages with a plain `from . import` (and the spec puts the repo on `sys.path` for good measure),
and the self-test now arms faulthandler so a hang writes every thread's stack to hang.txt and ends.

## 1.70 — the arrangement, off the Deluge (19 Dec 2026)

Nigel began the day with transitions (*I'm struggling with transitions between song sections*) and ended up naming
what hurt most: *the song visualization, naming the tracks and clips, and help with the transitions*. The limit he
set is the design: *I want the arranging to remain on the deluge, otherwise we are rewriting ableton and my dawless
goal is diminished*. Six transitions were written into ER01 by hand first and sent over USB; they loaded, the names
showed, and *it sounds good*. Spec section 34 came after that, not before.

His three answers to the spec's open choices changed it. **One Sync, not a read and a send** (*I'm wondering if a
simple sync would be better than get and send*), and *a prominent button on the song card*. **Transitions are
renumbered in playing order.** **The typed Arrangement line goes.** And then the rule that settles every conflict:
*what is on the deluge is the truth and should always win* - so Sync never asks which side to keep.

1.70 is the half that reads. `sm/instruments/deluge/arranger.py` reads clipInstances, `sm/grid.py` finds the
sections and carries the names, `sm/ui/grid_view.py` draws it. The section rule was tried on ER01 before it was
written down: with his two-bar gaps it finds all seven sections and six transitions; on the version without gaps it
missed two of his sections, where only one track changed, which is why Split and Join exist. The spec drew the
transitions in blue; the app has no blue, so they are gold.

## 1.70.1 — the Patterns list, clip by clip (19 Dec 2026)

Nigel had synced ER01 within minutes of 1.70 and said: *The patterns section needs be updated since we now have
defined patterns for requested sections. No all clips/sections have requested patterns.* All seven of his clips read
"Clip 3 (not in the library)", which was true and useless: the grid above already knew their tracks and sections.
He confirmed it was the card's list he meant, and that a clip made on the Deluge should *stay only in the song*, so
there is no Save to library.

## 1.71 — Sync writes names (19 Dec 2026)

Nigel, when asked whether to build it: *Yes, the names should sync as well, correct?* Both ways, with his rule from
that morning on top: the Deluge is read first and wins. It is the first time the app changes what is INSIDE a song of
his, so the write is the smallest there is: a start tag's attribute, in place, and a refusal unless the two files are
the same in everything but names. The case that needed thought was not a conflict but a stale save: Sync changes the
file and not the Deluge's memory, so playing on and saving would have put every old name back and, by "the Deluge
wins", wiped them off the card. All the names going back together is that; one going back among several is him.

## 1.72 — the Mercury X, read off the pedal (23 Dec 2026)

Nigel: *"add the mercury x to studio manager as an effect and pull preset settings into the app. You should be able to
do it over usb without the app"*. The app being Meris's prEDITOR. It changes the 14 Dec "records only" rule for reading;
nothing is written to a pedal.

Meris publishes no preset format. It took three runs at the bench: the first script needed python-rtmidi, which his PC
can't compile (*"this keeps happening with new bench tests"* — hence the standard-library-only rule); the second threw
the pedal's answer away because it expected Meris's documented ID, 00 20 10, and this pedal says 00 02 10; the third
read all 99. Then prEDITOR was opened on his own presets, page by page, and every scale fitted to what it showed. That
caught what reading the bytes alone had got wrong: Hazy's Highs and Mix are the other way round from the page, and
Medium Hall is really the 78 ROOM structure, whose decay is in % — the "2.0 s" in Setup Guide v3.5 is not a number
this pedal shows.

The presets are Meris's and this repository is public, so none is in it. The tests hold about 190 single values
read off the screen; the full capture is in Drive's `Mercury X Bench Test`.

Transitions, which spec 34 had down for 1.72, move to the next one.

## 1.72.1 — the mixer as it is now wired (23 Dec 2026)

Asked, after 1.72, whether to bring the CQ-18T page in line with Setup Guide v3.5, Nigel said yes. The page still had
the Deluge as a channel and the chorus as a send, from before the Mercury X and the Syntakt went in. A value is kept
under its channel's name, so a rename would have orphaned ER01's mix. The values are carried by SOCKET, not by name:
ER01 was mixed on 17 December with the Syntakt on IN 9+10 under the name MPC, and with IN 7+8 (the Deluge) muted. The
word MPC therefore means a different socket before and after, which is why each saved file is stamped.

## 1.72.2 — the pedal on channel 14 (23 Dec 2026)

*"The Mercury X is connected but didn't answer"* — the first Read from pedal in the installed app. The bench had read
all 99 with the pedal on its factory channel, 1, and the header was copied from that reply whole. One byte of it is
the pedal's MIDI channel, and Claude had then told him to set the pedal to 14. Meris's older format says so in print.
The pretend pedal in the tests answered on any channel, which is why nothing caught it; it now ignores the wrong one.

## 1.73 — the new look (1 Jan 2027)

*"New UI for Studio Manager. I don't like the current UI."* A second version was under way on `v2-development`: React in
a Tauri shell with a Python engine beside it. Nigel: *"it is re-inventing the wheel"*. He chose to keep this app and
give it a new face instead, with that version's dark and copper look as the target. First: the theme (`sm/ui/look.py`),
Songs and Presets. He said yes to the look, and Patterns, Kits, Samples and Effects
followed on the same branch. Two things moved: Kits' eleven toolbar words became Deluge ▾ and MPC ▾ with New MPC kit
and Sync left out on their own, and Samples' Show box went from the toolbar to the top right of its list.

Transitions, which spec 34 had down for 1.73, move to the next one.

## 1.74 — the Tonverk as a drum target (1 Jan 2027)

Nigel: *i have added the elektron tonverk to my rig. This will be my new drum machine. I need it integrated into Studio
Manager, especially since the Tonverk now adds drum kits, and make it a drum target*. And, asked about the MPC: *if the
tonverk works, the mpc will likely be leaving*.

A Tonverk drum kit is a Subtracks instrument: eight sounds on one track, on fixed notes. DRUMS-3 has sixteen, so he chose
two tracks, on channels 10 and 11. The Tonverk Bench Test (Drive, Studio Manager › Tonverk Bench Test) proved it the same
evening: kits written on the PC load, all sixteen sounds play in order, velocity works. This release is the first part, the
mapping and the Deluge's TONVERK kit. Next are Samples' TARGETS › Tonverk, then building and syncing Tonverk kits, then
the song card, then turning the DRUMS-3 MPC kits into Tonverk kits. The file facts are in the claude.ai project at
`claude/tonverk/plan-and-facts-2027-01-01.md`. Song transitions wait until after it.
