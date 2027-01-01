param(
    [Parameter(Mandatory = $true)]
    [int]$ProcessId
)

$ErrorActionPreference = "Stop"
$repository = "TEnderMx/CMMS-MA-Capital"
$assetName = "Biomedical Suite.zip"
$releaseApi = "https://api.github.com/repos/$repository/releases/latest"
$installDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$executablePath = Join-Path $installDirectory "Biomedical Suite.exe"
$temporaryDirectory = Join-Path $env:TEMP ("BiomedicalSuiteUpdate-" + [guid]::NewGuid().ToString("N"))

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

    $runningProcess = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if ($runningProcess) {
        $runningProcess | Wait-Process -Timeout 120
    }

    $release = Invoke-RestMethod -Uri $releaseApi -Headers @{
        Accept = "application/vnd.github+json"
        "User-Agent" = "Biomedical-Suite-Updater"
    }
    if ($release.draft -or $release.prerelease) {
        throw "GitHub did not return a published stable release."
    }

    $assetsByName = @{}
    foreach ($asset in $release.assets) {
        $assetsByName[$asset.name] = $asset.browser_download_url
    }
    $archiveUrl = $assetsByName[$assetName]
    $checksumUrl = $assetsByName["$assetName.sha256"]
    $trustedPath = "/$repository/releases/download/"
    foreach ($url in @($archiveUrl, $checksumUrl)) {
        $parsedUrl = [Uri]$url
        $decodedPath = [Uri]::UnescapeDataString($parsedUrl.AbsolutePath)
        if (
            $parsedUrl.Scheme -ne "https" -or
            $parsedUrl.Host -ne "github.com" -or
            -not $decodedPath.StartsWith($trustedPath, [StringComparison]::Ordinal)
        ) {
            throw "The latest release is missing a trusted app archive or checksum."
        }
    }

    New-Item -ItemType Directory -Path $temporaryDirectory | Out-Null
    $archivePath = Join-Path $temporaryDirectory $assetName
    $checksumPath = Join-Path $temporaryDirectory "$assetName.sha256"
    $extractDirectory = Join-Path $temporaryDirectory "extracted"
    Invoke-WebRequest -Uri $archiveUrl -OutFile $archivePath -UseBasicParsing
    Invoke-WebRequest -Uri $checksumUrl -OutFile $checksumPath -UseBasicParsing

    $expectedHash = ((Get-Content -Raw $checksumPath).Trim() -split "\s+")[0]
    if ($expectedHash -notmatch "^[A-Fa-f0-9]{64}$") {
        throw "The release checksum file is invalid."
    }
    $actualHash = (Get-FileHash -Path $archivePath -Algorithm SHA256).Hash
    if ($actualHash -ne $expectedHash) {
        throw "The downloaded update failed its SHA-256 checksum verification."
    }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::OpenRead($archivePath)
    try {
        $extractRoot = [IO.Path]::GetFullPath($extractDirectory) + [IO.Path]::DirectorySeparatorChar
        foreach ($entry in $archive.Entries) {
            $entryPath = [IO.Path]::GetFullPath((Join-Path $extractDirectory $entry.FullName))
            if (-not $entryPath.StartsWith($extractRoot, [StringComparison]::OrdinalIgnoreCase)) {
                throw "The update archive contains an invalid path."
            }
        }
    }
    finally {
        $archive.Dispose()
    }

    Expand-Archive -Path $archivePath -DestinationPath $extractDirectory
    $stagedExecutable = Join-Path $extractDirectory "Biomedical Suite.exe"
    if (-not (Test-Path -LiteralPath $stagedExecutable -PathType Leaf)) {
        throw "The update archive does not contain Biomedical Suite.exe at its root."
    }

    Get-ChildItem -LiteralPath $extractDirectory -Force |
        Copy-Item -Destination $installDirectory -Recurse -Force
    Start-Process -FilePath $executablePath -WorkingDirectory $installDirectory
}
catch {
    Write-Host "The application update could not be installed: $_" -ForegroundColor Red
    Read-Host "Press Enter to close this window"
    exit 1
}
finally {
    if (Test-Path -LiteralPath $temporaryDirectory) {
        Remove-Item -LiteralPath $temporaryDirectory -Recurse -Force
    }
}
