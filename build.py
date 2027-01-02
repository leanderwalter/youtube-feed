"""
Build the self-contained mobile-first YouTube Feed PWA (docs/index.html)
+ icons + manifest.webmanifest + sw.js.
"""
import datetime
import json
import math
import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
DOCS = os.path.join(ROOT, "docs")


def _point_in_tri(px, py, ax, ay, bx, by, cx, cy):
    d1 = (px - bx) * (ay - by) - (ax - bx) * (py - by)
    d2 = (px - cx) * (by - cy) - (bx - cx) * (py - cy)
    d3 = (px - ax) * (cy - ay) - (cx - ax) * (py - ay)
    has_neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
    has_pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
    return not (has_neg and has_pos)


def make_icon_png(size):
    """Render an anti-aliased obsidian + warm crimson play-signal PNG icon."""
    ax, ay = 0.38, 0.30
    bx, by = 0.38, 0.70
    cx, cy = 0.72, 0.50

    def sample(nx, ny):
        # Rich obsidian background with subtle top-right crimson glow
        gdist = math.hypot((nx - 0.78) * 1.05, (ny - 0.25) * 1.05)
        glow = max(0.0, 1.0 - gdist / 0.75) ** 2.1
        r = 12 + glow * 72
        g = 12 + glow * 16
        b = 15 + glow * 20

        # Subtle crisp outer ring
        cd = math.hypot(nx - 0.5, ny - 0.5)
        if abs(cd - 0.36) < 0.012:
            cov = max(0.0, 1.0 - abs(cd - 0.36) / 0.012)
            r = r * (1 - cov * 0.28) + 235 * (cov * 0.28)
            g = g * (1 - cov * 0.28) + 235 * (cov * 0.28)
            b = b * (1 - cov * 0.28) + 240 * (cov * 0.28)

        # Crisp play triangle (white -> crimson accent)
        if _point_in_tri(nx, ny, ax, ay, bx, by, cx, cy):
            t = max(0.0, min(1.0, (nx - ax) / (cx - ax)))
            r = 250 * (1 - t * 0.06)
            g = 248 * (1 - t * 0.68)
            b = 248 * (1 - t * 0.68)

        # Small signal dot top-right
        dd = math.hypot(nx - 0.78, ny - 0.24)
        if dd < 0.048:
            cov = max(0.0, min(1.0, (0.048 - dd) / 0.012))
            r = r * (1 - cov) + 239 * cov
            g = g * (1 - cov) + 68 * cov
            b = b * (1 - cov) + 68 * cov

        return r, g, b

    rows = []
    inv = 1.0 / size
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            r1, g1, b1 = sample((x + 0.25) * inv, (y + 0.25) * inv)
            r2, g2, b2 = sample((x + 0.75) * inv, (y + 0.25) * inv)
            r3, g3, b3 = sample((x + 0.25) * inv, (y + 0.75) * inv)
            r4, g4, b4 = sample((x + 0.75) * inv, (y + 0.75) * inv)
            row.extend((
                int((r1 + r2 + r3 + r4) * 0.25 + 0.5),
                int((g1 + g2 + g3 + g4) * 0.25 + 0.5),
                int((b1 + b2 + b3 + b4) * 0.25 + 0.5),
                255,
            ))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <defs>
    <radialGradient id="bg" cx="78%" cy="24%" r="75%">
      <stop offset="0%" stop-color="#4e161b"/>
      <stop offset="100%" stop-color="#0c0c0f"/>
    </radialGradient>
    <linearGradient id="play" x1="38%" y1="50%" x2="72%" y2="50%">
      <stop offset="0%" stop-color="#faf8f8"/>
      <stop offset="100%" stop-color="#ef4444"/>
    </linearGradient>
  </defs>
  <rect width="128" height="128" rx="28" fill="url(#bg)"/>
  <circle cx="64" cy="64" r="46" fill="none" stroke="#ffffff" stroke-opacity="0.2" stroke-width="2"/>
  <polygon points="48,38 48,90 92,64" fill="url(#play)"/>
  <circle cx="100" cy="30" r="6" fill="#ef4444"/>
</svg>
"""


def write_pwa_assets():
    os.makedirs(DOCS, exist_ok=True)
    with open(os.path.join(DOCS, "icon.svg"), "w", encoding="utf-8") as f:
        f.write(ICON_SVG)
    for name, sz in [
        ("app-icon-192.png", 192),
        ("app-icon-512.png", 512),
        ("app-touch-icon.png", 180),
        ("apple-touch-icon.png", 180),
    ]:
        p = os.path.join(DOCS, name)
        if not os.path.exists(p):
            with open(p, "wb") as f:
                f.write(make_icon_png(sz))

    manifest = {
        "name": "YouTube Feed",
        "short_name": "YT Feed",
        "description": "New videos from my channels, already watched: what to watch, skim or skip.",
        "id": "./",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#ffffff",
        "icons": [
            {"src": "app-icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "app-icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    with open(os.path.join(DOCS, "manifest.webmanifest"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    sw = """// Network-first so fresh GitHub Actions feed builds load immediately; cached copy offline.
const C = 'yt-feed-v2';
const FILES = ['./', './index.html', './manifest.webmanifest', './icon.svg', './app-icon-192.png', './app-icon-512.png', './app-touch-icon.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(C).then(c => c.addAll(FILES))); self.skipWaiting(); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== C).map(x => caches.delete(x))))); self.clients.claim(); });
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  const u = new URL(e.request.url);
  if (u.origin !== location.origin) return;
  e.respondWith(
    fetch(e.request).then(r => { const copy = r.clone(); caches.open(C).then(c => c.put(e.request, copy)); return r; })
      .catch(() => caches.match(e.request).then(r => r || caches.match('./index.html')))
  );
});
"""
    with open(os.path.join(DOCS, "sw.js"), "w", encoding="utf-8") as f:
        f.write(sw)


def add_analysis(feed):
    """Merge data/analysis.json (written by analyze.py on the Mac) into the feed."""
    path = os.path.join(DATA, "analysis.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    labels = {t["id"]: t["label"] for t in feed["topics"]}
    have = {v["id"] for v in feed["videos"]}
    b = data.get("briefing") or {}
    order = {w["id"]: i for i, w in enumerate(b.get("watch", []))}
    skip, ranked = set(b.get("skip", [])), set(b.get("ranked", []))

    def final(vid):
        """The comparison of all recent videos overrules the single judgement."""
        a = data["videos"][vid]
        if vid in ranked:
            return "watch" if vid in order else "skip" if vid in skip else "skim"
        return a.get("final", a["verdict"])

    # Videos found by search are only worth showing once they are analysed and not a skip.
    for vid, v in data["found"].items():
        a = data["videos"].get(vid)
        if a and vid not in have and final(vid) != "skip":
            feed["videos"].append({**v, "score": a["importance"], "topics": []})

    for v in feed["videos"]:
        a = data["videos"].get(v["id"])
        if not a:
            continue
        v["ai"] = {k: a[k] for k in ("importance", "reason", "tldr", "points", "best_parts", "new")}
        v["ai"]["verdict"] = final(v["id"])
        v["ai"]["redo"] = a.get("redo", False)
        v["ai"]["checked"] = bool(a.get("checked_utc"))
        v["duration_sec"] = a["duration_sec"]
        v["topics"] = a["topics"]
        v["topic_details"] = [{"id": t, "label": labels[t], "hits": [], "in_title": True} for t in a["topics"] if t in labels]
        if v["id"] in order:
            v["ai"]["rank"] = order[v["id"]]
            v["ai"]["reason"] = b["watch"][order[v["id"]]]["why"]
    shown = {v["id"] for v in feed["videos"]}
    if b:
        feed["briefing"] = {
            "created_utc": b["created_utc"], "overview": b["overview"],
            "themes": [{**t, "ids": [i for i in t["ids"] if i in shown]} for t in b["themes"]]}
    feed["analyzed_utc"] = max((a["analyzed_utc"] for a in data["videos"].values()), default=None)


def main():
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(DOCS, "index.html")
    feed_path = os.path.join(DATA, "feed.json")
    feed = json.load(open(feed_path, encoding="utf-8")) if os.path.exists(feed_path) else {
        "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channel_count": 0,
        "video_count": 0,
        "topics": [],
        "channels": [],
        "videos": [],
    }
    feed["built_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    add_analysis(feed)

    tpl = open(os.path.join(ROOT, "template.html"), encoding="utf-8").read()
    html = tpl.replace("/*__DATA__*/null", json.dumps(feed, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    write_pwa_assets()
    print(f"Built {out} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
