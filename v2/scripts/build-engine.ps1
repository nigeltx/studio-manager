$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$python = if (Test-Path '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { 'python' }
$fixture = (Resolve-Path src/fixtures.json).Path
New-Item -ItemType Directory -Force src-tauri/resources, .engine-build | Out-Null
& $python -m PyInstaller --noconfirm --clean --onedir --name studio-engine --distpath src-tauri/resources --workpath .engine-build/work --specpath .engine-build --add-data "$fixture;." engine/fixture_engine.py
if ($LASTEXITCODE -ne 0) { throw 'Fixture engine packaging failed' }
& ./src-tauri/resources/studio-engine/studio-engine.exe snapshot | ConvertFrom-Json | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Fixture engine smoke test failed' }
