# Publishes the newest Bad Company Workbench version on GitHub, in one go.
# It reads the version and release notes that are already on GitHub, asks you to confirm,
# and creates the release. GitHub then builds and attaches both downloads (about 5 minutes).

$ErrorActionPreference = 'Continue'   # gh writes normal messages to stderr; don't treat them as errors
$Repo = 'BCWorkbench/bad-company-workbench'
function Pause-Exit($code) { Write-Host ''; Read-Host 'Press Enter to close' | Out-Null; exit $code }

Write-Host '=== Bad Company Workbench - publish a release ===' -ForegroundColor Cyan
Write-Host ''

# 1. GitHub's own command-line tool (one-time install)
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Host 'This needs GitHub CLI (a small free tool from GitHub). It is not installed yet.'
    $a = Read-Host 'Install it now? (Y/N)'
    if ($a -notmatch '^[Yy]') { Pause-Exit 1 }
    winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements
    Write-Host ''
    Write-Host 'Installed. Close this window and double-click "Publish Release" again.' -ForegroundColor Green
    Pause-Exit 0
}

# 2. Signed in to GitHub? (one-time; it opens your browser and you sign in there)
gh auth status 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'First, sign in to GitHub. Your browser will open: sign in there and enter the code shown here.'
    Write-Host ''
    gh auth login --hostname github.com --git-protocol https --web
    if ($LASTEXITCODE -ne 0) { Write-Host 'Sign-in did not finish.' -ForegroundColor Red; Pause-Exit 1 }
}

# 3. Which version is on GitHub, and is it published yet?
$app = gh api "repos/$Repo/contents/fbwb/app.py" -H 'Accept: application/vnd.github.raw'
$m = [regex]::Match(($app -join "`n"), "VERSION = '([^']+)'")
if (-not $m.Success) { Write-Host 'Could not read the version from GitHub.' -ForegroundColor Red; Pause-Exit 1 }
$ver = $m.Groups[1].Value
$tag = "v$ver"

gh release view $tag --repo $Repo 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Host "Version $ver is already published. Nothing to do." -ForegroundColor Green
    Write-Host "https://github.com/$Repo/releases/tag/$tag"
    Pause-Exit 0
}

$notesFile = Join-Path $env:TEMP 'bcwb_release_notes.md'
gh api "repos/$Repo/contents/RELEASE_NOTES.md" -H 'Accept: application/vnd.github.raw' | Set-Content -Path $notesFile -Encoding UTF8

Write-Host "Ready to publish: Bad Company Workbench $ver" -ForegroundColor Yellow
Write-Host '----------------------------------------------'
Get-Content $notesFile | ForEach-Object { Write-Host $_ }
Write-Host '----------------------------------------------'
$a = Read-Host "Publish version $ver now? (Y/N)"
if ($a -notmatch '^[Yy]') { Write-Host 'Nothing was published.'; Pause-Exit 0 }

# 4. Publish. GitHub builds both zips and attaches them by itself.
gh release create $tag --repo $Repo --target main --title "Bad Company Workbench $ver" --notes-file $notesFile
if ($LASTEXITCODE -ne 0) { Write-Host 'Publishing failed (see the message above).' -ForegroundColor Red; Pause-Exit 1 }

Write-Host ''
Write-Host "Published $ver." -ForegroundColor Green
Write-Host 'GitHub is now building the downloads (Windows .exe and Python version).'
Write-Host 'They appear on the release page in about 5 minutes; opening it now...'
Start-Process "https://github.com/$Repo/releases/tag/$tag"
Pause-Exit 0
