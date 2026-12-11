param(
    [Parameter(Mandatory=$true)][string]$ReadyMp4,
    [Parameter(Mandatory=$true)][string]$StreamKey,
    [double]$Hours = 6.0
)

$totalSecs = [int]($Hours * 3600)
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$rtmp = "rtmp://a.rtmp.youtube.com/live2/$StreamKey"

Write-Host "Starting ZERO-LAG (-c copy) Vertical Live Stream for $Hours hours..."
while ($sw.Elapsed.TotalSeconds -lt $totalSecs) {
    $rem = [int]($totalSecs - $sw.Elapsed.TotalSeconds)
    if ($rem -le 5) { break }
    ffmpeg -re -stream_loop -1 -i $ReadyMp4 -t $rem -c:v copy -c:a copy -flvflags no_duration_filesize -f flv $rtmp
    if ($sw.Elapsed.TotalSeconds -lt $totalSecs - 5) {
        Write-Host "Reconnecting in 4 seconds..."
        Start-Sleep -Seconds 4
    }
}
Write-Host "Live stream finished cleanly."
