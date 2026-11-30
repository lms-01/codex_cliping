$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

if (!(Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
$studioPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
& $studioPython -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt
if ($LASTEXITCODE) { exit $LASTEXITCODE }

if (!(Test-Path -LiteralPath '.tools/ffmpeg-9.1-essentials_build/bin/ffprobe.exe')) {
    New-Item -ItemType Directory -Force .tools | Out-Null
    $studioArchive = '.tools/ffmpeg-9.1.zip'
    curl.exe --fail --location --silent --show-error --retry 2 --output $studioArchive https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    Expand-Archive -LiteralPath $studioArchive -DestinationPath .tools -Force
    Remove-Item -LiteralPath $studioArchive
}

$env:HF_HUB_DISABLE_XET = '1'
& $studioPython -c "from faster_whisper.utils import download_model; download_model('base', cache_dir='.tools/models')"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $studioPython -c "from media import speech_model; speech_model()"
exit $LASTEXITCODE
