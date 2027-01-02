# Studio Manager 2 — Windows-first development preview

This folder is the isolated V2 application in the existing private Studio Manager repository's
`v2-development` branch. It starts from 1.72.2 (328b3a18). V1 source, settings, databases and its
release workflow remain unchanged.

## Try the visual preview

The **browser preview is synthetic and read-only**. It does not open any production database,
studio file, MIDI port or audio file. Browse all six sections, search, filter, sort, switch table/card
views, adjust density, open an inspector and follow cross-section references. Values, ratings,
invented names, identifiers and statuses are illustrative, not imported entries.

- A built standalone `dist/index.html` works offline in a browser; no server or install required.
- The private GitHub Actions workflow **V2 browser checks** uploads this file for review after a UI change.
- For hot reload on Windows, install Node.js 24 LTS, then open `v2/scripts/Preview.cmd`. On first use
  it installs locked JS dependencies, then starts the local preview and opens a browser. If PowerShell
  policy blocks the launcher, use the terminal commands below (do not change machine security policy).
- From either Mac or Windows, in a checkout of the V2 branch:

```sh
cd v2
npm ci
npm run dev
```

Vite opens the browser on localhost:1420, and changes to React/CSS refresh quickly. Stop with Ctrl+C.
Only rerun npm ci when dependencies change. Use `npm test`, `npm run check`, and `npm run build`
for targeted validation. `npm run build` outputs the standalone offline preview file.

## Windows native development (engineering only)

Native dev requires Node.js 24 LTS, Python 3.12, MSVC C++ build tools with the Windows SDK,
Rust stable using the MSVC toolchain, and WebView2. See https://v2.tauri.app/start/prerequisites/.
From PowerShell in `v2`:

```powershell
npm ci
python -m venv .venv
.venv/Scripts/python.exe -m pip install pyinstaller==6.16.0 python-rtmidi==1.5.8 -r engine/update-requirements.txt
./scripts/build-engine.ps1
npm run desktop:dev
```

Run `npm run desktop:build` to package an **unsigned development installer** with a separate app identity,
product name and install location. Never publish it as the latest stable GitHub release.

The Windows workflow builds and tests on native changes only, not every React/CSS edit. It installs
the separate preview on a clean CI runner and runs the read-only fixture bridge self-test. It uploads
an unsigned artifact only; no stable release is published. UI-only changes trigger fast browser checks.
Do not manually dispatch the existing V1 release workflow from v2-development.

## Architecture boundary

- React/TypeScript: presentation and validated fixture view model.
- Browser: inline synthetic fixture snapshot.
- Native: Tauri/Rust invokes a fixed, bundled Python executable with allowlisted read-only
  commands and bounded deadlines (see 0.2.0 below). The renderer displays a visible native-error fallback if it fails.
- Fixture engine uses the same JSON as the browser. The fixture command still does not reference real libraries, drivers, databases or settings. The short-lived executable is deliberately an initial adapter, **not** the intended
  long-lived supervised Python service, full IPC protocol, or a replacement for the proven V1 engine.
- V2's package and update identity are independently scoped. Updater, signed packaging, production-data
  writes/migration and hardware operation are not implemented.

## Acceptance

Browser build and model tests, fixture-engine unit tests, Windows packaging and fresh installation
must pass separately. Measure hot reload and packaging on the target PC; no performance claim until
measured. Review the visual design with Nigel before adding production workflows. Actual requirements
still come from the V1 spec, history, tests, current Studio Setup Guide and Nigel's decisions.

For an optional browser integration smoke test after `npm run build`, install Playwright in an isolated
Python environment, run `python -m playwright install chromium`, then `python scripts/browser_smoke.py`.
Use `CHROMIUM_PATH` to select an installed Chromium executable. This exercise is separate from the
rapid Node model tests and build check. The 0.1.0 native bridge and launch passed CI and Nigel's PC test; 0.2.0 needs new CI and bench validation.

## 0.2.0 — Read-only Presets integration

Nigel approved the look and confirmed native fixture operation on the Windows studio PC.
Install this development update over **Studio Manager 2 Preview 0.1.0**, not V1.

1. Open Presets in Studio Manager 1.x once so its normal index exists. Close V1.
2. Open V2 Presets and choose **Load V1 presets**. The source is the exact V1 local
   `%LOCALAPPDATA%\StudioManager\patches.db` index. If V1 still has a write-capable handle
   open, the import refuses it; close V1 and retry.
3. V2 copies the database and any WAL/rollback journal using read-only file handles into
   its own app-data staging directory; SQLite is never opened on V1. It checks integrity
   and the current V1 schema and consolidates the staged copy before atomic replacement.
   Originals and device/file paths are never traversed or modified. A previous snapshot
   stays available if a staged import fails. Allow time and local disk space for a copy of
   the database; nothing is uploaded to Drive or another service.
4. Search by name or stable existing ID, use V1 syntax such as `type:bass rating:>=4`,
   `tag:warm`, `crate:"name"` or `source:factory`, and filter by instrument, type, source and rating.
   The actual V1 search/registry/type logic is reused directly from `sm`; the new host never
   constructs `sm.patches.library.db.DB`, which would create/migrate the database.
5. Browse results in pages (100), sort, inspect original type decisions, ratings, tags, notes,
   pack, sources, crate memberships, preview references, and recorded slots. Compare counts
   and selected rows against V1. Slot status is only the last V1 record, not a live read.
6. Refresh from V1 explicitly after closing V1 whenever you want a newer snapshot.

Local snapshot: `%LOCALAPPDATA%\com.nigeltx.studiomanagerv2preview\presets\snapshot.db`.
It contains the copied V1 index, including the indexed preset data; it is V2-owned, local
only, and persists between launches. Only the V2 copy is opened with SQLite query_only
and mode=ro for browse and search. A staged copy may temporarily use additional disk space.
No application settings, hardware ports, audio, managed files or cloud folders are opened.
Other workspaces are demo-only and cannot link to actual Presets records. There are no
editing, scanning, real song links, playback or MIDI operations in this release.

The fixture and Presets commands run in the fixed packaged Python executable, with
serialized, bounded request/response and timeouts from Rust. This remains a short-lived
read-only adapter per request; a supervised persistent service is a later performance
and reliability step once the slice is validated. Windows CI runs tests against synthetic
V1 databases, checks live-writer refusal, packages the engine, then installs and runs both
the fixture and Presets self-tests. Bench validation with Nigel's real index is pending.

## 0.2.1 — Pack filter

A direct **All packs** selector in the real Presets toolbar lists the non-empty pack names
from the saved snapshot's live V1 origins. Choose a pack to filter by exact membership
(including secondary origins); the source filter and pack must match the same origin.
Instrument, type, rating, search, sorting, pagination, and Clear filters all compose with it.
The selected matching pack is shown in results, with the primary pack still in the inspector.
The earlier snapshot works after installing 0.2.1; refresh only if the V1 library changed.
This remains an unsigned, read-only preview. Nigel confirmed 0.2.0 and 0.2.1 working on his studio PC.

## Build optimization (0.2.1, CI-only)

The installed 0.2.1 application is unchanged. The Windows workflow now reuses
Rust dependency build artifacts via the pinned Rust Cache action and the packaged
Python engine via an exact input key (Windows architecture, Python version,
PyInstaller version, engine/source/fixture/build-script contents). No real studio
data, credentials, or finished installer is cached by design. The workspace app
is rebuilt, the old NSIS output is removed, and the fresh installer is tested on
an independent clean Windows runner. Both engine unit and packaged self-tests
still run on cache hits. The source-only/browser loop remains separate: build an
installer when native implementation changes or a package/version bump requests
a new desktop release, not on each small React/CSS edit.

The verified Cargo.lock from the successful initial Windows build is checked in;
CI requires it and will not resolve dependencies anew. Its LF line endings are
preserved on Windows for stable cache keys. Future release-version changes must update the
workspace package version in Cargo.lock along with Cargo.toml; native dependency
changes must deliberately refresh the lock. CI forwards --locked to Cargo and
fails if the lockfile changes during the desktop build. Cache restores are
opportunistic; an absent/evicted cache or a changed Rust toolchain causes a safe
cold build. The build log and job summary record exact cache hits and desktop
build seconds. Compare total package plus clean-install time too (including
cache restore/save), not just the compilation step. Never publish an unverified
artifact, and don't replace Nigel's installed/Drive 0.2.1 just to benchmark CI.

## 0.3.0 — Local Presets management

Install over the existing V2 Preview, not V1. Its 0.2.x snapshot opens in place.
The new native Presets workspace supports:

- V2-only ratings (including unrated), notes, confirmed/add/remove tags, multiple
  user-set types or a return to the imported guess. Original imported IDs remain
  unchanged until coordinated V1 cutover, even when the V2 type differs.
- Manual crates, saved-search smart crates, rename/delete/edit smart rules,
  add/remove selected presets, exact crate and status filters. Manual crate
  deletion deletes only local crate membership, never preset data.
- Page-scoped bulk selection and metadata updates, composable search, filters,
  sorting, table/cards, and persisted filters/view/density/inspector.
- Play existing indexed WAV, MP3, OGG or FLAC recordings from the V1 configured
  library root, up to 5 MiB each, decoded by the Windows WebView. Missing,
  off-root or unsupported files show an error. No external music retrieval,
  synth audition, audio capture, or updates to historical V1 heard counts.

V2 changes are transactions against its own snapshot, recorded by sound hash in
a local edit journal. Refresh closes V1 first, copies its current index, replays
only explicit V2 edits on the staged copy, validates and atomically replaces the
V2 DB. A conflicting crate change aborts refresh rather than losing local edits.
The prior V2 snapshot is retained as `previous-snapshot.db` in the same local
Presets app-data folder (one rolling recovery copy, additional disk space needed).
New or changed V1 metadata is imported except where a V2 edit overrides that field.
The original V1 database, IDs on Drive, preset files and devices are never written.
No V1 back-sync, rescans, duplicate resolution, source reorganization, song links,
or hardware actions yet: those need a separate device/library migration with
backup and undo safeguards. All other sections continue using demo data.

## 0.4.0 — Take 5 live integration

The native Presets workspace now has an **Instrument connection** panel for
Sequential Take 5. No MIDI ports are enumerated or opened automatically, and
the browser/demo and CI never access physical MIDI hardware. Close Studio
Manager V1, DAWs and editors first, connect Take 5 directly over USB, turn down
monitor volume, and check the acknowledgement. Find MIDI ports, choose the
Take 5 input and output and use **Check connection & save ports**.
V2 uses V1's exact name matching, device-inquiry and edit-buffer-read preflight;
it remembers the pair locally in V2 app data. The channel is from the device
(V1 convention: channel 16 if All). The dashboard reports the last successful
check, not an open session: connections are opened and closed per operation.

Select a Take 5 sound from the existing V2 library and choose **Take 5 audition**.
The indexed single-program/edit-buffer record must pass V1 format and sound-hash
checks. Choose a short existing V1 test phrase and velocity (1–100, default 70).
V2 checks the device identity again, reads and durably journals its current
unsaved edit buffer, sends only a temporary edit-buffer dump, verifies readback,
plays the bounded test notes, sends note-off/sustain-off and all-notes-off, and
restores and verifies the captured original buffer. No stored program, program
change, bank selection, transport clock, or factory commands may pass the
explicit outbound MIDI gate. There is no keyboard-through or indefinite live
audition in this release, and no actual audio recording is created.

If a cable is disconnected or the process is interrupted after capture, the
original recovery record stays at V2 local app data `midi/take5-recovery.json`.
Keep the same device/ports/channel and use the explicit **Recover original sound**
action before another audition. Recovery replaces the current unsaved edit
buffer, not a stored preset. Keep the Take 5 idle and connected during the
operation; normal window close is blocked while MIDI work is running. A hardware
failure or forced process termination cannot guarantee immediate restoration,
which is why the recovery record is retained. Close V1 and any other MIDI
applications and keep them closed throughout. V2 checks the installed V1
executable before operations and uses the V1 Windows MIDI stack lock within its
serialized engine process. It cannot control other processes or identify a
different physical Take 5 with the same port names.

The Windows CI pins python-rtmidi 1.5.8 in the engine cache key, verifies the
bundled native import, and exercises the full edit-buffer/notes/recovery path
against a synthetic peer. Browser smoke tests use synthetic IPC only. No real
MIDI hardware or studio recordings are accessed by CI. Hardware bench
validation on Nigel's Take 5 is still required. V1/main, original presets,
other instruments, audio files, IDs, and V2's existing local metadata remain
unchanged. Stored-slot transfers, factory operations, hardware scans/sync and
additional devices are not part of 0.4.0.

## 0.5.0 — Take 5 read and backup

Presets → **Read & backup** opens the Take 5 workspace. Since 0.6.2, close
V1 and other MIDI applications and leave the instrument idle; each explicit
read/backup button is its own acknowledgement. No separate checkbox or manual
connection check is required for reads. Choose U1–U16 or
F1–F16 and a slot; **Read slot** captures one stored preset, **Read bank**
captures all 16, and **Back up all user banks** captures U1–U16 (256 slots,
including U16-16 Basic Program). Factory banks may be read but never written.
The live progress shows the actual number of validated replies, not an
estimate. A full backup can take several minutes.

Every operation re-identifies the Take 5, reads and validates the current edit
buffer, and requests the selected stored programs by V1's proven protocol.
The separate read-only gate accepts only inquiry, edit-buffer read and the
exact selected slot read requests. It rejects every MIDI send/write/note and
requires a complete valid program dump with matching bank and slot. After
reading, the original edit buffer is checked again without sending any
restore/write command. A missing/wrong reply, failed preflight, or unverified
edit buffer stops the capture; no partial backup is published. Recovery from
an interrupted 0.4.0 audition must be completed before reading.

A capture is an immutable timestamped ZIP in
`%LOCALAPPDATA%\com.nigeltx.studiomanagerv2preview\midi\backups\take5`.
The archive uses V1-compatible concatenated, addressed SysEx bank files
(`U01.syx` … `F16.syx`) and `manifest.json` with exact slot addresses,
names, V1 sound hashes, SHA-256 of each raw message, firmware and UTC capture
time. Every requested slot is retained even if the sound repeats or is Basic
Program. Before publishing the ZIP, reopen it and check CRC, bank sizes,
complete requested coverage, correct addresses and every manifest/hash.
A failed capture never replaces an existing backup. Verification is of the
received data and saved archive; the Take 5 wire format has no checksum and
this does not independently read each stored slot twice. Copy the local
backup folder to a separate storage location for long-term protection.

**Saved captures** lists the 50 latest local ZIPs (older files remain in the
folder). Selecting a capture verifies its bytes again and displays its
captured banks/slots, not a live scan. Exact sound identities are compared
against the current local V2 snapshot if available; an unmatched sound is not
assumed empty. No preset is imported into the library, and no source file,
Drive data, V1 database, local index, or stored synth preset is edited.
Opening the fixed local backup folder lets the owner copy backups elsewhere.
Stored-slot writes, restore-to-slot, and backup-to-library import are future
work. The existing temporary audition and recovery remain as in 0.4.0.

Tests include synthetic single/factory-bank/full-user reads, strict
read-only outbound gating, missing/wrong slot rejection, ZIP verification,
local snapshot comparison and browser UI. Installed Windows self-test
exercises a synthetic factory-bank capture and verified backup. No tests
enumerate or open real MIDI ports.


## 0.5.1 — Studio Drive backup delivery

The Take 5 capture workflow still verifies and retains its local V2 ZIP,
then copies the exact archive into `Studio/Patches/Take 5/Backups/Studio Manager V2`
in the existing Drive for desktop Studio location. The destination is resolved
read-only from the V1 Studio setting (or the imported library root). No OAuth
credentials or direct cloud calls are added. Delivery is verified on the local
synced filesystem; Drive for desktop controls cloud synchronization.

If Drive is unavailable, the local backup remains safe. **Sync local backups**
copies previously saved 0.5.0 or 0.5.1 archives without opening MIDI, verifying
each ZIP and refusing to overwrite a different same-name file. Identical
existing copies are verified rather than duplicated. The saved catalog combines
both folders; local copies are never deleted. Open either folder from the UI.


## 0.6.1 — Simplified Take 5 restore

Open **Presets → Read & backup**, choose a verified saved ZIP, and scroll to
**Restore from selected backup**. Select one captured preset or a complete
captured bank and the user destination. All U1–U16 slots, including U16-16,
are normal destinations in V2 at Nigel's request; V1's reserved-slot behavior
is not changed. Factory banks can be read and used as sources but never written.

**Restore** is an explicit acknowledgement that other MIDI apps are closed
and the Take 5 is idle. It does not require the separate manual-read checkbox
or a connection-tab visit. The engine checks the Drive folder anew and uses
the saved MIDI pair (or a unique detected pair if no settings exist), then
verifies the device identity and original edit buffer. It reads every destination, saves a ZIP of the current destination slot/bank locally and
verifies an identical copy in the Studio Drive sync folder. Drive cloud sync is
managed by Drive for desktop; the application verifies the local sync folder.
The preview names every current and incoming preset and skips identical data.
The owner must click **Confirm restore** after reviewing the listed changes.
Failures are explained beside Restore; no device is opened on page load,
and ambiguous or changed saved MIDI ports require explicit setup. After 15 minutes or if any destination,
archive, device ports or firmware changed, a new preview is required.

A durable recovery journal is written before sending stored-program SysEx.
The V1 Take 5 send helper and a separate exact-message one-slot gate ensure
every write has a matching pre-read and addressed readback. For U16-16 (which
V1 still reserves), V2 uses the same gated pre-read and underlying V1 driver.
No MIDI notes, edit dumps or factory writes can pass the stored-write gate.
An independent final read verifies the selected destinations. A failure stops
the transaction; no blind retries. If the edit buffer cannot be verified,
recover the saved original edit buffer first. **Recover interrupted restore**
then previews the actual current sounds and the rollback sounds, limited to
attempted destinations, saves a second pre-recovery backup, and requires its
own confirmation. Completed rollback ZIPs stay in Saved captures and can be
restored with the same safeguards. No V1 files, library metadata, or old
backups are modified. Synthetic tests cover single/bank restore, U16-16,
blocked factory writes, interrupted recovery, stale previews, and offline
Drive. Physical restore remains to be confirmed on Nigel's Take 5.


## 0.6.2 — Simplified Take 5 read and backup

Read slot, Read bank and Back up all user banks now start the same guarded
connection preflight as Restore. They use saved ports or verify a single
detected pair on first use, never guess between devices or replace saved
ports automatically. Missing ports, recovery and read failures are explained
beside the buttons; genuine edit-buffer recovery remains explicit. No MIDI
is opened automatically. Each successful read shows its captured slot/name
(or count) and Drive delivery status directly beside the controls. Local ZIP
and sync behavior, firmware/identity checks, read-only MIDI gate, complete
archive validation and stored restore safeguards are unchanged.

## V2 CI artifact retention

Temporary V2 installer, browser-preview and screenshot artifacts expire after
three days. Delivered Windows installers are retained separately on Nigel's
Studio Google Drive only after package and clean-PC checks pass and the copied
file's checksum is verified. The checked-in Cargo.lock remains required and
must not change during the locked build; uploading another lockfile artifact
on every build is unnecessary. V1/main and permanent GitHub releases are
unchanged.

## 0.6.3 — signed in-app V2 updates (Windows only)

The public repository's V2 prerelease channel uses tags `v2-preview-X.Y.Z`; it
never uses GitHub's latest stable release and never publishes a V1 release.
The app checks at startup and from Settings, shows signed release notes,
requires confirmation, verifies the manifest using Sigstore's public trust
root and the exact V2 build workflow identity, confirms the installer SHA-256,
size and PE header, stages a separate helper, and closes/restarts after install.
No GitHub credentials or long-lived signing secrets are embedded. These are
Sigstore-signed update manifests, not Authenticode-signed Windows installers.
The existing current-user app identity and local data are retained.

The native gate prevents installation during a library/MIDI operation or
pending Take 5 recovery. A separate worker runs outside the install location,
waits for the parent to exit, verifies the signed bytes again, installs, and
restarts. Synthetic Windows CI verifies the real signed manifest, rejects a
tampered installer and exercises the helper with a data-preservation marker.
Only after exact browser checks, Windows packaging, signature verification and
clean-PC tests pass does CI publish a distinct V2 prerelease; existing versions
are never overwritten. Drive remains the manual bootstrap/fallback channel.
For each new version update `update-notes.txt` and all existing version fields.

## 0.6.4 — in-app update validation

A version-only release to test the 0.6.3 signed updater on Nigel's Windows PC.
All Take 5 and preset behavior remains unchanged. The 0.6.3 physical slot readback
verified Study 06 at the intended U1-15 destination, with matching sound hash
and a verified Drive backup. Install 0.6.4 via Settings or the startup update
prompt, then confirm restart, version and retained settings/preset data. Keep
0.6.3 as the physically tested fallback until successful update validation.

## 0.7.0 — instrument-first Presets and reusable bank map

Choose the instrument first. Take 5 and Subsequent 37 default to Banks &
Programs, with a separate instrument-scoped Preset Library tab (including
pack/source filters, metadata, recordings and crates). Other instruments
continue to use their scoped library. Clearing filters never clears the
instrument. The bank grid has one address per memory slot, banks down and
program numbers across, with explicit user/factory group, search highlighting,
full names on selected slots and tooltips, and one exact library link where
a matching sound hash exists.

The bank inventory is read-only: the latest timestamped observation per slot
comes from the copied V1 slot_state, verified local Take 5 archives (up to the
newest 200), and verified post-restore observations in a V2-local sidecar.
Backup captures are historical, not live memory, including rollback captures.
Repeated init sounds retain every address; an unread slot is not inferred
blank. Factory Take 5 banks are actual read-only memory, and all U1–U16 are
normal user slots. Click a slot to select it, then Read / backup or Restore
here to open the existing protected flow with that address preselected.
No automatic MIDI, auto writes, init writes, or new source-file scans.
Successful existing reads and restores refresh the map on closing the dialog.
If history persistence fails after verified restore, the app reports the
failure to refresh history rather than treating the hardware write as failed.
Pending restore recovery warns that the map is historical.

The same layout-driven UI renders the 16 × 16 Subsequent 37 inventory from
V1 records. Banks 1–9 are the default factory collection and 10–16 user;
a valid custom V1 sub37 factory-bank setting is respected. They are not
hardware write-protected, and no Subsequent 37 MIDI operations are enabled
until its separate driver integration is tested. No V1 changes.

## 0.7.1 — Take 5 bank-grid audition and arrangement

Enable MIDI once per bank workspace after closing V1/other MIDI apps and leaving the Take 5 idle. Click any Take 5 slot to request its current stored sound and audition it through the temporary edit buffer, restoring and verifying the original edit buffer. Right-click a user slot (or use the selected-slot actions) to swap, move or delete. Choose the second slot directly on the grid, then confirm the live before/after preview. Move copies the source before clearing it and replaces the destination; swap keeps both. Delete writes the exact existing V1 editor stock Basic Program (bundled data, SHA-256 checked), with no reserved slot. Each write uses the existing journal, verified local and Drive rollback, stale-preview recheck and final physical readback. Two-slot rollback archives use sorted paired bank and slot arrays; recovery uses the existing Read & backup workflow. Factory destinations are blocked, and no MIDI is sent on mount. Moog remains historical only. Synthetic tests cover these operations; physical device validation remains with Nigel.

## 0.7.2 — stored preset verification and persistent recovery confirmation

The previous generic “readback or original edit buffer” error did not distinguish slow flash writes, rejected stored writes, changed stored data or the panel's temporary edit buffer. Allow 1 second for the stored write and bounded read-only retries (no repeat stored sends). Check the expected address and all 4096 decoded program bytes, excluding only the six transport padding bytes; preserve the original exact ZIP bytes and the actual independently verified readback. If a verified write loads the exact incoming sound into the edit buffer, the guarded device may send only the saved preflight original edit and verify it. Unexpected changes, failed/no replies and mismatching program data still preserve the journal and stop before the next write. Final independent slot verification and original edit verification are required. The distinct diagnostic persists in the pending journal; a local successful receipt (including original-sound recovery with zero stored writes) is persisted before journal retirement. Bank grid and Read & backup show the last verified operation and slot names; pending recovery supersedes historical success. Existing 0.7.1 journals retain compatibility; older cleared journals have no retroactive success receipt. Full checks use synthetic peers, never real MIDI or studio presets. Real hardware validation remains Nigel's.


## 0.7.3 — native stored-program audition and recovery-safe updates

The Take 5 bank grid now uses native CC32/Program Change and a read-only stored/edit sound comparison before playing. Sound mode is default (middle C, velocity 70, two seconds); the selected program remains active, so save any unsaved panel edits first. Sequence mode is opt-in: confirm the Take 5's dedicated USB clock input uses Clock Mode IN (not IN THRU), and other studio transports are stopped. V2 transmits a bounded three-second 120 BPM audition clock with Start and Stop to that identified port; it never changes the synth's clock configuration, parameters, or stored data. If the sequence does not play, check the existing clock routing and whether the preset has a sequence. The official Take 5 MIDI Implementation V2 (p. 2) describes the legacy eight-bank mapping; the OS 2.0 addendum expands to 16 user + 16 factory banks. V2 uses the OS 2.x bank numbering used by the stored dump driver and compares the live selected sound before playing; actual expanded-bank Program Change and transport behavior require physical verification. No temporary edit-buffer transfer or recovery journal for bank-grid audition; library-file audition remains the separate existing temporary-preview operation.

The signed updater permits installation while an idle recovery record exists, leaving all recovery bytes untouched. Active operation and cross-process locks, signature/identity checks, installer hash/size/PE validation, and the installed helper remain unchanged. Previous versions with pending recovery may still need this installer manually once; install over V2 without uninstalling or deleting local data. Tests cover exact native selection/transport messages, refusal on mismatch, cleanup, pending-recovery preservation, and active-operation exclusion. Windows clean-PC CI also verifies byte-for-byte recovery record preservation across installation.
