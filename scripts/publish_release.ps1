<#
.SYNOPSIS
    Publishes docs/USER_MANUAL.pdf + screenshot to main and creates the v1.0.0 GitHub Release
    with TakeoutPhotosOrganizer.exe and TakeoutPhotosOrganizer_Manual.pdf attached.
.NOTES
    Requires GitHub CLI (`gh`) authenticated via `gh auth login`.
#>
param(
    [string]$Tag = "v1.0.0",
    [string]$Repo = "Seneca57/google-photos-takeout-organizer"
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    if (Test-Path "C:\Program Files\GitHub CLI\gh.exe") {
        $env:Path = "C:\Program Files\GitHub CLI;$env:Path"
    } else {
        Write-Host "GitHub CLI (gh) not found. Install it with: winget install GitHub.cli" -ForegroundColor Yellow
        Write-Host "Then sign in once with: gh auth login" -ForegroundColor Yellow
        exit 1
    }
}

$exePath = ".\dist\TakeoutPhotosOrganizer.exe"
$pdfPath = ".\docs\USER_MANUAL.pdf"
$distPdfPath = ".\dist\TakeoutPhotosOrganizer_Manual.pdf"
$screenshotPath = ".\docs\app_screenshot_raw.png"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

if (-not (Test-Path $exePath)) {
    Write-Host "Building TakeoutPhotosOrganizer.exe first..." -ForegroundColor Cyan
    & .\build.ps1
}
if (-not (Test-Path $pdfPath)) {
    Write-Host "Generating 1-page PDF manual first..." -ForegroundColor Cyan
    uv run python scripts/build_manual.py --capture
}
Copy-Item -Force $pdfPath $distPdfPath

function Push-BinaryToMain {
    param([string]$LocalFile, [string]$RepoPath, [string]$Message)
    $b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes((Resolve-Path $LocalFile)))

    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $shaRaw = gh api "repos/$Repo/contents/$RepoPath" --jq ".sha" 2>$null
    $shaOk = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = $prevEap

    $payload = @{
        message = $Message
        content = $b64
        branch  = "main"
    }
    if ($shaOk -and $shaRaw) {
        $payload.sha = ($shaRaw | Out-String).Trim()
    }

    $jsonFile = [IO.Path]::GetTempFileName()
    try {
        $jsonText = $payload | ConvertTo-Json -Compress
        [IO.File]::WriteAllText($jsonFile, $jsonText, $utf8NoBom)
        gh api --method PUT "repos/$Repo/contents/$RepoPath" --input $jsonFile | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to upload $RepoPath (exit code $LASTEXITCODE)"
        }
        Write-Host "Uploaded $RepoPath to main" -ForegroundColor Green
    } finally {
        Remove-Item -Force -ErrorAction SilentlyContinue $jsonFile
    }
}

Write-Host "Uploading PDF manual and dashboard screenshot to main..." -ForegroundColor Cyan
Push-BinaryToMain -LocalFile $pdfPath -RepoPath "docs/USER_MANUAL.pdf" -Message "docs: add 1-page print-ready PDF user manual"
if (Test-Path $screenshotPath) {
    Push-BinaryToMain -LocalFile $screenshotPath -RepoPath "docs/app_screenshot_raw.png" -Message "docs: add dashboard screenshot for README"
}

Write-Host "Creating GitHub Release $Tag with .exe and PDF manual..." -ForegroundColor Cyan
$notes = @"
## Google Photos Takeout Organizer $Tag

One-click portable Windows release — no Python, Perl, or ExifTool installation required.

### Downloads
- **``TakeoutPhotosOrganizer.exe``** — Standalone 64-bit Windows desktop app with ExifTool 13.66 bundled inside.
- **``TakeoutPhotosOrganizer_Manual.pdf``** — Print-ready 1-page visual Quick-Start Manual with annotated screenshot and callouts (``A``–``H``).

### Highlights
- Read-only source protection (original Takeout files are never modified or deleted).
- Smart Google Takeout JSON matcher (``.supplemental-metadata.json``, truncated 46–51 char filenames, ``IMG_1234(1).jpg`` -> ``IMG_1234.jpg(1).json``, ``-edited`` fallback).
- Selective metadata embedding: Date/Time Taken (+ Windows OS Created/Modified timestamps), GPS (ignoring ``0.0, 0.0``), Description, People, and Original Filename.
- Customizable folder hierarchy tokens + dedicated **Define ``{Filename}``** dialog (fixed prefix/suffix letters & X-digit sequential numbering).
- Adjustable UI font size (11–22px), bold color-coded section cards, test-first run scopes, filterable activity log, and CSV export.
"@

$notesFile = [IO.Path]::GetTempFileName()
try {
    [IO.File]::WriteAllText($notesFile, $notes, $utf8NoBom)

    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $null = gh release view $Tag --repo $Repo 2>$null
    $releaseExists = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = $prevEap

    if ($releaseExists) {
        gh release upload $Tag $exePath $distPdfPath --repo $Repo --clobber
    } else {
        gh release create $Tag $exePath $distPdfPath `
            --repo $Repo `
            --title "Google Photos Takeout Organizer $Tag" `
            --notes-file $notesFile `
            --latest
    }
    if ($LASTEXITCODE -ne 0) {
        throw "gh release command failed with exit code $LASTEXITCODE"
    }
    Write-Host "`nPublished release $Tag -> https://github.com/$Repo/releases/tag/$Tag" -ForegroundColor Green
} finally {
    Remove-Item -Force -ErrorAction SilentlyContinue $notesFile
}
