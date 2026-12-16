#!/usr/bin/env python3
import argparse
import datetime
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
import yt_dlp
from yt_dlp.utils import DownloadError


BASE_DIR = Path(__file__).resolve().parent
LOG_FILE = BASE_DIR / "logs" / "download.log"
ARCHIVE_FILE = BASE_DIR / "logs" / "archive.txt"
CONFIG_FILE = BASE_DIR / "config.json"


def load_default_out_dir() -> Path:
    """Read custom default download folder from config.json, or fall back to ./downloads."""
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            saved = data.get("default_out_dir", "").strip()
            if saved:
                return Path(os.path.expanduser(saved)).resolve()
        except (OSError, json.JSONDecodeError):
            pass
    return (BASE_DIR / "downloads").resolve()


def save_default_out_dir(custom_dir: str) -> Path:
    """Persist a user-chosen default download folder into config.json."""
    target = Path(os.path.expanduser(custom_dir.strip())).resolve()
    target.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps({"default_out_dir": str(target)}, indent=2),
        encoding="utf-8",
    )
    return target


def make_clickable_path(path: Path, label: str | None = None) -> str:
    """Wrap a local Path in an OSC 8 file:// hyperlink."""
    resolved = path.resolve()
    display_text = label if label is not None else str(resolved)
    if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return display_text
    uri = resolved.as_uri()
    return f"\033]8;;{uri}\033\\{display_text}\033]8;;\033\\"


def write_log(level: str, message: str) -> None:
    """Append a timestamped UTF-8 entry to logs/download.log."""
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(LOG_FILE, "a", encoding="utf-8", errors="replace") as f:
            f.write(f"[{timestamp}] [{level}] {message}\n")
    except OSError as exc:
        print(f"  [WARN   ] Could not write to log file: {exc}")


def print_status(tag: str, message: str) -> None:
    """Print an aligned status line to the terminal and record it in the log."""
    write_log(tag, message)
    try:
        print(f"  [{tag:<7}] {message}")
    except UnicodeEncodeError:
        safe_msg = message.encode("ascii", errors="replace").decode("ascii")
        print(f"  [{tag:<7}] {safe_msg}")


def format_size(num_bytes: int) -> str:
    """Convert raw bytes into a human-readable KB/MB string."""
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def sanitize_filename(name: str) -> str:
    """Strip Windows-illegal characters from track/artist filenames."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip()
    return cleaned or "untitled"


def detect_platform(url: str) -> str | None:
    """Return 'instagram', 'spotify', or None if unsupported."""
    clean = url.strip()
    ig_pattern = r"^https?://(www\.)?instagram\.com/(reel|reels|p|tv)/[A-Za-z0-9_-]+/?(?:\?.*)?$"
    sp_pattern = r"^https?://open\.spotify\.com/(intl-[a-z]{2}/)?track/[A-Za-z0-9]+/?(?:\?.*)?$"
    if re.match(ig_pattern, clean, re.IGNORECASE):
        return "instagram"
    if re.match(sp_pattern, clean, re.IGNORECASE):
        return "spotify"
    return None


def download_progress_hook(status: dict) -> None:
    """Render a single-line live download progress bar."""
    state = status.get("status")
    if state == "downloading":
        percent = status.get("_percent_str", "  0.0%").strip()
        speed = status.get("_speed_str", "N/A").strip()
        eta = status.get("_eta_str", "--:--").strip()
        line = f"\r  [FETCH  ] Downloading stream... {percent} | Speed: {speed} | ETA: {eta}   "
        try:
            sys.stdout.write(line)
        except UnicodeEncodeError:
            sys.stdout.write(line.encode("ascii", errors="replace").decode("ascii"))
        sys.stdout.flush()
    elif state == "finished":
        sys.stdout.write("\r" + " " * 80 + "\r")
        sys.stdout.flush()
        print_status("FETCH", "Stream download complete. Finalizing...")


# ---------------------------------------------------------------------------
# INSTAGRAM PIPELINE
# ---------------------------------------------------------------------------

def download_instagram_video(url: str, video_dir: Path, browser: str | None = None, force: bool = False) -> Path:
    """Download the Instagram Reel/post video as MP4."""
    video_dir.mkdir(parents=True, exist_ok=True)
    output_template = str(video_dir / "%(uploader)s_%(id)s.%(ext)s")

    ydl_opts = {
        "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
        "merge_output_format": "mp4",
        "outtmpl": output_template,
        "sleep_requests": 2,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": [download_progress_hook],
        "encoding": "utf-8",
    }

    if not force:
        ydl_opts["download_archive"] = str(ARCHIVE_FILE)
    if browser:
        ydl_opts["cookiesfrombrowser"] = (browser,)

    print_status("INFO", "Connecting to Instagram and inspecting media metadata...")

    info = None
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info is None:
                raise RuntimeError(
                    "Instagram returned no media info. The post may be private/restricted—try --browser chrome."
                )

            title = (info.get("title") or "Untitled").strip().splitlines()[0][:55]
            uploader = info.get("uploader") or "unknown"
            filepath = Path(ydl.prepare_filename(info)).with_suffix(".mp4")
            print_status("FOUND", f"Creator: @{uploader} | Title: \"{title}\"")
    except DownloadError as exc:
        raise RuntimeError(
            f"Download error: {exc}. Try --browser chrome if login is required, "
            "or update yt-dlp with 'pip install -U yt-dlp'."
        ) from exc

    if not filepath.exists():
        matches = list(video_dir.glob(f"*_{info.get('id', '')}.*")) if info else []
        if matches:
            filepath = matches[0]
        else:
            raise FileNotFoundError(
                f"Expected MP4 not found at '{filepath}'. If already archived, pass --force to re-download."
            )

    if filepath.stat().st_size == 0:
        filepath.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded file '{filepath.name}' is empty (0 bytes) and was removed.")

    size_str = format_size(filepath.stat().st_size)
    print_status("SAVED", f"MP4 ready -> {filepath.name} ({size_str})")
    return filepath


def convert_to_wav(source_path: Path, output_wav_path: Path) -> Path:
    """Convert any audio/video file to 16-bit PCM stereo WAV (44.1 kHz) via FFmpeg."""
    if not source_path.exists():
        raise FileNotFoundError(f"Source file missing for WAV conversion: '{source_path}'")

    output_wav_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg",
        "-y",
        "-i", str(source_path),
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "44100",
        "-ac", "2",
        str(output_wav_path),
    ]

    print_status("CONVERT", "Encoding 16-bit WAV (44.1 kHz)...")

    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("FFmpeg not found. Verify FFmpeg is installed and available in PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        output_wav_path.unlink(missing_ok=True)
        raise RuntimeError("FFmpeg timed out while converting audio to WAV.") from exc

    if result.returncode != 0 or not output_wav_path.exists() or output_wav_path.stat().st_size == 0:
        output_wav_path.unlink(missing_ok=True)
        write_log("FFMPEG_STDERR", result.stderr or "(empty stderr)")
        raise RuntimeError("FFmpeg conversion failed. Check logs/download.log for details.")

    size_str = format_size(output_wav_path.stat().st_size)
    print_status("SAVED", f"WAV ready -> {output_wav_path.name} ({size_str})")
    return output_wav_path


# ---------------------------------------------------------------------------
# SPOTIFY PIPELINE (MP3 with Embedded Album Cover)
# ---------------------------------------------------------------------------

def fetch_spotify_metadata(spotify_url: str) -> dict:
    """Extract track title, artist, and album cover URL from Spotify without API keys."""
    clean_url = spotify_url.split("?")[0]
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    title = ""
    artist = ""
    cover_url = ""

    oembed_api = f"https://open.spotify.com/oembed?url={urllib.parse.quote(clean_url, safe='')}"
    try:
        req = urllib.request.Request(oembed_api, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            title = html.unescape(data.get("title", "")).strip()
            cover_url = data.get("thumbnail_url", "").strip()
    except Exception as exc:
        write_log("WARN", f"Spotify oEmbed lookup issue: {exc}")

    try:
        req = urllib.request.Request(clean_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            page = resp.read().decode("utf-8", errors="replace")

        og_title = re.search(r'<meta property="og:title" content="([^"]+)"', page)
        og_desc = re.search(r'<meta property="og:description" content="([^"]+)"', page)
        og_image = re.search(r'<meta property="og:image" content="([^"]+)"', page)

        if og_title and not title:
            title = html.unescape(og_title.group(1)).strip()
        if og_image:
            cover_url = html.unescape(og_image.group(1)).strip()
        if og_desc:
            desc = html.unescape(og_desc.group(1)).strip()
            parts = [p.strip() for p in desc.split("·") if p.strip()]
            if parts:
                first = re.sub(r"^Listen to .+ on Spotify\.\s*", "", parts[0]).strip()
                if first and first.lower() != title.lower():
                    artist = first
    except Exception as exc:
        write_log("WARN", f"Spotify page metadata lookup issue: {exc}")

    if not title:
        raise RuntimeError("Could not read track metadata from Spotify link. Verify the URL is a public track.")

    return {
        "title": title,
        "artist": artist,
        "cover_url": cover_url,
    }


def encode_mp3_with_cover(
    source_audio: Path,
    output_mp3: Path,
    cover_path: Path | None = None,
    title: str = "",
    artist: str = "",
) -> Path:
    """Encode audio to 320 kbps MP3 and embed album art + basic ID3 tags directly in the file."""
    output_mp3.parent.mkdir(parents=True, exist_ok=True)
    has_cover = bool(cover_path and cover_path.exists() and cover_path.stat().st_size > 0)

    cmd = ["ffmpeg", "-y", "-i", str(source_audio)]
    if has_cover:
        cmd.extend(["-i", str(cover_path)])

    cmd.extend(["-map", "0:a"])
    if has_cover:
        cmd.extend([
            "-map", "1:v",
            "-c:v", "mjpeg",
            "-disposition:v:0", "attached_pic",
            "-metadata:s:v", "title=Album cover",
            "-metadata:s:v", "comment=Cover (front)",
        ])

    cmd.extend(["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"])

    if title:
        cmd.extend(["-metadata", f"title={title}"])
    if artist:
        cmd.extend(["-metadata", f"artist={artist}"])

    cmd.append(str(output_mp3))

    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("FFmpeg not found. Verify FFmpeg is installed and available in PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        output_mp3.unlink(missing_ok=True)
        raise RuntimeError("FFmpeg timed out while encoding MP3.") from exc

    if result.returncode != 0 or not output_mp3.exists() or output_mp3.stat().st_size == 0:
        output_mp3.unlink(missing_ok=True)
        write_log("FFMPEG_STDERR", result.stderr or "(empty stderr)")
        raise RuntimeError("FFmpeg MP3 encoding failed. Check logs/download.log for details.")

    return output_mp3


def download_spotify_track(spotify_url: str, spotify_dir: Path) -> Path:
    """Download Spotify song as an MP3 with embedded album cover (no separate image kept)."""
    spotify_dir.mkdir(parents=True, exist_ok=True)

    print_status("INFO", "Fetching Spotify track info and album art...")
    meta = fetch_spotify_metadata(spotify_url)
    title = meta["title"]
    artist = meta["artist"]
    cover_url = meta["cover_url"]

    display_name = f"{artist} - {title}" if artist else title
    safe_base = sanitize_filename(display_name)
    print_status("FOUND", f"Track: \"{display_name}\"")

    temp_cover = spotify_dir / f".tmp_{safe_base}_cover.jpg"
    cover_ready: Path | None = None
    if cover_url:
        try:
            req = urllib.request.Request(
                cover_url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                temp_cover.write_bytes(resp.read())
            if temp_cover.exists() and temp_cover.stat().st_size > 0:
                cover_ready = temp_cover
        except Exception as exc:
            write_log("WARN", f"Could not fetch cover art for embedding: {exc}")

    search_query = f"ytsearch1:{display_name} audio"
    temp_template = str(spotify_dir / f".tmp_{safe_base}.%(ext)s")

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": temp_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": [download_progress_hook],
        "encoding": "utf-8",
    }

    print_status("INFO", f"Searching audio stream for \"{display_name}\"...")
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(search_query, download=True)
            entries = info.get("entries") if info else None
            if not entries:
                raise RuntimeError(f"No matching audio stream found for '{display_name}'.")
            entry = entries[0]
            temp_audio = Path(ydl.prepare_filename(entry))
    except DownloadError as exc:
        temp_cover.unlink(missing_ok=True)
        raise RuntimeError(f"Audio search/download failed: {exc}") from exc

    if not temp_audio.exists():
        matches = list(spotify_dir.glob(f".tmp_{safe_base}.*"))
        matches = [m for m in matches if not m.name.endswith("_cover.jpg")]
        if matches:
            temp_audio = matches[0]
        else:
            temp_cover.unlink(missing_ok=True)
            raise FileNotFoundError("Temporary audio stream was not created.")

    final_mp3 = spotify_dir / f"{safe_base}.mp3"
    print_status("CONVERT", "Encoding 320 kbps MP3 and embedding album cover...")
    try:
        encode_mp3_with_cover(
            source_audio=temp_audio,
            output_mp3=final_mp3,
            cover_path=cover_ready,
            title=title,
            artist=artist,
        )
    finally:
        temp_audio.unlink(missing_ok=True)
        temp_cover.unlink(missing_ok=True)

    size_str = format_size(final_mp3.stat().st_size)
    print_status("SAVED", f"MP3 ready -> {final_mp3.name} ({size_str})")
    return final_mp3


# ---------------------------------------------------------------------------
# MAIN CLI ENTRYPOINT
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="ReelzFetch Media Engine (Instagram + Spotify)")
    parser.add_argument("url", nargs="?", help="Instagram Reel or Spotify Track URL")
    parser.add_argument("--mode", choices=["video", "audio", "both"], default="video")
    parser.add_argument("--out-dir", help="One-time custom base output directory")
    parser.add_argument("--set-dir", help="Save a new permanent default download directory")
    parser.add_argument("--browser", help="Browser name for Instagram cookies (chrome, firefox, edge)")
    parser.add_argument("--force", action="store_true", help="Re-download even if in archive.txt")
    args = parser.parse_args()

    if args.set_dir:
        try:
            saved_dir = save_default_out_dir(args.set_dir)
            print("============================================================")
            print("  Default download folder updated!")
            print(f"  -> Location : {make_clickable_path(saved_dir)}")
            print("============================================================")
            if not args.url:
                return 0
        except OSError as exc:
            print_status("FAILED", f"Could not save custom directory '{args.set_dir}': {exc}")
            return 1

    if not args.url:
        print_status("ERROR", "Missing Instagram or Spotify URL.")
        return 1

    platform = detect_platform(args.url)
    base_out = Path(os.path.expanduser(args.out_dir)).resolve() if args.out_dir else load_default_out_dir()

    print("------------------------------------------------------------")
    print(f"  Target URL : {args.url}")
    print(f"  Platform   : {(platform or 'UNKNOWN').upper()}")
    if platform == "instagram":
        print(f"  Mode       : {args.mode.upper()}")
    elif platform == "spotify":
        print("  Mode       : MP3 (WITH EMBEDDED COVER)")
    print(f"  Save Folder: {make_clickable_path(base_out)}  (Ctrl+Click to open)")
    if args.browser and platform == "instagram":
        print(f"  Cookies    : {args.browser}")
    print("------------------------------------------------------------\n")

    if not platform:
        print_status(
            "ERROR",
            "Unsupported URL. Paste an Instagram Reel/Post link or a Spotify Track link.",
        )
        return 1

    try:
        saved_files: list[tuple[str, Path]] = []

        if platform == "instagram":
            total_steps = 2 if args.mode == "video" else 3
            video_dir = base_out / "videos"
            audio_dir = base_out / "audio"

            print(f"[Step 1/{total_steps}] Validating URL")
            print_status("OK", "Instagram link detected.\n")

            print(f"[Step 2/{total_steps}] Fetching Video Stream")
            mp4_path = download_instagram_video(args.url, video_dir, browser=args.browser, force=args.force)
            print("")

            if args.mode in ("video", "both"):
                saved_files.append(("MP4 Video", mp4_path))

            if args.mode in ("audio", "both"):
                print(f"[Step 3/{total_steps}] Converting Audio to WAV")
                wav_path = convert_to_wav(mp4_path, audio_dir / f"{mp4_path.stem}.wav")
                saved_files.append(("WAV Audio", wav_path))

                if args.mode == "audio" and mp4_path.exists():
                    try:
                        mp4_path.unlink()
                        print_status("CLEANUP", f"Removed temporary MP4 ({mp4_path.name})")
                    except OSError as exc:
                        print_status("WARN", f"Could not remove temporary MP4 '{mp4_path.name}': {exc}")
                print("")

        elif platform == "spotify":
            spotify_dir = base_out / "spotify"

            print("[Step 1/2] Validating URL")
            print_status("OK", "Spotify track link detected.\n")

            print("[Step 2/2] Fetching Track & Encoding MP3 with Cover")
            mp3_path = download_spotify_track(args.url, spotify_dir)
            saved_files.append(("MP3 Track", mp3_path))
            print("")

        print("============================================================")
        print("  DONE! All tasks completed successfully.")
        for label, path in saved_files:
            print(f"  -> {label:<10}: {make_clickable_path(path)}")
            print(f"     Folder    : {make_clickable_path(path.parent)}")
        print("  (Tip: Ctrl+Click any path above to open it directly)")
        print("============================================================")
        return 0

    except KeyboardInterrupt:
        print("\n============================================================")
        print_status("CANCELLED", "Operation interrupted by user (Ctrl+C).")
        print("============================================================")
        return 130

    except Exception as exc:
        print("")
        print("============================================================")
        print_status("FAILED", str(exc))
        print(f"  -> Full log : {make_clickable_path(LOG_FILE)}")
        print("============================================================")
        return 1


if __name__ == "__main__":
    sys.exit(main())