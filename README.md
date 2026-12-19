# Hrvatko MP3 Downloader

A Windows desktop app that wraps [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [FFmpeg](https://ffmpeg.org/) to download YouTube songs and playlists in the highest available audio quality.

Paste one or more URLs, expand playlists into individual tracks, and download with automatic quality fallbacks so a single 403 or format error does not stop the rest of the queue.

## Features

- Three main modes: Music / Glazba, Video, and Video from anywhere / Video s bilo koje stranice
- Multi-line URL box, a permanent Singles / Pojedinačno tab, and a separate tab for each playlist
- Parallel playlist and single-song queues, with a global concurrent-download limit
- YouTube sign-in through a dedicated Edge or Chrome profile. The desktop app exports cookies through the browser DevTools protocol into `cookies.txt`, because Windows Chrome and Edge lock and encrypt their cookie database. The web app uses a per-visitor `cookies.txt` upload instead of a server-side browser.
- Queue tabs show `remaining/total (failed)`, and playlist tabs close from a hover `×`
- Remove a track with the row `×`, or on the desktop with Delete, right-click, or Remove Selected. Removing a download cancels that track and frees its slot
- Check for Updates against the GitHub release on the desktop app, with one-click in-place updates for the installed and portable Windows builds
- Queue summary shows estimated playlist size, then exact sizes as files finish
- Clear failed removes only failed rows; queue tables sort by Title, Progress, and Status
- Donate / Support shows copyable IBAN payment details and the contact email
- English and Croatian UI, with instructions inside Settings
- Playlist expansion (`--flat-playlist --dump-json`) so every song is listed separately
- Output formats: **MP3 (320 kbps / best VBR)** (default), original best audio (M4A/Opus), and FLAC
- Video Quality selector for MP4 downloads: Best available, 2160p, 1440p, 1080p, 720p, 480p, and 360p
- Video from anywhere scans a video URL or webpage, then queues one video or opens a picker when several are found
- Quality fallback chain (up to 3 attempts per song):
  1. `bestaudio/best`
  2. `bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best` with `--extractor-args "youtube:player_client=default,web,android"`
  3. A further client/format fallback if the second attempt fails
- Optional browser cookies (`--cookies-from-browser`) for Chrome, Edge, or Firefox
- Configurable delay between tracks and 1–4 concurrent downloads (default 2)
- Download archive (`downloaded.txt`) so re-running a playlist skips finished songs
- Metadata and thumbnail embedding, without failing the track if the thumbnail cannot be embedded
- Playlist tracks saved in a subfolder named after the playlist as `001 - Title.ext`
- Dark live status table, overall progress, pause/stop, retry failed, and a live yt-dlp log that stays hidden until you open it
- Startup check for yt-dlp and ffmpeg, with optional paths in Settings

## Requirements

- Windows 10/11 (the app also runs on Linux/macOS for development)
- Python 3.10 or newer
- On a fresh Windows PC, the desktop app downloads `yt-dlp` and FFmpeg automatically on first launch
- Optional: [yt-dlp](https://github.com/yt-dlp/yt-dlp/releases) on PATH, or `yt-dlp.exe` selected in Settings
- Optional: [FFmpeg](https://ffmpeg.org/download.html) on PATH, or `ffmpeg.exe` selected in Settings

## Web app

A browser version lives in `web/`. It uses the same yt-dlp and ffmpeg tools, shows the live queue, and lets you download finished files from the page.

```bat
cd web
npm install
npm run dev
```

Admin donation settings, the per-session download limit, live stats, and download history are edited at `/admin`. Copy `web/.env.example` to `web/.env.local` and set `HRVATKO_ADMIN_USER`, `HRVATKO_ADMIN_PASSWORD`, and `HRVATKO_ADMIN_SECRET`. Persistent runtime data is stored in `HRVATKO_DATA_DIR`, which defaults to `web/.data` and is not committed. If those variables are unset, admin login stays disabled.

## Run from source

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Or double-click `run.bat` after installing the requirements.

On first launch the Windows app looks for `yt-dlp` and `ffmpeg`. If either is missing, it downloads portable copies into `%LOCALAPPDATA%\HrvatkoDownloader\bin` with no extra clicks and no admin prompt. If that download fails, it tries a silent WinGet install. You can also use **Install / Repair Tools** or browse to the `.exe` files in Settings.

The last output folder and other options are stored in:

- Windows: `%APPDATA%\HrvatkoMP3Downloader\config.json`
- Linux: `~/.config/hrvatko-mp3-downloader/config.json`

## How to use

1. Choose an output folder.
2. Paste song or playlist URLs, one per line, and click **Add to Queue**.
3. Pick MP3, original audio, or FLAC. If YouTube asks you to sign in or returns 403, open **Settings → YouTube Account** and sign in.
4. Click **Start** on a tab. Several tabs can download at once, up to the global limit in Settings.
5. Tab colors: pulsing cyan means downloading, red means stopped or failed, green means every track finished.
6. Use **Pause**, **Stop**, **Retry Failed**, **Clear Completed**, and **Open Output Folder** on that tab. Open the live log if a track fails. Switch the UI to **Hrvatski** in Settings.

Keep concurrency at 1–2 and leave the default 2.5 second delay for large playlists.

## Download the Windows app

The newest automated builds are always available here:

- Installer (per-user, no admin prompt): https://github.com/ZeljkoVidakovic/hrvatko-audio/releases/download/latest/HrvatkoMP3Downloader-Setup.exe
- Portable executable: https://github.com/ZeljkoVidakovic/hrvatko-audio/releases/download/latest/HrvatkoMP3Downloader.exe

Versioned builds are published from `v*` tags on the [Releases](https://github.com/ZeljkoVidakovic/hrvatko-audio/releases) page. The installer writes to `%LOCALAPPDATA%\HrvatkoDownloader` and keeps `%LOCALAPPDATA%\HrvatkoDownloader\bin` (`yt-dlp` and FFmpeg) across upgrades.

yt-dlp and FFmpeg are **not** bundled. Keep `yt-dlp.exe` and `ffmpeg.exe` on PATH, put them next to `HrvatkoMP3Downloader.exe`, or point Settings at those files after launching the packaged app.

## Package a standalone .exe with PyInstaller

From the project folder, with the virtual environment active:

```bat
pip install pyinstaller
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

That runs:

```bat
pyinstaller --noconfirm --clean build_windows.spec
```

The executable is written to `dist\HrvatkoMP3Downloader.exe`. Compile `installer\hrvatko.iss` with Inno Setup 6 to produce `dist\HrvatkoMP3Downloader-Setup.exe`.

GitHub Actions builds both Windows files on every push to `main`, on `v*` tags, and on manual workflow runs.

## Project layout

```
main.py                 Launch the app
hrvatko/app.py          Qt application bootstrap
hrvatko/config.py       Local config (last folder, format, paths)
hrvatko/binaries.py     Find yt-dlp and ffmpeg
hrvatko/ytdlp.py        Commands, playlist expansion, progress parsing
hrvatko/workers.py      QThread expand/download/update workers
hrvatko/ui/             Main window, settings, dark theme
```

## Notes

Use this tool only for content you have the right to download. Respect YouTube’s terms and copyright law.
