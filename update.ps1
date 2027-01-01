param(
    [Parameter(Mandatory = $true)]
    [int]$WaitPid
)

$ErrorActionPreference = "Stop"
$Repository = "TEnderMx/CMMS-MA-Capital"
$ArchiveName = "Capital Biomedical Toolkit.zip"
$InstallDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$Executable = Join-Path $InstallDirectory "Capital Biomedical Toolkit.exe"
$TemporaryDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("capital-toolkit-update-" + [guid]::NewGuid().ToString("N"))

function Stop-WithError([string]$Message) {
    Write-Host $Message -ForegroundColor Red
    Read-Host "Press Enter to close"
    exit 1
}

try {
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        throw "The updater must be placed beside Capital Biomedical Toolkit.exe."
    }

    if ($WaitPid -gt 0) {
        try {
            Wait-Process -Id $WaitPid -Timeout 120 -ErrorAction Stop
        }
        catch {
            if (Get-Process -Id $WaitPid -ErrorAction SilentlyContinue) {
                throw "The application did not close. Close it manually, then run the updater again."
            }
        }
    }

    $deadline = [DateTime]::UtcNow.AddSeconds(120)
    do {
        $running = Get-Process -Name ([System.IO.Path]::GetFileNameWithoutExtension($Executable)) -ErrorAction SilentlyContinue |
            Where-Object { try { $_.Path -eq $Executable } catch { $false } }
        if (-not $running) { break }
        if ([DateTime]::UtcNow -ge $deadline) {
            throw "Another copy of the toolkit is still running. Close it before updating."
        }
        Start-Sleep -Milliseconds 500
    } while ($true)

    New-Item -ItemType Directory -Path $TemporaryDirectory | Out-Null
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repository/releases/latest" `
        -Headers @{ Accept = "application/vnd.github+json"; "User-Agent" = "Capital-Group-Biomedical-Toolkit" } `
        -TimeoutSec 20
    if (-not $release.tag_name -or $release.draft -or $release.prerelease) {
        throw "GitHub did not return a published stable release."
    }

    $archiveAsset = $release.assets | Where-Object { $_.name -eq $ArchiveName } | Select-Object -First 1
    $checksumAsset = $release.assets | Where-Object { $_.name -eq "$ArchiveName.sha256" } | Select-Object -First 1
    foreach ($asset in @($archiveAsset, $checksumAsset)) {
        if (-not $asset -or $asset.browser_download_url -notmatch '^https://github\.com/TEnderMx/CMMS-MA-Capital/releases/download/') {
            throw "The latest release is missing a trusted application archive or checksum."
        }
    }

    $archivePath = Join-Path $TemporaryDirectory $ArchiveName
    $checksumPath = Join-Path $TemporaryDirectory "$ArchiveName.sha256"
    Invoke-WebRequest -Uri $archiveAsset.browser_download_url -OutFile $archivePath -TimeoutSec 300
    Invoke-WebRequest -Uri $checksumAsset.browser_download_url -OutFile $checksumPath -TimeoutSec 30

    $checksumText = Get-Content -LiteralPath $checksumPath -Raw
    $checksumMatch = [regex]::Match($checksumText, '(?i)\b([a-f0-9]{64})\b')
    if (-not $checksumMatch.Success) {
        throw "The release checksum file is invalid."
    }
    $actualHash = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash
    if ($actualHash -ne $checksumMatch.Groups[1].Value.ToUpperInvariant()) {
        throw "The downloaded application failed SHA-256 verification. No files were installed."
    }

    $stagingDirectory = Join-Path $TemporaryDirectory "staging"
    Expand-Archive -LiteralPath $archivePath -DestinationPath $stagingDirectory -Force
    $stagedExecutable = Join-Path $stagingDirectory "Capital Biomedical Toolkit.exe"
    if (-not (Test-Path -LiteralPath $stagedExecutable -PathType Leaf) -or
        -not (Test-Path -LiteralPath (Join-Path $stagingDirectory "update.bat") -PathType Leaf)) {
        throw "The release archive is incomplete. No files were installed."
    }

    $robocopy = Join-Path $env:SystemRoot "System32\robocopy.exe"
    & $robocopy $stagingDirectory $InstallDirectory /E /COPY:DAT /DCOPY:DAT /R:2 /W:1 /NFL /NDL /NJH /NJS /NP `
        /XF "update.ps1" "update.bat"
    if ($LASTEXITCODE -ge 8) {
        throw "Copying the update failed (robocopy exit code $LASTEXITCODE)."
    }

    Write-Host "Updated to $($release.tag_name)."
    Start-Process -FilePath $Executable -WorkingDirectory $InstallDirectory
}
catch {
    Stop-WithError "Update failed: $($_.Exception.Message)"
}
finally {
    if (Test-Path -LiteralPath $TemporaryDirectory) {
        Remove-Item -LiteralPath $TemporaryDirectory -Recurse -Force -ErrorAction SilentlyContinue
    }
}
