# Studio Manager

Windows GUI app (Python 3.12 + PySide6): one app for the studio's songs, patterns, patches and samples, built up a
section at a time (spec Table 2.2). 0.1 is the shell and the **Songs** section: song cards that say what a song is made
of and how to set it up on every instrument. The other three sections still open their own apps
(nigeltx/patch-manager, nigeltx/pattern-manager, nigeltx/sample-manager) until they fold in. 0.2 (28 Nov 2026,
Nigel: "build it") brought Prepare song forward on its own, writing the copies with code copied from the Patch Manager;
folding the Patches section in comes later, then Patterns, then Samples. The design is the spec PDF in Google Drive: Studio → Software → Studio
Manager → Studio_Manager_Spec_vX.Y.pdf; the spec's number matches the app's major.minor. Its build sources are in the
claude.ai Music Studio project at claude/studio-manager-spec/vX.Y/.

The owner (Nigel) does not code or debug. Keep the code easy for Claude to change:
plain modules, tests for every core behaviour, no clever metaprogramming. The UI follows the other three apps: left
pane LIBRARY / STATUS / TARGETS / SMART LISTS with no colour; IDs on everything; Help ▾ with the updater.

## The model (spec section 3)
- One ID per piece of music: genre code + two digits (PG04). A song and its pattern set share it. A set with no card
  is a **sketch**; Make song gives it a card. Sets and songs draw numbers from one series per genre (studio.next_id
  checks the registry Songs\_Studio Manager\ids.json, every set file, every song folder and the Deluge's song names).
  Older IDs keep theirs (PS01 → series PS).
- Song copies on the synths (Nigel, 28 Nov 2026): the name is the ID and nothing else — `PG04` when the song has one
  sound on that synth, `PG04A`, `PG04B` … (in the order they first play) when it has more. A copy never moves slot
  once written: the Deluge song selects it by program change when the song is opened (proven 28 Nov 2026).
- Song slots fill from the top down (Take 5 U16-15 down, never U16-16 the init; Sub 37 16-16 down, never banks 1–9),
  skipping slots other cards use and slots the Patch Manager last saw holding a sound of his (not blank, not this
  song's). Programs: Take 5 user bank Un = Sub n-1, slot s = Pgm s-1, Bank NONE (proven 27 Nov 2026). Sub 37: 256
  presets in two halves of 128 — Sub 0 for 1-01…8-16, Sub 1 for 9-01…16-16, Pgm 0–127 within the half (proven 28 Nov
  2026: Sub 1 Pgm 127 = 16-16; Sub 12 Pgm 3 = 9-04).

## Layout
- `sm/song.py` — the card (PG04.song JSON, spec section 8; unknown fields kept), copy names, slots, programs, run sheet.
- `sm/studio.py` — the Studio folder: Songs (one folder per song "<ID> <name>", card + Deluge/Sheets/Recordings; old
  folders like TR01 get their card in place), pattern sets read from Patterns\Claude (Archive skipped), the other apps'
  index files (Patches\_Patch Manager\index.json, Samples\_Sample Manager\index.json), the ID registry, Make song,
  New song, Copy as new song (also writes the new set into Patterns\Claude), history.txt.
- `sm/deluge.py` — Read Deluge: SONGS over USB (`sm/usb/link.py`, copied from the Pattern Manager) or the card;
  parse() takes sample paths, synth and kit names, MIDI clips: <instrumentClip midiChannel="15"> (from 0, so 15 = channel 16) with
  midiBank/midiSub/midiPGM, left out or 128 when NONE — format checked on Nigel's PT01, tests/data/real_pt01.XML; apply() fills a card and keeps a
  dated copy in the song's Deluge folder; program_checks().
- `sm/synths.py` — the copies' data and the synths' write calls: Take 5 program dump renamed (name at byte 195 of the
  unpacked payload) and read back; Sub 37 stored-preset dump (type 02) renamed with its checksum remade — checksum =
  (1 − sum of the 16-bit words from byte 8) & 0xFFFF, true for all 256 presets of Nigel's backup — sent after
  selecting the slot with CC 32 + program change on channel 15 (can't be read back). `sm/midi/hub.py` copied from
  the Patch Manager. `sm/prepare.py` — Prepare song: plan (Take 5 slots read live; Sub 37 from the Patch Manager's
  last read), write only over blanks (Basic Program / Init Preset) or this song's own copies, Take 5 backups in the
  song's Backups folder and put back on a bad read-back; the card records each copy's hash and when it was written.
- `sm/sheet.py` — the song sheet PDF (Qt's QPdfWriter, Kindle page; _fix_info repairs Qt 6.8.1's info dictionary).
- `sm/search.py` — filters and smart lists (Songs\_Studio Manager\smart-lists.json). `sm/apps.py` — start the old apps.
- `sm/ui` — main_window (no file logic), card (CardView), dialogs (Settings/first run, New song, Sound), jobs.
- `sm/updater.py` — self-update from GitHub releases (same file as the other apps; repo must be public).
- `sm/selftest.py` — `StudioManager.exe --selftest <folder>`; `sm/data/PC01.pmset` ships with the app for it.
- `tests` — `python -m pytest -q` must pass (QT_QPA_PLATFORM=offscreen); conftest.make_studio builds a small Studio.
- `packaging` + `.github/workflows/build.yml` — installer built, installed and self-tested on a clean Windows PC, then
  released, on every push to main.

## Rules
- 0.1 writes only to Studio\Songs — except Copy as new song, which also writes the new set into Patterns\Claude, and
  (0.1.2, Nigel asked 28 Nov 2026) Set programs in the Deluge song, `sm/deluge_write.py`: only the MIDI clip's start
  tag changes (midiBank/midiSub/midiPGM), plan shown first against a fresh read, old song kept in the song's Deluge
  folder and SM_TRASH on the card, temp name + read-back + rename. Sub 37 and Take 5 clips (W.SYNTHS); only when
  the song has one clip on that channel. The synths are written only by Prepare song (0.2, sm/prepare.py).
- Never rename or move anything in Studio\Songs that the app didn't make.
- Bump `sm/__init__.py` `__version__` and `RELEASE_NOTES.txt` for each release.
- After each release, put the Setup .exe and a source zip (`git archive`, named `Studio Manager X.Y.Z - source.zip`)
  in Google Drive at Studio → Software → Studio Manager, and move the previous pair into its Archive subfolder.
- Test the UI offscreen and look at screenshots before pushing.
