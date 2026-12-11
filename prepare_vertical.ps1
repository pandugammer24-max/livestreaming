param(
    [Parameter(Mandatory=$true)][string]$InputVideo,
    [string]$OutputVideo = "vertical_ready_9_16.mp4",
    [ValidateSet("blur_pad","crop")][string]$Mode = "blur_pad",
    [ValidateSet("1080x1920","720x1280")][string]$Resolution = "720x1280",
    [switch]$SmallUpload
)

if ($SmallUpload) {
    $Resolution = "720x1280"
    $w, $h = @(720, 1280)
    $br = "1200k"
    $buf = "2400k"
    $abr = "96k"
} else {
    $w, $h = if ($Resolution -eq "1080x1920") { @(1080, 1920) } else { @(720, 1280) }
    $br = if ($w -eq 1080) { "4500k" } else { "3000k" }
    $buf = if ($w -eq 1080) { "9000k" } else { "6000k" }
    $abr = "128k"
}

if ($Mode -eq "crop") {
    $vf = "scale=-2:${h},crop=${w}:${h},fps=30,format=yuv420p"
} else {
    $vf = "split=2[bg][fg];[bg]scale=${w}:${h}:force_original_aspect_ratio=increase,crop=${w}:${h},gblur=sigma=28,eq=brightness=-0.16[bg2];[fg]scale=${w}:-2:force_original_aspect_ratio=decrease[fg2];[bg2][fg2]overlay=(W-w)/2:(H-h)/2,fps=30,format=yuv420p"
}

Write-Host "Converting $InputVideo -> $OutputVideo ($Resolution, $br CBR for zero-lag live)..."
ffmpeg -y -i $InputVideo -vf $vf -c:v libx264 -preset medium -b:v $br -minrate $br -maxrate $br -bufsize $buf -g 60 -keyint_min 60 -sc_threshold 0 -c:a aac -b:a $abr -ar 48000 -ac 2 -movflags +faststart $OutputVideo
$mb = [math]::Round((Get-Item $OutputVideo).Length / 1MB, 1)
Write-Host "Done! Ready file: $OutputVideo ($mb MB)"
