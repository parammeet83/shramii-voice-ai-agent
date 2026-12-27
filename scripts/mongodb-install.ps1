# Download portable MongoDB Community Server into tools\mongodb. Needs no administrator rights.
# The download is about 770 MB and comes from MongoDB's official download site.

$ErrorActionPreference = 'Stop'
$version = '8.0.26'
$name = "mongodb-windows-x86_64-$version"
$url = "https://fastdl.mongodb.org/windows/$name.zip"

$tools = Join-Path (Split-Path $PSScriptRoot -Parent) 'tools'
$target = Join-Path $tools 'mongodb'
$downloads = Join-Path $tools 'mongodb-download'
$zip = Join-Path $downloads "$name.zip"

if (Test-Path (Join-Path $target 'bin\mongod.exe')) {
    Write-Host "MongoDB is already installed in $target"
    exit 0
}

New-Item -ItemType Directory -Force $downloads | Out-Null
if (-not (Test-Path $zip)) {
    Write-Host "Downloading $url"
    & curl.exe --fail --location --retry 3 --output "$zip.part" $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed (curl exit code $LASTEXITCODE)" }
    Move-Item "$zip.part" $zip
}

& curl.exe --fail --silent --show-error --location --output "$zip.sha256" "$url.sha256"
if ($LASTEXITCODE -ne 0) { throw 'Could not download the checksum' }
$expected = (Get-Content "$zip.sha256" -TotalCount 1).Split(' ')[0]
$actual = (Get-FileHash $zip -Algorithm SHA256).Hash
if ($actual -ne $expected) {
    Remove-Item $zip
    throw 'The checksum does not match, so the download was deleted. Run this script again.'
}
Write-Host 'Checksum verified'

# Take only the server and its license files. The rest is debug symbols and installers.
Add-Type -AssemblyName System.IO.Compression.FileSystem
$wanted = 'bin/mongod.exe', 'LICENSE-Community.txt', 'THIRD-PARTY-NOTICES', 'MPL-2'
New-Item -ItemType Directory -Force (Join-Path $target 'bin') | Out-Null
$archive = [IO.Compression.ZipFile]::OpenRead($zip)
try {
    foreach ($entry in $archive.Entries) {
        $relative = $entry.FullName.Substring($entry.FullName.IndexOf('/') + 1)
        if ($wanted -contains $relative) {
            $file = Join-Path $target $relative.Replace('/', '\')
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $file, $true)
        }
    }
}
finally {
    $archive.Dispose()
}
if (-not (Test-Path (Join-Path $target 'bin\mongod.exe'))) { throw 'mongod.exe was not in the download' }

Remove-Item -Recurse $downloads
Write-Host "Installed MongoDB $version in $target"
