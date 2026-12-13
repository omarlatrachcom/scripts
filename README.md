# macOS GUI Scripts

This repository contains standalone Python/Tkinter GUI tools for common local
macOS workflows: prompt management, YouTube downloads, subtitle translation, and
video/subtitle splitting.

The scripts are designed to run directly with Python 3, and they can also be
wrapped as clickable macOS apps using Automator.

## General Setup

Install Python 3 with Tkinter. With Homebrew, this is usually:

```bash
brew install python python-tk
```

Some tools need extra command line utilities:

```bash
brew install ffmpeg
```

For the YouTube downloader, install or update the Python packages used by
`yt-dlp`:

```bash
python3 -m pip install -U pip 'yt-dlp[default,curl-cffi]' yt-dlp-ejs
```

If you run these from Automator, remember that Automator does not always inherit
your normal terminal PATH. The launcher examples below add common Homebrew paths.

## Scripts

### `book_utils.py`

Book Utils provides local OCR and document conversion tools, including JPG or
PDF to token-safe TXT chunks. Its `o200k_base` tokenizer vocabulary is bundled
under `book_utils_assets/`, so token counting works offline even when
`tiktoken`'s temporary cache has been cleared. Keep that asset folder beside
`book_utils.py` when moving the script.

### `prompt_manager_gui_mac_fixed.py`

Prompt Manager is a local GUI for organizing reusable prompts by project.

What it does:

- Stores projects and prompts in `prompt_manager_store.json` beside the script.
  The store and its backups are excluded from Git.
- Lets you create, edit, delete, and organize prompts.
- Lets you compose a final prompt with subject/input text.
- Supports different separator styles, including Markdown rules, headings, and
  XML-style tags.
- Includes an attachment hint mode for cases where the real source material is
  attached separately in another app.

Run it from Terminal:

```bash
python3 prompt_manager_gui_mac_fixed.py
```

Use it when you want a small local prompt library instead of repeatedly copying
prompt text from notes.

### `smart_ytdlp_downloader_gui_mac_fixed.py`

Smart YouTube Downloader is a high-contrast GUI wrapper around `yt-dlp`.

What it does:

- Downloads a single YouTube video or a playlist at up to 4K resolution when
  available, with automatic fallback to the best lower quality.
- Supports video downloads and audio-only MP3 downloads while preferring the
  video's original audio track over YouTube dubs.
- Supports SRT-only subtitle downloads in French (`fr`), English (`en`), Spanish
  (`es`), Arabic (`ar`), or the video's original language. Arabic falls back to
  the video's original captions when no Arabic SRT is available. Other concrete
  languages use manual subtitles first, then matching source captions.
- Creates media, subtitle, and resumable `.part` files with portable-safe names
  from the start, while preserving readable non-Latin scripts.
- Supports playlist start/end ranges.
- Offers a per-plan-item reverse-order checkbox for playlists; it is off by
  default, unavailable for single-video rows, and renumbers the reversed list
  from `01` in its new order.
- Can use browser cookies from Firefox, Chrome, Chromium, Brave, Edge, or Safari.
- Saves GUI state in:
  `~/Library/Application Support/SmartYTDownloader/gui_state.json`
- Checks for `ffmpeg` so media can be merged or converted.
- Cleans common temporary/residue files left behind by interrupted `yt-dlp` runs.
- Tries to auto-update `yt-dlp` and `yt-dlp-ejs` periodically before launching.

Run it from Terminal:

```bash
python3 smart_ytdlp_downloader_gui_mac_fixed.py
```

Recommended setup:

```bash
python3 -m pip install -U 'yt-dlp[default,curl-cffi]' yt-dlp-ejs
brew install ffmpeg
```

Optional but useful for modern YouTube extraction:

```bash
brew install node
```

Use it when you want a GUI for repeatable YouTube/playlist downloads without
typing long `yt-dlp` commands.

### `youtube_channel_views_browser.py`

YouTube Channel Views Browser builds local HTML reports from themed channel
groups listed in `youtube_channel_views_config.json`.

What it does:

- Reads `min_views` and the selected theme from the JSON config file.
- Lets you add themes, then enable or disable individual channels per theme
  from the GUI before fetching.
- Fetches each channel's videos in exact view-count order through the official
  YouTube Data API.
- Scans channel upload inventories in efficient 50-video API batches, filters
  by `min_views`, and sorts matching videos locally by view count.
- Produces a popular-only report; the former Recent Videos threshold and
  section are no longer used.
- Optionally limits fetches by max videos per channel and published-date range.
- Sorts matching videos by view count, highest first.
- Writes the selected theme's report HTML and opens it in the browser.
- Creates a timestamped key-events fetch log under `logs/` for each fetch.
- Clicking a video's thumbnail or title opens it in a new browser tab and saves
  it automatically. The separate `Save` button saves without opening the video.
  Saved-video records are stored in the selected theme's saved-video JSON file, and future reports
  filter against all `youtube_channel_views*saved_videos.json` stores beside the
  config file.
- Auto-installs `yt-dlp` and `yt-dlp-ejs` on first run if they are missing.
  Dependencies are kept in a private environment at
  `~/Library/Application Support/YouTubeChannelViewsBrowser/venv`.
- Opens as a GUI by default. Fetching starts only when you click
  `Fetch Videos`.

The first fetch requires a YouTube Data API key. Paste it into the masked
`YouTube API key` field and click `Save Key`. The key is stored outside this
repository with user-only permissions at:
`youtube_data_api_key.txt` beside the script. This file is excluded by
`.gitignore`.

Open the GUI from Terminal:

```bash
python3 youtube_channel_views_browser.py
```

Or double-click `YouTube Channel Views Browser.command` from Finder.
Use the Theme dropdown to switch between themed channel groups. Each theme has
its own channel list, report file, and hidden-video file. In the Channels table,
select one or more rows and use `Enable`, `Disable`, or `Toggle`. Disabled
channels stay in the config but are skipped during fetching.
Use `Max/channel` for a quick partial scan. Use `Published after` and
`Published before` to restrict results to an inclusive published-date range in
`YYYY-MM-DD` format.
Click `Preview Channels` to get a brief summary of the enabled active channels,
including current video counts and how many newest videos the fetch cap will
scan. The preview uses the GUI log pane and avoids detailed view-count lookups.
In the generated report, click `Hide` beside any video to keep it from appearing
in future reports. This writes to the external hidden-video JSON file shown in
the GUI and report. Existing saved-video stores beside the config file are also
used as filters. Edit those JSON files or remove entries from them if you need
to reverse a hide. Keep the GUI open while clicking `Hide`; the report writes to
the file through the GUI's local helper.

If YouTube shows `Sign in to confirm you're not a bot`, keep
`cookies_from_browser` enabled in `youtube_channel_views_config.json`. The
current config uses Chrome:

```json
"cookies_from_browser": "chrome"
```

Change it to the browser where you are signed into YouTube, for example
`"safari"`, `"firefox"`, `"brave"`, or `"edge"`. If you prefer a cookies export
file, set `cookies_from_browser` to `null` and set `cookies_file` to the
cookies.txt path. Safari may require extra macOS privacy permissions, so Chrome
is usually easier if you are signed into YouTube there.

For a quick test run, limit how many videos are scanned per channel:

```bash
python3 youtube_channel_views_browser.py --cli --limit 25
```

Limit by published date:

```bash
python3 youtube_channel_views_browser.py --cli --published-after 2026-01-01 --published-before 2026-06-21
```

Each fetch writes a compact timestamped trace to `logs/` beside the config file.
The file includes key setup, channel, filter, and report events, but skips the
repeated detailed lookup progress lines.

Fetch a specific theme from the command line:

```bash
python3 youtube_channel_views_browser.py --cli --theme "Default"
```

`min_views` accepts values like `50000`, `50k`, or `1.2m`.
For large channels, set `max_videos_per_channel` in the config to a number like
`100` or `250` if you want a faster partial scan. Leave it as `null` to scan
everything.

To force dependency updates later:

```bash
python3 youtube_channel_views_browser.py --update-deps
```

### `srt_translator_gui_mac.py`

SRT Translator is a subtitle translation helper for creating Arabic subtitles
from English, French, or Spanish `.srt` files.

What it does:

- Finds source subtitles named like:
  `<name>.en.srt`, `<name>.fr.srt`, or `<name>.es.srt`
- Extracts subtitle text and splits it into chunks of 150 text lines.
- Adds a strict translation prompt for each chunk so you can copy it into
  ChatGPT.
- Lets you paste translated chunk output back into the app.
- Rebuilds a synced Arabic subtitle file named:
  `<name>.ar.srt`
- Can create bilingual `.ass` subtitles with Arabic plus the original language.
- Can create Arabic-only `.ass` subtitles.
- Can open the matching video in VLC.

Run it from Terminal:

```bash
python3 srt_translator_gui_mac.py
```

Expected workflow:

1. Put the video and source subtitle in the same folder.
2. Name the subtitle with a supported language suffix, for example
   `movie.en.srt`.
3. Open the app and choose the folder.
4. Load the source SRT.
5. Copy each generated chunk into ChatGPT.
6. Paste each translated chunk back into the matching tab.
7. Rebuild the Arabic SRT or create ASS subtitle outputs.

Optional VLC setup:

```bash
brew install --cask vlc
```

Use it when you want to preserve subtitle timing while translating text manually
through ChatGPT.

### `video_splitter_gui_mac.py`

Video Splitter is a GUI for splitting local video or MP3 audio files and,
optionally, their matching subtitles.

What it does:

- Lets you pick a folder and select a supported video or MP3 file.
- Saves split outputs in that same folder.
- Supports a two-part cut at a chosen timestamp.
- Supports window splitting with overlap, useful for breaking long videos into
  reviewable chunks.
- Can split one or two SRT files alongside the video.
- Can convert split subtitle outputs to ASS.
- Uses `ffmpeg` and `ffprobe` for video and MP3 work.
- Saves GUI state in:
  `~/Library/Application Support/VideoSplitGUI/gui_state.json`

Run it from Terminal:

```bash
python3 video_splitter_gui_mac.py
```

Required setup:

```bash
brew install ffmpeg
```

Use it when you need local video or MP3 segments and want any subtitle timing to
follow the split outputs.

## Turn a Script Into a macOS App With Automator

You can make each script clickable from Finder, Spotlight, or the Dock by
wrapping it in an Automator application.

1. Open Automator.
2. Choose `Application`.
3. Add the `Run Shell Script` action.
4. Set `Shell` to `/bin/bash` or `/bin/zsh`.
5. Set `Pass input` to `to stdin`.
6. Paste one of the launcher scripts below.
7. Save the Automator app, for example as `Prompt Manager.app`.
8. Optional: drag the saved app to the Dock.

If you keep this repository somewhere other than `~/Documents/scripts`, change
the `SCRIPT_DIR` value in the launcher.

### Prompt Manager Automator Launcher

```bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

SCRIPT_DIR="$HOME/Documents/scripts"
SCRIPT_NAME="prompt_manager_gui_mac_fixed.py"
LOG_DIR="$HOME/Library/Logs/scripts-apps"
mkdir -p "$LOG_DIR"

cd "$SCRIPT_DIR" || exit 1
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3)}"
nohup "$PYTHON_BIN" "$SCRIPT_DIR/$SCRIPT_NAME" > "$LOG_DIR/prompt-manager.log" 2>&1 &
```

### Smart YouTube Downloader Automator Launcher

```bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

SCRIPT_DIR="$HOME/Documents/scripts"
SCRIPT_NAME="smart_ytdlp_downloader_gui_mac_fixed.py"
LOG_DIR="$HOME/Library/Logs/scripts-apps"
mkdir -p "$LOG_DIR"

cd "$SCRIPT_DIR" || exit 1
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3)}"
nohup "$PYTHON_BIN" "$SCRIPT_DIR/$SCRIPT_NAME" > "$LOG_DIR/smart-ytdlp-downloader.log" 2>&1 &
```

### YouTube Channel Views Browser Automator Launcher

```bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONUNBUFFERED=1

SCRIPT_DIR="$HOME/Documents/scripts"
SCRIPT_NAME="youtube_channel_views_browser.py"
LOG_DIR="$HOME/Library/Logs/scripts-apps"
APP_VENV_PYTHON="$HOME/Library/Application Support/YouTubeChannelViewsBrowser/venv/bin/python"
mkdir -p "$LOG_DIR"

cd "$SCRIPT_DIR" || exit 1
if [ -x "$APP_VENV_PYTHON" ]; then
  PYTHON_BIN="$APP_VENV_PYTHON"
else
  PYTHON_BIN="${PYTHON_BIN:-$(command -v python3)}"
fi
nohup "$PYTHON_BIN" -u "$SCRIPT_DIR/$SCRIPT_NAME" > "$LOG_DIR/youtube-channel-views.log" 2>&1 &
```

### SRT Translator Automator Launcher

```bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

SCRIPT_DIR="$HOME/Documents/scripts"
SCRIPT_NAME="srt_translator_gui_mac.py"
LOG_DIR="$HOME/Library/Logs/scripts-apps"
mkdir -p "$LOG_DIR"

cd "$SCRIPT_DIR" || exit 1
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3)}"
nohup "$PYTHON_BIN" "$SCRIPT_DIR/$SCRIPT_NAME" > "$LOG_DIR/srt-translator.log" 2>&1 &
```

### Video Splitter Automator Launcher

```bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

SCRIPT_DIR="$HOME/Documents/scripts"
SCRIPT_NAME="video_splitter_gui_mac.py"
LOG_DIR="$HOME/Library/Logs/scripts-apps"
mkdir -p "$LOG_DIR"

cd "$SCRIPT_DIR" || exit 1
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3)}"
nohup "$PYTHON_BIN" "$SCRIPT_DIR/$SCRIPT_NAME" > "$LOG_DIR/video-splitter.log" 2>&1 &
```

### MP3 to MP4 Converter Automator Launcher

```zsh
exec "$HOME/Documents/scripts/MP3 to MP4 Converter.command"
```

## Troubleshooting Automator Launchers

If an Automator app opens and immediately closes:

- Check the matching log file in `~/Library/Logs/scripts-apps/`.
- Confirm `python3` is installed:
  `python3 --version`
- Confirm Tkinter is available:
  `python3 -m tkinter`
- Confirm tool dependencies are installed:
  `ffmpeg -version`, `ffprobe -version`, or
  `python3 -m pip show yt-dlp`
- If Automator finds the wrong Python, replace the `PYTHON_BIN` line with an
  explicit path, for example:

```bash
PYTHON_BIN="/opt/homebrew/bin/python3"
```
