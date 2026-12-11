"""Download/prepare a vertical 9:16 MP4 once and stream smoothly via FFmpeg RTMP
with zero-lag stream-copy looping and automatic reconnect on drops.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


def _normalize_share_url(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if "dropbox.com" in host:
        qs = dict(parse_qsl(parsed.query, keep_blank_values=True))
        qs["dl"] = "1"
        return urlunparse(parsed._replace(query=urlencode(qs)))
    if "pixeldrain.com" in host and parsed.path.startswith("/u/"):
        fid = parsed.path.split("/u/", 1)[1].strip("/")
        return f"https://pixeldrain.com/api/file/{fid}"
    if "github.com" in host and "/blob/" in parsed.path:
        qs = dict(parse_qsl(parsed.query, keep_blank_values=True))
        qs["raw"] = "1"
        return urlunparse(parsed._replace(query=urlencode(qs)))
    return url


def _verify_playable_video(path: Path, source_label: str) -> None:
    if not path.exists() or path.stat().st_size < 1024:
        raise SystemExit(f"ERROR: Downloaded file is empty or missing ({source_label}).")
    head = path.read_bytes()[:512].lstrip().lower()
    if head.startswith((b"<!doctype", b"<html", b"<head", b"<script", b"<?xml")):
        snippet = path.read_text(errors="ignore")[:4000]
        m = re.search(r"<title>(.*?)</title>", snippet, re.IGNORECASE | re.DOTALL)
        title = re.sub(r"\s+", " ", m.group(1)).strip() if m else "HTML webpage"
        size_mb = path.stat().st_size / (1024 * 1024)
        raise SystemExit(
            f"ERROR: '{source_label}' ne video MP4 nahi balke HTML webpage download kiya "
            f"({size_mb:.2f} MB, title='{title}').\n"
            "FIX: Direct MP4 link, Google Drive ('Anyone with the link'), Dropbox, Pixeldrain, ya GitHub Release link dein."
        )


def resolve_input_video(video_url: str, work_dir: Path) -> Path:
    raw = work_dir / "source_input.mp4"
    url = video_url.strip()
    if url:
        print("[download] Fetching video source...")
        if any(h in url for h in ("drive.google.com", "docs.google.com", "drive.usercontent.google.com")):
            if "/folders/" in url:
                raise SystemExit("ERROR: Yeh Google Drive FOLDER link hai — single MP4 file par Share -> Copy link karein.")
            import inspect
            import gdown
            m = re.search(r"(?:/d/|[?&]id=)([a-zA-Z0-9_-]{15,})", url)
            dl_gdrive = f"https://drive.google.com/uc?id={m.group(1)}" if m else url
            kwargs = {"quiet": False}
            if "fuzzy" in inspect.signature(gdown.download).parameters:
                kwargs["fuzzy"] = True
            out = gdown.download(dl_gdrive, str(raw), **kwargs)
            if not out or not Path(out).exists():
                raise SystemExit("ERROR: Google Drive download failed. Make sure link access is 'Anyone with the link'.")
            _verify_playable_video(Path(out), "Google Drive URL")
            return Path(out)

        if any(h in url for h in ("youtube.com", "youtu.be")):
            res = subprocess.run([
                "yt-dlp", "--no-playlist",
                "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "--merge-output-format", "mp4",
                "-o", str(raw), url,
            ])
            if res.returncode != 0 or not raw.exists():
                raise SystemExit(
                    "ERROR: YouTube link GitHub server par download nahi ho saka (YouTube datacenter IP block karta hai).\n"
                    "FIX: Apne PC par maujood MP4 ko Google Drive ('Anyone with the link') ya GitHub Release par upload kar ke uska link dein."
                )
            _verify_playable_video(raw, "YouTube URL")
            return raw

        dl_url = _normalize_share_url(url)
        if dl_url != url:
            print(f"[download] Normalized share link -> {dl_url}")
        subprocess.run(["curl", "-fL", "--retry", "3", "-A", "Mozilla/5.0", "-o", str(raw), dl_url], check=True)
        _verify_playable_video(raw, dl_url)
        return raw

    media_dir = Path("media")
    if media_dir.exists():
        found = sorted(
            p for ext in ("*.mp4", "*.mkv", "*.mov") for p in media_dir.glob(ext)
        )
        if len(found) == 1:
            print(f"[source] Using repo video: {found[0]}")
            return found[0]
        if len(found) > 1:
            print(f"[source] Merging {len(found)} parts from media/ cleanly (-c copy)...")
            lst = work_dir / "concat_parts.txt"
            lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in found), encoding="utf-8")
            subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(raw)], check=True)
            return raw
    raise SystemExit("ERROR: Provide video_url (Google Drive / direct MP4 / Dropbox / Pixeldrain link) or upload an MP4 into media/.")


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


def _encode_cbr_mp4(src: Path, out_mp4: Path, vf: str, bitrate: str, bufsize: str, has_audio: bool) -> Path:
    cmd = ["ffmpeg", "-y", "-i", str(src)]
    if not has_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000", "-shortest"]
    cmd += [
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
        "-b:v", bitrate, "-minrate", bitrate, "-maxrate", bitrate, "-bufsize", bufsize,
        "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
        "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return out_mp4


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

    # Zero-lag fast path: already 9:16 H.264 + AAC (>=480p) -> stream directly without re-encoding
    if layout == "already_vertical_copy" or (w >= 480 and h > w and codec == "h264" and acodec == "aac" and layout != "center_crop_9_16"):
        print(f"[prep] Input is already vertical H.264/AAC ({w}x{h}) — streaming with ZERO re-encode CPU lag!")
        return src

    if layout == "center_crop_9_16":
        vf = f"scale=-2:{th},crop={tw}:{th},fps=30,format=yuv420p"
    else:
        # Clean dark blurred vertical backdrop + crisp centered video
        vf = (
            f"split=2[bg][fg];"
            f"[bg]scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},gblur=sigma=28,eq=brightness=-0.16[bg2];"
            f"[fg]scale={tw}:-2:force_original_aspect_ratio=decrease[fg2];"
            f"[bg2][fg2]overlay=(W-w)/2:(H-h)/2,fps=30,format=yuv420p"
        )

    print(f"[prep] Converting {w}x{h} -> {tw}x{th} ({layout}) once for zero-lag loop streaming...")
    return _encode_cbr_mp4(src, out_mp4, vf, bitrate, bufsize, bool(acodec))


def prepare_horizontal_ready_mp4(src: Path, out_mp4: Path) -> Path:
    info = probe_video(src)
    v, a = info["v"], info["a"]
    w = int(v.get("width", 0) or 0)
    h = int(v.get("height", 0) or 0)
    codec = str(v.get("codec_name", "")).lower()
    acodec = str(a.get("codec_name", "")).lower()
    if w >= h and w in (1280, 1920) and codec == "h264" and acodec == "aac":
        print(f"[prep-horiz] Source is already horizontal H.264/AAC ({w}x{h}) — direct copy!")
        return src
    print(f"[prep-horiz] Preparing 1280x720 (16:9) horizontal stream once (lightweight 1200k CBR)...")
    vf = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:black,fps=30,format=yuv420p"
    return _encode_cbr_mp4(src, out_mp4, vf, "1200k", "2400k", bool(acodec))


def stream_loop_rtmp(video_mp4: Path, stream_key: str, max_hours: float, label: str = "LIVE", local_mode: bool = False) -> None:
    cap = 24.0 if local_mode else 5.85
    max_hours = max(0.05, min(cap, max_hours))
    total_secs = int(max_hours * 3600)
    rtmp_url = f"rtmp://a.rtmp.youtube.com/live2/{stream_key}"
    start_ts = time.monotonic()

    print(f"[{label}] Starting zero-lag RTMP stream ({max_hours:.2f} hrs = {total_secs}s max)...")
    while True:
        elapsed = time.monotonic() - start_ts
        remaining = int(total_secs - elapsed)
        if remaining <= 10:
            print(f"[{label}] Target stream duration reached cleanly. Stopping stream.")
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
        print(f"[{label}] Stream exited (code={rc}); reconnecting in 4s...")
        time.sleep(4)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video-url", default="")
    ap.add_argument("--local-file", default="")
    ap.add_argument("--hours", type=float, default=5.8)
    ap.add_argument("--layout", default="blur_pad_9_16")
    ap.add_argument("--resolution", default="720x1280")
    args = ap.parse_args()

    key = os.environ.get("YOUTUBE_STREAM_KEY", "").strip()
    if not key:
        raise SystemExit("ERROR: YOUTUBE_STREAM_KEY missing.")
    horiz_key = os.environ.get("YOUTUBE_HORIZONTAL_KEY", "").strip()

    wdir = Path("stream_work")
    wdir.mkdir(parents=True, exist_ok=True)
    local_mode = bool(args.local_file.strip())
    if local_mode:
        src = Path(args.local_file.strip())
        if not src.exists():
            raise SystemExit(f"ERROR: Local file not found: {src}")
    else:
        src = resolve_input_video(args.video_url, wdir)
    ready_vert = prepare_rtmp_ready_mp4(src, wdir / "vertical_ready.mp4", args.layout, args.resolution)

    if horiz_key and horiz_key != key:
        ready_horiz = prepare_horizontal_ready_mp4(src, wdir / "horizontal_ready.mp4")
        t_h = threading.Thread(target=stream_loop_rtmp, args=(ready_horiz, horiz_key, args.hours, "HORIZ", local_mode), daemon=False)
        t_v = threading.Thread(target=stream_loop_rtmp, args=(ready_vert, key, args.hours, "VERT", local_mode), daemon=False)
        t_h.start()
        time.sleep(3)
        t_v.start()
        t_h.join()
        t_v.join()
    else:
        stream_loop_rtmp(ready_vert, key, args.hours, "LIVE", local_mode)


if __name__ == "__main__":
    main()
