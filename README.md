# ReelzFetch

**ReelzFetch** is a lightweight, terminal-based CLI utility for downloading Instagram Reels and posts (as MP4 videos or 16-bit WAV audio) and downloading Spotify tracks as MP3 files with embedded album cover art.

Built with **Bash**, **Python**, **yt-dlp**, and **FFmpeg**, it runs straight from your terminal with automatic link detection, interactive prompts, clickable output links, and duplicate tracking—no bulky GUI or web server required.

---

## Key Features

- **Automatic Link Detection:** Paste an Instagram Reel/post URL or a Spotify track URL—`reelzfetch` automatically detects the platform and adjusts the workflow.
- **Flexible Instagram Modes:** Download Reels as MP4 video (`--video`), extract 16-bit PCM stereo WAV audio (`--audio`), or save both (`--both`).
- **Spotify MP3 + Embedded Cover Art:** Downloads Spotify tracks as 320 kbps MP3s with album cover art and basic tags embedded directly into the audio file—no separate image files or WAV conversion for Spotify tracks.
- **Interactive & Flag Modes:** Run `reelzfetch` with no arguments for step-by-step interactive prompts, or pass flags directly for fast one-line commands.
- **Custom & Persistent Save Folders:** Save files to a one-off folder with `--out` or set a permanent default directory with `--set-dir` (saved in `config.json`).
- **Clickable Terminal Paths:** Outputs `OSC 8` `file:///` links so you can `Ctrl + Click` saved files and folders directly in Windows Terminal, VS Code, or Git Bash.
- **Duplicate Prevention & Logging:** Tracks previously downloaded Reel IDs in `logs/archive.txt` (override anytime with `--force`) and writes timestamped UTF-8 logs to `logs/download.log`.
- **Cross-Platform Terminal Support:** Works on Windows (CMD, PowerShell, Git Bash), macOS, and Linux, automatically selecting a Python environment with `yt-dlp` installed.

---

## Project Structure

```text
reel-downloader/
├── reelzfetch.sh          # Main Bash CLI entrypoint & interactive menu
├── reelzfetch.bat         # Windows CMD / PowerShell launcher
├── downloader.py          # Python media engine (Instagram + Spotify + FFmpeg)
├── requirements.txt       # Python package dependencies
├── .gitignore             # Ignores downloads/, logs/, config.json, cookies
├── README.md              # Setup, usage, and CLI reference
├── downloads/             # Default output directory (auto-created)
│   ├── videos/            # Saved Instagram .mp4 files
│   ├── audio/             # Extracted Instagram .wav files
│   └── spotify/           # Saved Spotify .mp3 files with embedded cover art
└── logs/                  # Execution logs & download archive (auto-created)
    ├── download.log
    └── archive.txt
```

---

## Tech Stack

| Tool | Role |
| :--- | :--- |
| **Bash** | CLI argument parsing, ASCII banner, platform routing, and interactive prompts |
| **Python 3** | URL/platform detection, Spotify metadata lookup, progress rendering, and error handling |
| **yt-dlp** | Instagram media extraction and audio stream retrieval |
| **FFmpeg** | 44.1 kHz 16-bit stereo WAV conversion and 320 kbps MP3 encoding with embedded cover art |

---

## Setup & Usage

### Prerequisites
1. **Python 3.10+** (in `PATH`, with `yt-dlp` installed via `pip install -r requirements.txt`)
2. **FFmpeg** (installed and available in `PATH`)
3. **Git Bash** (on Windows, used by `reelzfetch.bat` to execute `reelzfetch.sh`)

### Enable `reelzfetch` Globally
- **Windows (CMD / PowerShell):** Add your project folder path (e.g., `D:\path\to\reel-downloader`) to your **User `PATH`** environment variable, then reopen your terminal.
- **macOS / Linux / Git Bash:**
  ```bash
  chmod +x reelzfetch.sh
  echo 'alias reelzfetch="/full/path/to/reel-downloader/reelzfetch.sh"' >> ~/.bashrc
  source ~/.bashrc
  ```

### Common Commands
- **Interactive mode:**
  ```bash
  reelzfetch
  ```
- **Instagram Reel (MP4 video, WAV audio, or both):**
  ```bash
  reelzfetch "[https://www.instagram.com/reel/YOUR_REEL_ID/](https://www.instagram.com/reel/YOUR_REEL_ID/)" --audio
  reelzfetch "[https://www.instagram.com/reel/YOUR_REEL_ID/](https://www.instagram.com/reel/YOUR_REEL_ID/)" --both
  ```
- **Spotify track (MP3 with embedded album cover):**
  ```bash
  reelzfetch "[https://open.spotify.com/track/YOUR_TRACK_ID](https://open.spotify.com/track/YOUR_TRACK_ID)"
  ```
- **Set a permanent default save folder or use a one-off folder:**
  ```bash
  reelzfetch --set-dir "D:\Downloads\ReelzFetch"
  reelzfetch "[https://open.spotify.com/track/YOUR_TRACK_ID](https://open.spotify.com/track/YOUR_TRACK_ID)" --out "D:\Music"
  ```

### Troubleshooting
- **Instagram login / empty response:** Some posts require browser cookies (`--browser chrome` / `edge` / `firefox`) or updating `yt-dlp` (`pip install -U yt-dlp`).
- **ModuleNotFoundError for `yt_dlp`:** Make sure the Python interpreter in your `PATH` has `yt-dlp` installed (`pip install -r requirements.txt`).

---

## Disclaimer

This tool is intended for personal and educational use. Only download content that you own or have explicit permission from the creator to save, and always respect the Terms of Service of Instagram and Spotify as well as applicable copyright laws.
