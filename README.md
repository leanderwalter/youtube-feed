# YouTube Feed

An app for phone and laptop that has already watched the new videos: every new long video from my channels is read (transcript), summarised in German and sorted into **Watch / Skim / Skip**.

**App:** https://leanderwalter.github.io/youtube-feed/

## What it shows

- **Briefing** – what happened across the last 14 days of videos, and how many hours that leaves to watch.
- **Watch** (at most 5) – worth the full time. **Skim** – summary, key points and the best parts, each opening the video at that second. **Skip** – with the reason.
- **Found by search** – up to 3 videos a day from outside the channels, taken from the search terms in `channels.json` and filtered strictly.
- Search over titles and summaries, topics, saved and done videos (kept per device), and prompts for Gemini.

## How it works

1. **GitHub Action** (every 4 hours, and after each new analysis): `collect/feeds.py` reads the YouTube RSS feeds, `build.py` renders `docs/`, GitHub Pages serves it.
2. **Mac job** (launchd, 07:00, 12:30, 18:30; made up after sleep): `run_mac.sh` → `analyze.py` fetches the transcripts of new videos, `claude -p` judges each one, then compares all recent ones with each other, and `data/analysis.json` is pushed. That starts the Action.

The analysis runs on the Mac because YouTube tends to block transcripts for data centres, and because Claude runs on the subscription there: no API key, no API costs. Transcripts stay on the Mac. YouTube also blocks a home connection that asks too fast, so requests are 15 seconds apart; blocked videos wait for the next run.

Every summary gets a second, independent reading against the transcript: wrong statements are corrected, unfounded ones removed, and each remaining point needs a real quote (it also sets the time link) or is marked "not confirmed". Corrections are listed in `data/mac.log`. `settings.check_model` picks another model for this step. Not covered: what the automatic transcript itself misheard.

## Settings: `channels.json`

`channels` (with weights), `topics`, `searches`, and under `settings`: `interests` (what counts as important, the most effective knob), `summary_language`, `max_watch`, `model`.
Import subscriptions from Google Takeout: `python3 tools/import_takeout.py subscriptions.csv`.

## Mac setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-mac.txt
cp com.leander.youtube-feed.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.leander.youtube-feed.plist
```

Run now: `launchctl kickstart gui/$(id -u)/com.leander.youtube-feed`. Log: `data/mac.log`. Preview: `./run.sh && python3 -m http.server -d docs 8080`.

## Add to home screen

iPhone: open the app link in Safari → Share → *Add to Home Screen*. Android and laptop (Chrome): menu → *Install app*. Mac Safari: File → *Add to Dock*.
