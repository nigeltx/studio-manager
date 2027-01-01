param([switch]$ReuseCachedEngine)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (-not $ReuseCachedEngine) {
  $python = if (Test-Path '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { 'python' }
  $repo = (Resolve-Path "..").Path
  $fixture = (Resolve-Path src/fixtures.json).Path
  New-Item -ItemType Directory -Force src-tauri/resources, .engine-build | Out-Null
  & $python -m PyInstaller --noconfirm --clean --onedir --paths "$repo" --exclude-module PySide6 --exclude-module mido --exclude-module sm.instruments.iridium.qpat --exclude-module sounddevice --exclude-module sm.patches.ui --exclude-module sm.instruments.iridium.card --exclude-module sm.instruments.iridium.window --exclude-module sm.patches.library.ids --exclude-module sm.patches.library.layout --collect-data sigstore --collect-data certifi --copy-metadata sigstore --copy-metadata pydantic --name studio-engine --distpath src-tauri/resources --workpath .engine-build/work --specpath .engine-build --add-data "$fixture;." --add-data "$repo/sm/data/take5_init.bin;sm/data" engine/fixture_engine.py
  if ($LASTEXITCODE -ne 0) { throw 'Studio engine packaging failed' }
} else {
  Write-Host 'Reusing an exact-input cached engine; running all packaged self-tests.'
}
if (-not (Test-Path './src-tauri/resources/studio-engine/studio-engine.exe')) { throw 'Studio engine executable missing' }
$snapshot = & ./src-tauri/resources/studio-engine/studio-engine.exe snapshot | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $snapshot.schemaVersion -ne 1) { throw 'Fixture engine smoke test failed' }

$result = & ./src-tauri/resources/studio-engine/studio-engine.exe presets_selftest | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $result.ok -or -not $result.value.passed) { throw "Bundled Presets self-test failed: $($result.error)" }

$midi = & ./src-tauri/resources/studio-engine/studio-engine.exe presets_midi_selftest | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $midi.ok -or -not $midi.value.passed -or -not $midi.value.nativeMidiImported -or -not $midi.value.backupVerified -or -not $midi.value.driveCopyVerified -or -not $midi.value.slotRestoreVerified) { throw "Bundled Take 5 capture/audition self-test or MIDI import failed: $($midi.error)" }
