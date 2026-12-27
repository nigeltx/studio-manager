# Studio Manager V2
Read CLAUDE.md and HISTORY.md in the repository root for behavioral invariants before porting production features.
Nigel is the owner and reviews workflow/design; deliver tested changes and simple preview links, not debugging tasks.
Use "preset" in UI, preserve internal V1 Patches paths/IDs, and maintain six sections. Deluge owns arrangement.
Work under v2/ and V2-specific CI paths; keep main and V1 code/releases untouched until explicit cutover approval.
Never import real studio data or access actual MIDI hardware in demos, CI or tests; use synthetic fixtures.
Never invent instrument commands or ignore the established device-locking and backup/rollback constraints.
Favor small reviewable UI changes, quick browser preview, and native builds only for native changes.
