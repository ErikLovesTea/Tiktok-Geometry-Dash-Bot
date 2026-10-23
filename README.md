# TikTok Live ID Monitor

A Python desktop tool for collecting Geometry Dash level IDs from TikTok Live chat and managing a queue during a stream.

The application monitors chat and displays submitted IDs. It does not launch levels or play Geometry Dash automatically.

## Features

- Extracts numeric IDs containing 4–9 digits.
- Shows up to ten active submissions with a waiting queue.
- Filters duplicate IDs and limits each viewer to one active or queued submission.
- Copies IDs to the clipboard.
- Pauses incoming submissions.
- Supports temporary blocks and permanent bans with reasons.
- Handles `.queue` and `!queue` messages by printing queue positions in the console.

## Setup

The application requires Python 3, Tkinter, and the `TikTokLive` package.

From the repository root:

```sh
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```sh
# Linux or macOS
source .venv/bin/activate
```

Then install the dependency and start the application:

```sh
python -m pip install TikTokLive
python tiktok_live_id_monitor.py
```

Tkinter must be available in the Python installation. The code includes optional Windows DPI handling, but its core interface is built with Tkinter.

Enter the TikTok username without `@` when prompted. A running livestream and a working TikTok Live connection are required to receive submissions. The repository does not pin a `TikTokLive` version, so compatibility with the installed version may need checking.

## Using the queue

- **C** — copy an ID.
- **X** — remove and temporarily block an ID.
- **B** — permanently ban an ID with a reason.
- **Pause / Resume** — control whether incoming submissions are accepted.

Removing an entry advances the next waiting submission. Queue-position commands are logged locally; the application does not send replies to TikTok chat.

## Saved data

The application creates two files in its working directory:

- `permanent_bans.pkl` — permanent ID bans and their metadata.
- `temp_blocks.pkl` — temporary blocks that can be retained or cleared at the next startup.

These files use Python's pickle format and should come from your own local application data.
