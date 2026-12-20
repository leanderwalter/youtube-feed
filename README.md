# YouTube Feed

Mobile-first PWA that curates the most interesting new long-form YouTube videos across your favorite channels — **with zero API costs** and **1-tap Gemini summary prompts**.

## Highlights

- **0 € API Costs:** Uses YouTube's public `UULF` long-form playlist RSS feeds (automatically excluding YouTube Shorts) with fallback to `channel_id` RSS feeds + cached video duration lookup.
- **Transparent Ranking (0–100):** Scores every video by recency, topic match (*AI Labs*, *Semiconductors*, *Nebius & Neoclouds*, *Micron & Memory*, *Tech & Investing*), channel priority weight, long-form depth, and view signal — tap any score badge to see the exact breakdown.
- **Ready for Gemini (No API Key):**
  - **1-Tap `Copy for Gemini`** copies a structured summary prompt + direct YouTube URL to your clipboard.
  - **1-Tap `Gemini ↗`** copies the prompt + URL and opens `gemini.google.com/app` so you just paste & send.
  - **Multi-Select Batch Prompt** lets you select multiple videos and generate a comparative digest prompt at once.
  - Switchable prompt presets (*Executive Brief*, *AI & Investing*, *Deep Dive*, *Custom*).
- **Automated Updates:** GitHub Actions refreshes `data/feed.json` and rebuilds `docs/index.html` every 4 hours.

## Importing Subscriptions (Google Takeout or Handles)

To import your YouTube subscriptions from Google Takeout (`subscriptions.csv`) or a text file of `@handles`:

```bash
python3 tools/import_takeout.py path/to/subscriptions.csv
./run.sh
```

Note: `subscriptions.csv` is listed in `.gitignore` so raw export files are never committed.

## Local Build & Preview

```bash
chmod +x run.sh
./run.sh
python3 -m http.server -d docs 8080
```

## Add to Home Screen (PWA)

Open the hosted GitHub Pages URL on your phone → iOS Safari: Share → *Add to Home Screen*; Android Chrome: Menu → *Install app*.
