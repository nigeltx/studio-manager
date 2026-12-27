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
.venv/Scripts/python.exe -m pip install pyinstaller==6.16.0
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
- Native: Tauri/Rust invokes a fixed, bundled Python executable with a single allowlisted read-only
  command; 12-second deadline. The renderer displays a visible native-error fallback if it fails.
- Fixture engine uses the same JSON as the browser. No studio libraries, drivers, databases or settings
  are referenced. This initial short-lived executable is deliberately a probe, **not** the intended
  long-lived supervised Python service, full IPC protocol, or a replacement for the proven V1 engine.
- V2's package and update identity are independently scoped. Updater, signed packaging, real-data
  migration and hardware operation are not implemented.

## Acceptance

Browser build and model tests, fixture-engine unit tests, Windows packaging and fresh installation
must pass separately. Measure hot reload and packaging on the target PC; no performance claim until
measured. Review the visual design with Nigel before adding production workflows. Actual requirements
still come from the V1 spec, history, tests, current Studio Setup Guide and Nigel's decisions.

For an optional browser integration smoke test after `npm run build`, install Playwright in an isolated
Python environment, run `python -m playwright install chromium`, then `python scripts/browser_smoke.py`.
Use `CHROMIUM_PATH` to select an installed Chromium executable. This exercise is separate from the
rapid Node model tests and build check. Windows bridge and native launch remain pending CI.
