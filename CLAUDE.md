# Studio Manager

Windows GUI app (Python 3.12 + PySide6): one app for the studio's songs, patterns, patches and samples, built up a
section at a time (spec Table 2.2). 0.1 is the shell and the **Songs** section: song cards that say what a song is made
of and how to set it up on every instrument. The other three sections still open their own apps
(nigeltx/patch-manager, nigeltx/pattern-manager, nigeltx/sample-manager) until they fold in. 0.3 (28 Nov 2026, Nigel:
"Just remove prepare song. I will do it manually") took out Prepare song (0.2), Set programs in the Deluge song (0.1.2),
the run sheet and slot planning: Nigel saves song sounds on the synths and sets the Deluge clips' programs by hand.
0.4 (29 Nov 2026) folded the Patch Manager in as the Patches section (sm/patches); 0.5 (29 Nov 2026) the Pattern
Manager as the Patterns section (sm/patterns); 0.6 (29 Nov 2026) the Sample Manager as the Samples section
(sm/samples). 1.0 (29 Nov 2026) retired the old apps (sm/retire.py), put Settings/History/Help on the rail, kept
sample and pattern IDs on Drive (sm/idfile.py) and stopped writing the index files. 1.0.1 (29 Nov 2026, Nigel's
review): one name, one Deluge setting, one USB link, one log, one job helper, SMART LISTS with song counts in every
section, a light refresh on coming back to Songs, and the old apps' leftovers removed. 1.1 (29 Nov 2026, Nigel: "Patterns
were intended to be a library of reusable patterns … not a pattern set manager") made Patterns a library of single
patterns, retired the sets, and added song copies in every section (spec sections 11, 15, 16). The old repos are archived. The design is the spec PDF in Google Drive: Studio → Software → Studio
Manager → Studio_Manager_Spec_vX.Y.pdf; the spec's number matches the app's major.minor. Its build sources are in the
claude.ai Music Studio project at claude/studio-manager-spec/vX.Y/.

The owner (Nigel) does not code or debug. Keep the code easy for Claude to change:
plain modules, tests for every core behaviour, no clever metaprogramming. The UI follows the other three apps: left
pane LIBRARY / STATUS / TARGETS / SMART LISTS with no colour; IDs on everything; ⚙ Settings, History and ? Help (with
the updater) at the foot of the section rail (1.0).

## The model (spec section 3)
- Song IDs: genre code + two digits (PG04), from Songs\_Studio Manager\ids.json (studio.next_id also checks every song
  folder and the Deluge's song names). Older IDs keep theirs (PS01 → series PS). 1.1: pattern IDs are a separate
  series with the same genre codes: genre + part code + three digits (PCBS014; parts DR BS CH LD PR AR FX), kept in
  Patterns\_Pattern Manager\ids.json. No sets, no sketches, no Make song.
- Genres and sub-genres (1.12, Nigel 1 Dec 2026): a code is still two capital letters, and the first is the
  **genre** and the second the **sub-genre** within it — Psy › Chill is PC. A sub-genre's letter only has to be
  unlike the others in its own genre (so Techno has Melodic M and Minimal N). sm/genres.py holds FAMILIES
  (letter → genre) and SUBS (code → sub-genre) beside GENRES (code → "Psy Chill"); folder_parts() gives
  ("Psy", "Chill"), and read() splits a pre-1.12 genres.json on the way in. 1.12 renamed the two codes that
  could not be split and were in no use — Psybient PB → Psy › Ambient PA, Hard Techno TK → Techno › Hard TR —
  and folded plain Trance (T is Techno) into Psy › Trance, which freed TR. Patterns live under
  AI\Claude\<Genre>\<Sub-genre>\<Part> and the Deluge path matches; library.split_genre_folders() does the
  one-time move at start-up. A song card keeps both as its own fields (Song.genre_family / .subgenre), though
  its ID is the truth; a Syntakt kit records family/sub/code beside its genre but keeps its own name, because
  that name is its folder on Drive and its guide PDF.
- Genres (1.1.3): sm/genres.py, the list in Songs\_Studio Manager\genres.json, edited in Settings › Genres…
  (GenresDialog, Studio.save_genres; a code IDs use is locked). genres.apply() refreshes the tables made from it
  (LISTENERS: patterns.model, patterns.request); DEFAULT_GENRES is only the start.
- Song copies (1.1, spec 15), one workflow in every section: right-click › Make a song copy…, pick the song
  (sm/ui/song_copy.py). Patterns: Patterns\Songs\<song>\PG04 DR.pmpat (sm/patterns/library.make_song_copy).
  Patches: <Synth>\Songs\<song>\PG04A.syx — a source of type "songs" to the scanner, outside the rebuild
  (sm/patches/library/songcopy.py; Get from synth keeps sounds named with a song ID there; the app renames Take 5 and
  Syntakt copies, never writes the Sub 37). Samples: Samples\Songs\<song>\PG04 KK.wav + copies.json, never scanned
  into the library (sm/samples/library/songcopies.py), sent to SAMPLES/SONGS/PG04. A song copy of a song copies all
  three (Studio.make_song_copy, sm/songcopies.py). Each remembers "from".
- The name first (1.1, spec 16): a type or part is guessed from the name, then folders/tags, then length or Deluge kind.
- Song sounds on the synths (Nigel, 28 Nov 2026): he saves them himself, named by ID — `PG04`, or `PG04A`, `PG04B` …
  when a song has more than one on a synth. The Patch Manager reads them like any patch; a card's sound line points at
  one by patch ID (`origin`), and its name and slot come from the Patch Manager's index (studio.name_of / slot_of —
  the first slot it was last seen in). 0.4: the line also keeps the patch's sound `hash`; Studio.follow_ids moves a
  line to the new ID when Set type changes it. Studio.patches comes from the Patches database (index.build), else
  (Studio.read_libraries). The card shows the program a Deluge clip sends to select that slot:
  Take 5 user bank Un = Sub n-1, slot s = Pgm s-1, Bank NONE (proven 27 Nov 2026). Sub 37: 256 presets in two halves
  of 128 — Sub 0 for 1-01…8-16, Sub 1 for 9-01…16-16, Pgm 0–127 within the half (proven 28 Nov 2026).
  Lines from 0.1–0.2 may still hold slot/hash/written; they are ignored.

## Layout
- `sm/song.py` — the card (PG04.song JSON, spec section 8; unknown fields kept), slot text and programs; 1.1
  patterns[] ({"id", "from"}, song copies first), its own arrangement.
- `sm/studio.py` — the Studio folder: Songs (one folder per song "<ID> <name>", card + Deluge/Sheets/Recordings; old
  folders like TR01 get their card in place), the patterns' .pmpat files (read_patterns, misfits), the patch and sample
  lists from the two databases (read_libraries), the ID registry, New song, Make a song copy (copies the pattern
  copies too), history.txt.
- `sm/usb/driver.py` — 1.18.7 (Nigel, 2 Dec 2026: the app froze solid again, "right after i sent my new
  sample to the deluge"): ONE lock, `driver.PORTS`, for the whole Windows MIDI stack. The stack capture named
  it exactly — one thread in `MidiTransport.send` to the Deluge, another in `WinMMIn.__init__` opening the
  SYNTAKT's input port (from `samples/syntakt/device.connect`). Windows serialises opening a port against I/O
  on ANY port, so the two blocked each other; and because python-rtmidi's `send_message` does not release the
  GIL, the stalled send stopped every Python thread in the app, the log included — which is why six builds
  produced an empty log and only faulthandler could speak. MainWindow.take_device/give_device was never
  enough: it stops two sections using the SAME device, and the Deluge and the Syntakt are different devices.
  So opening, closing, sending and enumerating ports all take `driver.PORTS`, in `sm/usb/link.py`
  (MidiTransport) AND `sm/patches/midi/hub.py` (Device, list_ports) — any new port goes behind it too, which
  tests/test_driver_lock.py checks by reading the source. `winmm_in._work` deliberately does NOT take it: the
  driver needs those input buffers back to finish an open, so making it queue behind an open would be the
  same deadlock reversed. Lock order is always the object's own lock first, then PORTS.
- `sm/stuck.py` — 1.18.4–1.18.6, written because that freeze produced NOTHING in the log three times running.
  `Watchdog` watches a piece of work (beaten by the thread doing it; build_index arms one). `UiPulse` watches
  the WINDOW from outside, because a frozen window with a healthy worker beats the Watchdog happily. Both are
  Python and so are useless when the GIL itself is stuck, which is what this was: `UiPulse` therefore also
  drives `faulthandler`, whose timer is a C thread and writes every thread's Python stack to logs/frozen.txt
  without the GIL. That file is what finally found the bug. Keep it armed.
- `sm/usb/link.py` — the one Deluge USB link every section uses (1.0.1). The Deluge presents THREE port pairs
  and serves the file commands on port 1 only. Which port a Windows MIDI name means is in the MIDIIN2 /
  MIDIOUT3 prefix and nowhere else: the trailing number is Windows' own count of the names it has used, so
  Nigel's port 1 is "Deluge 3" in and "Deluge 4" out and his port 2 is "MIDIIN2 (Deluge) 4" and
  "MIDIOUT2 (Deluge) 5". 1.18.1 ranked pairs by that trailing number, put port 1 last, settled on port 2 —
  which answers a ping and nothing else — and hung on the first file read; 1.18.2 fixed it (`_deluge_port`).
  Hence the two rules: a ping is never proof (connect() asks for the card's root folder before keeping a
  port, and remembers the pair in `_LAST_GOOD` only once it has served a file), and `request()` ignores a
  message identical to the one just sent, so a port that loops SysEx round is not read as an answer. A
  FileNotFoundError from that check means no card, not a bad port, so the port is kept. Any test of port
  choice must use the real names from his PC, enumeration numbers and all — the 1.18.1 test used tidy names
  without them, which is why it passed on broken code (tests/test_usb_link.py).
- `sm/deluge.py` — Read Deluge: SONGS over USB (`sm/usb/link.py`, the one copy every section uses since 1.0.1) or the card;
  parse() takes sample paths, synth and kit names, MIDI clips: <instrumentClip midiChannel="15"> (from 0, so 15 = channel 16) with
  midiBank/midiSub/midiPGM, left out or 128 when NONE — format checked on Nigel's PT01, tests/data/real_pt01.XML; apply() fills a card and keeps a
  dated copy in the song's Deluge folder.
- `sm/patches/` — the Patches section (0.4, spec section 10): the Patch Manager 0.13.1's `patchmgr` package moved in
  with its imports changed (`patchmgr` → `sm.patches`), its updater removed, and these additions only: MainWindow takes
  `songs` (a `sm.patchlinks.SongLinks`) and `read_on_connect` (Settings › Synths, off by default); shutdown(),
  show_patch(), audition_hash(); Session.pause/resume (ports lent to Read Deluge); SMART LISTS › In a song / In no song / Song sounds with counts (SongLinks.counts; 1.0.1, was a Songs group);
  Details' Used in. Its database is %LOCALAPPDATA%\StudioManager\patches.db, copied once from
  PatchManager\library.db (`sm/patchlinks.py`). Its rules are the Patch Manager's: see that repo's CLAUDE.md.
  The window is built the first time PATCHES is pressed (or a card needs it) and added to MainWindow.sections.
- `sm/patterns/` — the Patterns section (0.5, spec section 11; 1.1 a library of single patterns: model.load_pattern /
  check_pattern / pattern_to_dict, library.scan of Claude\<Genre>\<Part>, Imported, User (genre and part given → ID),
  Songs; retire_sets; Request patterns; send.target_path by genre or song folder; `sm/data/patterns` is a small library
  for tests and the self-test): the Pattern Manager 0.3.5's `pm` package moved in
  (`pm` → `sm.patterns`; updater and selftest removed; 1.0.1 its Settings/first-run window and About too). Additions only: MainWindow takes `hooks` (a
  `sm.patchlinks.PatternHooks`: deluge_busy/take/give, songs, current_song, song_label, songs_using, add_to_song,
  remove_from_song, open_song, read_all);
  `reading` is a property that takes and gives the Deluge; the song line under the set's header (song_lbl); SMART LISTS › Sets with a song / Sketches (1.0.1);
  Request a set's "Use ID …" line; no Settings button when hooked (its library_root = <Studio>\Patterns and its
  Deluge setting come from Studio Manager's Settings, _sync_pattern_settings). Its data folder is
  %LOCALAPPDATA%\StudioManager\Patterns (library.db, settings.json), copied once from PatternManager
  (patchlinks.copy_patterns). Sending patterns stays in this section (Nigel, 29 Nov 2026): the card never writes.
- `sm/samples/` — the Samples section (0.6, spec section 12): the Sample Manager 1.1's `dsm` package moved in
  (`dsm` → `sm.samples`; updater, selftest and __main__ removed). Additions only: MainWindow takes `hooks` (a
  `sm.patchlinks.SampleHooks`: take/give/holder, deluge_chosen, open_song, songs_using_sample, used_sample_ids);
  release(dev) / take_back() / may_close() / shutdown() / show_sample() / use_deluge(); _open_usb and _syn_connect take the device, _close_usb and
  _syn_close give it back; Used in (f_songs); SMART LISTS In a song / In no song (no ★ since 1.0.1); its first-run guide and About were removed
  in 1.0.1 (library_root = <Studio>\Samples; last_card follows Studio Manager's Deluge setting, both ways). Data folder %LOCALAPPDATA%\StudioManager\Samples, copied once from
  SampleManager without its caches (patchlinks.copy_samples). Keeping samples stays in Samples (Nigel, 29 Nov 2026).
- The Deluge and the Syntakt are used by one section at a time: MainWindow.holders, take_device(dev, who) /
  give_device(dev, who) (take_deluge/give_deluge for "deluge"). Taking pauses the Patches session's port; Samples
  holds them while open and hands them over via release() unless changes are pending; showing Patches takes the
  Syntakt/Deluge back from Samples; showing Samples takes back what it handed over. Songs' Read Deluge reads SONGS
  and then asks Patterns to read PATTERNS.
- Syntakt genre kits (1.3, Nigel 30 Nov 2026; `sm/kits/` since 1.14): `sm/kits/library/kits.py` — one folder per kit in
  Studio\Kits\Syntakt\Sources\<source>\<slot> <name> (kit.json = slot, genre, 12 tracks' machines and values; the guide PDF;
  Read\ = dumps kept by Get from Syntakt). One Syntakt project "Kits": bank A psy, B IDM, C techno; program =
  position from 0 (B01 = 16). seed() makes the built-in kits' folders from syntaktkits.BASE with the PDFs shipped in
  sm/data/kits (built by the project's claude/syntakt-kit-guides); a folder that exists is never overwritten. New kits
  are a kit.json Claude writes there. Reading = classic Elektron SysEx after a program change, request 6A (kit) and 68
  (pattern); the position byte is ignored, so the reply is always the selected pattern (tests/data/syntakt_kit_6A.syx
  and syntakt_pattern_68*.syx are Nigel's). Sending (1.4, Syntakt Kit Bench Test 30 Nov 2026, findings in the project
  at claude/syntakt-kit-bench-test/): a whole pattern sent back as id 0x50 — what the Syntakt's own SYSEX SEND uses —
  is accepted, and carries the machines, values, track relations, FX track and the pattern name in one message. The
  dumps nest: a 263-byte sound inside the 5,632-byte kit (at the first BEEFBACE marker less 46) inside the
  31,744-byte pattern, with the pattern's 16-byte name 369 before the kit. So with_kit() writes a kit into the
  pattern already in a slot and leaves its trigs alone. Sound dumps (5B) are still ignored and CC 15 does not pick
  machines, so kit.json's control changes are only the by-hand route for a kit never read. Every send goes through kits.send_pattern (1.5.2, the one safe path for
  both Send kit and Send demo): select the slot, read what is in it, build the message from that read, send,
  select again, read back and compare; the caller keeps the pattern that was there in the kit's Read folder. `sm/kits/ui/kitview.py` is the kit's page
  (Kits' center index 1) and the PDF viewer. genres.set_kits() makes the cards' kit tables follow the library; genres also
  hold a short name per genre (SHORTS, genres.json "short") = the kit pattern's name on the Syntakt.
  1.5 (Nigel 30 Nov 2026): `sm/kits/library/demo.py` writes a drum pattern into a kit's pattern as trigs (Send
  demo on the kit page) so it can be heard on the Syntakt; the kit is untouched. The trig layout (step words 0x0381,
  velocity, micro timing in 1/384 bar, conditions, retrigs, NOTE locks, tempo × 120) is in its docstring, from the
  bench test's tab 6 (tests/data/syntakt_*_68.syx are those reads). Nigel turns the Syntakt's TRANSPORT RECEIVE off.
  1.6 (30 Nov 2026): `sm/kits/library/recipe.py` writes a kit.json straight into a pattern — Build from
  the recipe on the kit page — so a kit Claude invents needs no hand setup. MACHINES is the 0–44 table the
  Syntakt gave (round A of bench test 2.0); PARAMS is machine -> {value: (byte, centre)} and SHARED the
  bytes that mean the same on every machine (84 FREQ, 86 RESO, 88 ENV+64, 94 FDEC, 116 DEL, 118 REV,
  122 LEVEL, 172 machine). The raw byte is the number the Syntakt shows; a bipolar value is centred at 64;
  the SYN page is ten slots, bytes 62–80, in the machine's own order. Worked out from Nigel's seven kits
  (findings-2026-11-30-parameters.md); tests/data/syntakt_a0*_kit.syx are two of those reads, and
  tests/kits/test_recipe.py checks the app's bytes against the kits he actually built. 1.7 added the
  17 values that fitting could not reach, from round E of the bench test (findings-2026-11-30-round-e.md).
  1.8 replaced the lot with the sweep (findings-2026-11-30-sweep.md): the Syntakt takes a control change for
  each of the eight SYN-page knobs (CC 17-24, knob A to H), so the bench test set each to 0, read, set it to
  127, read again, and the byte that differs is that knob's; the name comes from the manual's machine list in
  knob order. 296 values across 40 machines, and everything the earlier work proved came back identical.
  tests/kits/test_recipe_gaps.py locks them. CP Classic, HH Lab and SY Chip are left out: their published
  knob list doesn't match the knobs the sweep found. The CC path also shows which parameters are bipolar,
  where the two reads are symmetric about 64.
- `sm/kits/` — the Kits section (1.14, Nigel 1 Dec 2026: "Since kits can be made from samples, patches, or a
  combination, make Kits a separate item at the same level as samples and patches. Kits need to cover both Syntakt
  and Deluge"). KITS is on the rail between PATCHES and SAMPLES. `library/layout.py` is Studio\Kits laid out like
  Patches — <Synth>\Sources\{Factory,Paid,Free,User,AI\Claude}, <Synth>\Songs\<song>, <Synth>\Backups,
  _Kit Manager\ids.json — and `where()` reads a folder back to (synth, kind, who); there is no rebuilt view,
  because a kit is already a folder of its own. `library/ids.py` is the ID: sub-genre code + synth code (SY, DL)
  + three digits, PCSY001, written into the kit's own kit.json the first time it is seen and merged into ids.json
  (sm/idfile.py) so another PC agrees; Registry.save makes _Kit Manager if it isn't there, without which every kit
  would be handed 001 again. `library/move.py` does the one-time move out of Patches\Syntakt\Kits into
  Sources\AI\Claude, run from MainWindow.rescan before anything reads either folder, never writing over a kit
  that is already there. `ui/main_window.py` is the window (no database: a kit.json is small, so the library is
  read from Drive); it shares the Patches session, because the Syntakt is one port.
  1.19 (Nigel, 2 Dec 2026: "When I click on a kit sometimes instead of opening the kit page it acts like a
  spreadsheet", "Patterns that I just added are not appearing in the kit sheet"): the kit list was the one
  table in the app that never set NoEditTriggers, so Qt's defaults turned a double-click into an inline cell
  editor; and the page opened only from itemSelectionChanged, so clicking a row that was already selected —
  which is what you do coming back from a kit's page — did nothing. It now refuses editing and also opens
  from cellClicked. tests/kits/test_kit_list.py sweeps the source for any other table that allows editing,
  which found six report tables doing the same (sub37_ui, take5_ui, duplicates_dialog, health_dialog,
  send_ui, patterns dialogs); tick boxes are unaffected by NoEditTriggers and tests/test_tick_boxes.py holds
  that. The kit page's pattern list comes from `MainWindow._kit_hooks().patterns_for`, which reads
  studio.patterns — a cache only Songs refreshed, so patterns written while the app was running were missing.
  It now calls `MainWindow.refresh_patterns_if_changed()`, which re-reads only when freshness.signature of
  the Patterns folder has moved.
  1.16 (Nigel, 1 Dec 2026: "how do i indicate to the app which syntakt slots are assigned to which genre"):
  the kit page's Slot and genre section — `kits.retune(kit, root, slot, code, others)` writes both into kit.json
  and renames the folder to match (a slot another kit has is refused by name; `_same` compares by ID or folder,
  not identity, because a rescan gives new objects), and `kits.genre_clash` names the kit that already has a
  genre, since the lowest slot is the one genre_kits() hands the song cards. 1.17.1 (Nigel: "how do i rename a
  kit"): retune also takes `name`, and the kit's guide PDF is renamed with it (_rename_guide; a PDF by another
  name is left alone, since the page finds it either way). retune works everything out and checks it before the
  kit is touched, so a refusal leaves the object, the file and the folder exactly as they were.
  1.17.2 (Nigel: "Other slots under syntakt in kits should also be under their genres"): BANKS was a fixed
  A=Psy, B=IDM, C=Techno, so a kit in D or E fell into one "Other slots" heap — `kits.bank_label` names a bank
  after the genres of the kits in it (family, else the kit's own genre words, else the name the bank started
  with, else its letter) and `banks_in_use` lists every bank that has kits. tests/kits/test_assign.py.
  1.17 (Nigel, 1 Dec 2026: "I need the ability to make a pattern on the Syntakt and grab it as a kit"):
  `recipe.read_tracks` is the machine table read backwards — machine from MACHINE_BYTE, each parameter the
  sweep proved from its byte less its centre — so a pattern becomes kit.json tracks; a machine the table
  doesn't cover (CP Classic, HH Lab, SY Chip) keeps its name, gets no invented values and is flagged.
  `kits.read_selected` reads what is selected without sending a program change, and `kits.position_of` /
  `slot_of` take the slot from byte 9 of the reply (A01=0, A05=4, H16=127, proven against Nigel's dumps);
  `first_free_slot` keeps a grab off a slot that is taken. `ui/grab.py` asks the three things the Syntakt
  can't say (name, genre, User or a song's) and writes the kit with the dumps in its Read folder;
  `recipe.differences` and kitview._offer_update let Get from Syntakt refresh a kit that has drifted.
  tests/kits/test_readback.py and test_grab.py.
  Patches keeps `recipe_for` /
  `show_recipe` so a Sub 37 recipe opens from its patch's right-click menu (RECIPES, 1.13, is gone).
- The Sub 37 (1.10, Nigel 1 Dec 2026: "It is now ok to write the sub37"): `sm/patches/library/sub37_params.py`
  the 164 saved parameters with Moog's own names and where each lives in the 745 data bytes (73 three-byte
  groups; 91 bit fields, six bits to a byte, carrying on in the byte BELOW when one fills); `sub37.py` the
  checksum ((1 - the sum of the 248 groups) mod 65536), reading/writing a value or name in place, and building
  a preset from a patch.json on top of sm/data/sub37_init.bin; `sub37send.py` the write — read the slot first
  and keep it, send as type 02, read back, Put it back; `sub37random.py` (1.11) Randomize, which never makes
  silence; `patchrequest.py` Request a patch. UI in `sm/patches/ui/sub37_ui.py` (RequestPatchDialog, Sub37Page
  at center index 4, RandomDialog). Format worked out at the bench, findings in the claude.ai project at
  claude/sub37-bench-test/findings-2026-12-01.md; checked against all 256 presets of a real backup.
- The Take 5 (1.18, Nigel: "Same patch management as sub37"): `sm/patches/library/take5_params.py` the 126 mapped
  parameters with Sequential's own names, as (kind, where, lowest, highest) — "byte" one offset, "pair" a
  non-adjacent low/high pair (Osc1FreqFine is bytes 2 and 4, Osc2FreqFine 3 and 5), "bit" a switch; the ranges are
  what the synth STORES, which differs from the published range in 42 places (checked against all 384 factory
  programs). EXCLUDED holds the five the sweep could not establish (ArpOnOff, ClockDivision, Minus1Oct,
  KeySplitNote, Minus2Oct) and they are never written. `take5.py` the format — 4,096 bytes, name at 195, no
  checksum, packing that PADS the last group to seven (which is why Sequential's 4,693 and 4,695 both come out
  right; `formats.pack_ms(pad=True)`), get/put one parameter, and the Recipe built on sm/data/take5_init.bin
  (Basic Program). `take5send.py` the write — read the slot, keep it, send, read back BY NUMBER, compare, Put it
  back; U16-16 is never written over. `take5random.py` Randomize, edit buffer only, never silent, with parts you
  can hold still. UI in `sm/patches/ui/take5_ui.py` (Take5Page at center index 5, Take5RandomDialog); Request a
  patch and Randomize both ask which synth. Format and map worked out at the bench, findings in the claude.ai
  project at claude/take5-bench-test/findings-2026-12-01.md, map at take5-parameter-map.json.
- AI is a source in every library (1.10, spec 19): `Patches\<Synth>\Sources\AI\<AI>`, `Samples\AI\<AI>`,
  `Patterns\AI\<AI>` (L.CLAUDE; `move_to_ai` does the one-time move at start-up, before any scan) and
  `Songs\AI\<AI>` (Studio.ai_songs). Sources are still never edited in place; `layout.ADDED_TO` names the two
  the app itself adds to (user, ai). The AI mark is `models.is_ai`, and `source:ai` / `source:claude` in search.
- `sm/idfile.py` — 1.0: ids.json beside a library ({key: ID}, {code: last}), merged on save. Used by Samples
  (_Sample Manager\ids.json, key = audio hash; LibraryDB.library_root) and Patterns (_Pattern Manager\ids.json, IM/US,
  key = content hash; DB.ids_path). Patches has its own (sm/patches/library/ids.py, since Patch Manager 0.12).
- `sm/retire.py` — 1.0's one-time tidy (settings one_oh_done): offer to uninstall the old apps, archive the index
  files. A new PC's first run calls MainWindow.build_sections() instead (opens each section once to build it).
- `sm/recordings.py` — 1.1.5: a song's Recordings (audio files, the card's `master` file name) and RecPlayer, which
  streams a file through sounddevice; the card's Recordings section (play, seek, Set as master) is in sm/ui/card.py.
- `sm/sheet.py` — the song sheet PDF (Qt's QPdfWriter, Kindle page; _fix_info repairs Qt 6.8.1's info dictionary).
- `sm/regenre.py` — 1.15 (Nigel, 1 Dec 2026: "I need to change the genre of EL01 to HT01 (House Tech)"): a song's
  ID says its genre, so changing the genre renames the song. plan(studio, song, code) works out the new ID
  (studio.next_id — never a number that series has used) and lists every rename without touching anything:
  the folder (studio.folder_name), the card and its `id`/genre fields, files in the folder whose name starts with
  the old ID (_renamed matches any case and the A/B letter of a second sound, 'EL01A.syx', but not 'EL012…'), and
  the song-copy folders each library keeps under Songs\<song> (COPY_DIRS: Patterns, Samples, Kits\<synth>,
  Patches\<synth>). run() refuses a plan with problems and does the song's own folder last. The old number is
  never freed. UI: ChangeGenreDialog (sm/ui/dialogs.py) shows the plan; MainWindow.change_genre from Songs'
  right-click menu marks all four sections stale after. 1.16: the card has a read-only Genre line with a
  Change Genre button (CardView.genre / genre_btn, action "genre"); a code the genre list doesn't know (EL01,
  from before genres) says so rather than reading its first letter as a genre. tests/test_regenre.py.
- `sm/search.py` — filters and smart lists (Songs\_Studio Manager\smart-lists.json).
- `sm/ui/style.py` — 1.2 (Nigel's UI review): the one look every section uses — title/muted/heading, tree_head,
  table + remember_columns (ui.json), pill, Stars, plural, friendly; ui_get/ui_set. New UI goes through it: toolbar
  order = actions, Rescan, search, ?, Save as smart list, spacer, device state; History/Help only on the rail; left
  pane LIBRARY / SOURCES or STATUS / TARGETS / (CRATES) / SMART LISTS with counts, no colour; no hard-coded text
  colours (dark theme). 1.9 (Nigel, 30 Nov 2026: "remove the blue and green colors"): no blue and no green
  anywhere in the app - amber, rust, red and the rating gold stay, and everything that was blue or green is a
  neutral grey, bold text or the words themselves. The window's selection highlight is the theme's own and is
  left alone; the song sheet PDF (sm/sheet.py) keeps its colours. 1.9.1 (Nigel: "The select a patch section is
  still blue. The rows in the lists alternate with blue. No blue"): style.no_blue(app), called once from
  sm/__main__.py after setStyle("Fusion"), puts Highlight, HighlightedText, AlternateBase and Link in neutral
  greys - Fusion draws the selected row, the striped rows, a slider's groove and the focus ring from those
  roles. It is the only place the app sets the palette; everything else still follows Windows. 1.13.1 (Nigel:
  "The background under Select a patch in patches is still blue"): the app's greys were cool greys (more blue in
  them than red), which is what still read as blue. style.GREYS is now the whole set, light and dark, and every
  grey in it is a true grey (r=g=b); style.grey(name) picks one for the theme. tests/test_no_blue.py walks the
  source and fails on any colour with more blue in it than red (sm/sheet.py excepted — the PDF keeps its colours).
  style.rail_selected() draws the section you are in with its text and background reversed. Songs is a nested QMainWindow (songs_win) like the other sections; MainWindow.go_back /
  _remember_place are Back.
- `sm/ui` — main_window (no file logic), card (CardView), dialogs (Settings/first run, New song, Sound), jobs (the one
  background-job helper; Patterns and Samples use it too since 1.0.1).
- `sm/freshness.py` — 1.13.1 (Nigel: "changes from one are not being seen in the other"): each section only reads
  its folder when you press Rescan, so anything written while you were elsewhere was invisible. MainWindow.watch
  holds a Watch per section; mark_stale(...) is called by whatever writes into another section's folder (a song
  copy writes into all three), and _check_freshness() on opening a section compares freshness.signature(folder)
  — files, bytes, newest date, skipping Backups/Archive/_Xxx Manager — against what that section last read, on a
  background job, and calls the section's own Rescan only when it differs. Songs' refresh_libraries() also reads
  the patterns again.
- `sm/logs.py` — the one log file (1.0.1); loggers are named sm.patches.* / sm.patterns.* / sm.samples.* so each line
  says its section.
- `sm/updater.py` — self-update from GitHub releases (same file as the other apps; repo must be public).
  1.14.1 (Nigel, 1 Dec 2026: "When I updated it crashed"): Windows can't replace a running executable, and the app
  was starting Setup and quitting in the same breath — sometimes Setup replaced part of the folder, gave up and
  never relaunched, leaving the old version with no sign in the log. run_installer now goes through `cmd /c ping …
  & Setup`, so Setup starts after we are gone, and passes /LOG so Setup's own record sits beside sm.log.
  update() records settings `update_pending` = "<version>|<installer path>"; start() calls check_last_update(),
  which says plainly that the update didn't take and offers to run the installer. tests/test_updater.py.
- `sm/selftest.py` — `StudioManager.exe --selftest <folder>`; `sm/data/PC01.pmset` ships with the app for it.
- `tests` — `python -m pytest -q` must pass (QT_QPA_PLATFORM=offscreen); conftest.make_studio builds a small Studio
  and seed_libraries puts a few patches and samples into the test's Patches and Samples databases.
  `tests/patches`, `tests/patterns`, `tests/kits` and `tests/samples` are each section's own tests; `tests/test_*_section.py`
  the joins.
- `packaging` + `.github/workflows/build.yml` — installer built, installed and self-tested on a clean Windows PC, then
  released, on every push to main. 1.13.2: the tests are their own job running beside the build, not in front of it
  (about seven minutes down to about four); the release job needs build, test and clean-pc, so nothing is published
  unless the tests pass.

## Rules
- Songs writes only to Studio\Songs — except a song copy of a song, which also writes the new song's copies into each
  library's Songs folder.
  Songs never writes the Deluge or the synths (0.3; Set programs and Prepare song were removed at Nigel's request).
  The Patches section writes Studio\Patches and the synths exactly as the Patch Manager did, under its rules; the
  Patterns section writes the Deluge's PATTERNS (Send) and feedback.json exactly as the Pattern Manager did; the
  Samples section writes Studio\Samples, the Deluge's card and the Syntakt exactly as the Sample Manager did.
- Never rename or move anything in Studio\Songs that the app didn't make.
- Bump `sm/__init__.py` `__version__` and `RELEASE_NOTES.txt` for each release.
- The Sub 37 is written only through `sub37send.send_preset`: it reads the slot first (so there is always a backup), sends, reads back and compares. Randomize and Audition use the edit buffer only and store nothing. The app never writes without naming the sound in the slot and asking.
- The Take 5 is written only through `take5send.send_program`, under the same rule, with one difference: a
  Program Data Dump carries its own bank and slot, so the app writes where it was told and reads that slot back
  by number — there is nothing to have selected on the synth. It refuses to send to a slot it could not read
  first, and refuses U16-16 (Basic Program) outright.
- After each release, put the Setup .exe and a source zip (`git archive`, named `Studio Manager X.Y.Z - source.zip`)
  in Google Drive at Studio → Software → Studio Manager, and move the previous pair into its Archive subfolder.
- Test the UI offscreen and look at screenshots before pushing.
