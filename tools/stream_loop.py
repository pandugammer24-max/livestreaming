"""Download/prepare a vertical 9:16 MP4 once and stream smoothly via FFmpeg RTMP
with zero-lag stream-copy looping and automatic reconnect on drops.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path


def resolve_input_video(video_url: str, work_dir: Path) -> Path:
    raw = work_dir / "source_input.mp4"
    url = video_url.strip()
    if url:
        print(f"[download] Fetching video source...")
        if "drive.google.com" in url:
            import gdown
            out = gdown.download(url, str(raw), quiet=False, fuzzy=True)
            if not out or not Path(out).exists():
                raise SystemExit("ERROR: Google Drive download failed. Make sure link access is 'Anyone with the link'.")
            return Path(out)
        subprocess.run(["curl", "-fL", "--retry", "3", "-o", str(raw), url], check=True)
        return raw

    media_dir = Path("media")
    if media_dir.exists():
        for ext in ("*.mp4", "*.mkv", "*.mov"):
            found = sorted(media_dir.glob(ext))
            if found:
                print(f"[source] Using repo video: {found[0]}")
                return found[0]
    raise SystemExit("ERROR: Provide video_url (Google Drive / direct MP4 link) or upload an MP4 into media/.")


def probe_video(path: Path) -> dict:
    out = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate",
        "-of", "json", str(path),
    ], text=True)
    streams = json.loads(out).get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), {})
    return {"v": v, "a": a}


def prepare_rtmp_ready_mp4(src: Path, out_mp4: Path, layout: str, resolution: str) -> Path:
    info = probe_video(src)
    v, a = info["v"], info["a"]
    w = int(v.get("width", 0) or 0)
    h = int(v.get("height", 0) or 0)
    codec = str(v.get("codec_name", "")).lower()
    acodec = str(a.get("codec_name", "")).lower()
    tw, th = (1080, 1920) if resolution == "1080x1920" else (720, 1280)
    bitrate = "4500k" if tw == 1080 else "3000k"
    bufsize = "9000k" if tw == 1080 else "6000k"

    # Zero-lag fast path: already 9:16 H.264 + AAC -> stream directly without re-encoding
    if layout == "already_vertical_copy" or (w > 0 and h > w and codec == "h264" and acodec == "aac" and w in (720, 1080)):
        print(f"[prep] Input is already vertical H.264/AAC ({w}x{h}) — streaming with ZERO re-encode CPU lag!")
        return src

    if layout == "center_crop_9_16":
        vf = f"scale=-2:{th},crop={tw}:{th},fps=30,format=yuv420p"
    else:
        # Clean Magnates/dark obsidian blurred vertical backdrop + crisp centered video
        vf = (
            f"split=2[bg][fg];"
            f"[bg]scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},gblur=sigma=28,eq=brightness=-0.16[bg2];"
            f"[fg]scale={tw}:-2:force_original_aspect_ratio=decrease[fg2];"
            f"[bg2][fg2]overlay=(W-w)/2:(H-h)/2,fps=30,format=yuv420p"
        )

    print(f"[prep] Converting {w}x{h} -> {tw}x{th} ({layout}) once for zero-lag loop streaming...")
    subprocess.run([
        "ffmpeg", "-y", "-i", str(src),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
        "-b:v", bitrate, "-minrate", bitrate, "-maxrate", bitrate, "-bufsize", bufsize,
        "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
        "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(out_mp4),
    ], check=True)
    return out_mp4


def stream_loop_rtmp(video_mp4: Path, stream_key: str, max_hours: float) -> None:
    max_hours = max(0.05, min(5.85, max_hours))
    total_secs = int(max_hours * 3600)
    rtmp_url = f"rtmp://a.rtmp.youtube.com/live2/{stream_key}"
    start_ts = time.monotonic()

    print(f"[live] Starting zero-lag RTMP stream ({max_hours:.2f} hrs = {total_secs}s max)...")
    while True:
        elapsed = time.monotonic() - start_ts
        remaining = int(total_secs - elapsed)
        if remaining <= 10:
            print("[live] Target stream duration reached cleanly. Stopping stream.")
            break

        cmd = [
            "ffmpeg", "-re", "-stream_loop", "-1",
            "-i", str(video_mp4),
            "-t", str(remaining),
            "-c:v", "copy", "-c:a", "copy",
            "-flvflags", "no_duration_filesize",
            "-f", "flv", rtmp_url,
        ]
        rc = subprocess.run(cmd).returncode
        if time.monotonic() - start_ts >= total_secs - 10:
            break
        print(f"[live] Stream exited (code={rc}); reconnecting in 4s...")
        time.sleep(4)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video-url", default="")
    ap.add_argument("--hours", type=float, default=5.8)
    ap.add_argument("--layout", default="blur_pad_9_16")
    ap.add_argument("--resolution", default="720x1280")
    args = ap.parse_args()

    key = os.environ.get("YOUTUBE_STREAM_KEY", "").strip()
    if not key:
        raise SystemExit("ERROR: YOUTUBE_STREAM_KEY secret missing in Repo Settings -> Secrets -> Actions.")

    wdir = Path("stream_work")
    wdir.mkdir(parents=True, exist_ok=True)
    src = resolve_input_video(args.video_url, wdir)
    ready = prepare_rtmp_ready_mp4(src, wdir / "vertical_ready.mp4", args.layout, args.resolution)
    stream_loop_rtmp(ready, key, args.hours)


if __name__ == "__main__":
    main()
