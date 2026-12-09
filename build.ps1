<#
.SYNOPSIS
    Builds a standalone portable Windows executable (dist\TakeoutPhotosOrganizer.exe)
    with ExifTool bundled inside.
#>
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "1/3 Ensuring Python dependencies are synced..." -ForegroundColor Cyan
uv sync --python 3.12 --extra dev
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "2/3 Ensuring standalone ExifTool is bundled in vendor\exiftool..." -ForegroundColor Cyan
uv run python scripts/fetch_exiftool.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "3/3 Building portable Windows executable via PyInstaller..." -ForegroundColor Cyan
uv run pyinstaller --clean --noconfirm takeout_organizer.spec
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$exePath = Join-Path $PSScriptRoot "dist\TakeoutPhotosOrganizer.exe"
if (Test-Path $exePath) {
    $sizeMb = [Math]::Round((Get-Item $exePath).Length / 1MB, 1)
    Write-Host "`nBuild succeeded: $exePath ($sizeMb MB)" -ForegroundColor Green
} else {
    Write-Error "Expected executable was not produced at $exePath"
}
