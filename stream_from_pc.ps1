param(
    [string]$ReadyMp4 = "",
    [string]$StreamKey = "",
    [string]$HorizStreamKey = "",
    [double]$Hours = 6.0
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not $ReadyMp4) {
    $mp4s = Get-ChildItem -Path $PSScriptRoot -Filter "*.mp4" | Where-Object { $_.Name -notlike "vertical_ready*" }
    if ($mp4s.Count -eq 0) {
        $mp4s = Get-ChildItem -Path (Join-Path $PSScriptRoot "media") -Filter "*.mp4" -ErrorAction SilentlyContinue
    }
    if ($mp4s.Count -eq 0) {
        throw "Koi MP4 video nahi mili. Apni video ko is folder mein rakhein ya -ReadyMp4 path dein."
    }
    $ReadyMp4 = $mp4s[0].FullName
}

if (-not $StreamKey) {
    $StreamKey = (Read-Host "YouTube Stream Key paste karein (Vertical ya Default key)").Trim()
}
if (-not $StreamKey) { throw "StreamKey khali nahi ho sakti." }

if (-not $HorizStreamKey) {
    $HorizStreamKey = (Read-Host "Optional: Dual Mode ke liye Default/Horizontal key (single stream ke liye Enter dabayein)").Trim()
}

$env:YOUTUBE_STREAM_KEY = $StreamKey
$env:YOUTUBE_HORIZONTAL_KEY = $HorizStreamKey

Write-Host ""
Write-Host "Selected Video : $ReadyMp4"
Write-Host "Duration       : $Hours hours (auto-reconnect on net drop)"
Write-Host "Stop karne ke liye window band karein ya Ctrl+C dabayein."
Write-Host ""

python tools/stream_loop.py --local-file $ReadyMp4 --hours $Hours --layout blur_pad_9_16
