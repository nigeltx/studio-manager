$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Install Node.js 24 LTS first, then run this again.' }
$lockHash = (Get-FileHash package-lock.json).Hash
$stamp = 'node_modules/.studio-manager-lock'
if (-not (Test-Path $stamp) -or (Get-Content $stamp -Raw).Trim() -ne $lockHash) {
    npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
    $lockHash | Set-Content $stamp
}
npm.cmd run dev
