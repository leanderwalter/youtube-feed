"""
Zero-API-cost YouTube RSS collector and transparent ranking engine.
Uses YouTube's UULF (long-form uploads, no Shorts) playlist RSS feeds with
fallback to channel_id RSS feeds, plus cached watch-page duration extraction.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "channels.json")
DATA_DIR = os.path.join(ROOT, "data")
FEED_PATH = os.path.join(DATA_DIR, "feed.json")
DURATIONS_PATH = os.path.join(DATA_DIR, "durations.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

# YouTube's feeds often answer 503 for a while in the early morning (about 06:00-06:45 UTC),
# at random per request, so failed channels are asked again after these waits (seconds).
RETRY_WAITS = (15, 30, 60, 90)
# A complete outage only counts as a failure (GitHub sends a mail) once the feed is this old.
MAX_FEED_AGE_HOURS = 24

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


def _http_get(url, timeout=14):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def _parse_iso(ts):
    if not ts:
        return None
    ts = ts.replace("Z", "+00:00")
    try:
        return datetime.datetime.fromisoformat(ts).astimezone(datetime.timezone.utc)
    except ValueError:
        return None


def fetch_channel_rss(channel, max_items=15):
    """Fetch long-form uploads via UULF playlist RSS, falling back to channel_id RSS."""
    cid = channel["id"]
    urls = []
    if cid.startswith("UC") and len(cid) == 24:
        urls.append(("uulf", f"https://www.youtube.com/feeds/videos.xml?playlist_id=UULF{cid[2:]}"))
    urls.append(("channel", f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"))

    xml_text = None
    source_kind = None
    last_err = None
    for kind, url in urls:
        try:
            text = _http_get(url, timeout=14)
            if "<entry>" in text:
                xml_text = text
                source_kind = kind
                break
        except Exception as exc:
            last_err = str(exc)

    if not xml_text:
        return [], f"{channel['name']}: {last_err or 'no entries'}"

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        return [], f"{channel['name']}: XML parse error ({exc})"

    items = []
    for entry in root.findall("atom:entry", NS)[:max_items]:
        vid = (entry.findtext("yt:videoId", "", NS) or "").strip()
        if not vid:
            continue
        link_el = entry.find("atom:link", NS)
        href = link_el.attrib.get("href", "") if link_el is not None else f"https://www.youtube.com/watch?v={vid}"
        # Hard-filter YouTube Shorts
        if "/shorts/" in href:
            continue

        title = (entry.findtext("atom:title", "", NS) or "").strip()
        published = (entry.findtext("atom:published", "", NS) or "").strip()
        desc = (entry.findtext("media:group/media:description", "", NS) or "").strip()

        stats = entry.find("media:group/media:community/media:statistics", NS)
        views = 0
        if stats is not None:
            try:
                views = int(stats.attrib.get("views", "0"))
            except ValueError:
                views = 0

        thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        items.append({
            "id": vid,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "title": title,
            "channel_id": cid,
            "channel_name": channel["name"],
            "channel_category": channel.get("category", ""),
            "channel_weight": float(channel.get("weight", 1.0)),
            "published": published,
            "views": views,
            "thumb": thumb,
            "description": desc[:600],
            "source": source_kind,
        })
    return items, None


def fetch_video_duration(vid):
    """Extract duration in seconds from public YouTube watch page (no API key)."""
    url = f"https://www.youtube.com/watch?v={vid}"
    try:
        html = _http_get(url, timeout=12)
    except Exception:
        return None
    m = re.search(r'"lengthSeconds":"(\d+)"', html)
    if m:
        return int(m.group(1))
    m2 = re.search(r'itemprop="duration" content="PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?"', html)
    if m2:
        h = int(m2.group(1) or 0)
        mins = int(m2.group(2) or 0)
        s = int(m2.group(3) or 0)
        return h * 3600 + mins * 60 + s
    return None


def match_topics(title, description, topics):
    """Match configured topic keywords against title (2x) and description (1x)."""
    title_l = title.lower()
    desc_l = description.lower()
    matched = []
    topic_points = 0.0

    for t in topics:
        hits = []
        title_hit = False
        for kw in t.get("keywords", []):
            kw_l = kw.lower()
            # Word-boundary match for short tokens (<=3 chars like ai, vc, rl, gpu, hbm)
            if len(kw_l) <= 3:
                pat = r"(?<![a-z0-9])" + re.escape(kw_l) + r"(?![a-z0-9])"
                in_title = bool(re.search(pat, title_l))
                in_desc = bool(re.search(pat, desc_l))
            else:
                in_title = kw_l in title_l
                in_desc = kw_l in desc_l
            if in_title:
                title_hit = True
                hits.append(kw)
            elif in_desc:
                hits.append(kw)

        if hits:
            matched.append({
                "id": t["id"],
                "label": t["label"],
                "hits": hits[:4],
                "in_title": title_hit,
            })
            base_w = float(t.get("weight", 12))
            topic_points += base_w * (1.0 if title_hit else 0.55)

    return matched, min(36.0, round(topic_points, 1))


def score_video(video, now_utc, topics):
    """
    Transparent 0-100 relevance score:
      - Recency:   0..36 pts (exponential decay, ~6 day half-life)
      - Topics:    0..36 pts (matched keywords in title/description)
      - Channel:   0..14 pts (channel priority weight)
      - Depth:     0..8 pts  (prefers long-form interviews/essays over short clips)
      - Signal:    0..6 pts  (gentle log-scaled views)
    """
    pub_dt = _parse_iso(video["published"])
    age_days = max(0.0, (now_utc - pub_dt).total_seconds() / 86400.0) if pub_dt else 30.0
    recency = 36.0 * math.exp(-age_days / 8.5)

    matched_topics, topic_pts = match_topics(video["title"], video["description"], topics)

    w = max(0.5, min(1.6, float(video.get("channel_weight", 1.0))))
    channel_pts = ((w - 0.5) / 1.1) * 14.0

    dur = video.get("duration_sec")
    if dur is None:
        depth_pts = 4.0
    elif dur >= 2400:  # >= 40 min podcast / deep dive
        depth_pts = 8.0
    elif dur >= 900:   # 15..40 min
        depth_pts = 6.5
    elif dur >= 360:   # 6..15 min
        depth_pts = 4.5
    else:
        depth_pts = 1.5

    views = max(0, int(video.get("views", 0)))
    signal_pts = min(6.0, math.log10(views + 10) * 1.15) if views > 0 else 0.0

    total = min(100, round(recency + topic_pts + channel_pts + depth_pts + signal_pts))
    return {
        "score": int(total),
        "age_days": round(age_days, 2),
        "topics": [m["id"] for m in matched_topics],
        "topic_details": matched_topics,
        "breakdown": {
            "recency": round(recency, 1),
            "topics": round(topic_pts, 1),
            "channel": round(channel_pts, 1),
            "depth": round(depth_pts, 1),
            "signal": round(signal_pts, 1),
        },
    }


def collect(write=True):
    """Collect and rank all channels; write=False only returns the feed (used by analyze.py)."""
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)

    settings = cfg.get("settings", {})
    max_age_days = int(settings.get("max_age_days", 45))
    min_dur = int(settings.get("min_duration_sec", 180))
    max_per_ch = int(settings.get("max_videos_per_channel", 15))
    dur_limit = int(settings.get("fetch_durations_limit", 0))
    topics = cfg.get("topics", [])
    channels = [c for c in cfg.get("channels", []) if c.get("enabled", True)]

    os.makedirs(DATA_DIR, exist_ok=True)
    durations_cache = {}
    if os.path.exists(DURATIONS_PATH):
        try:
            with open(DURATIONS_PATH, encoding="utf-8") as f:
                durations_cache = json.load(f)
        except Exception:
            durations_cache = {}

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    raw_videos = []
    todo = channels
    for wait in (0, *RETRY_WAITS):
        if wait:
            print(f"{len(todo)} of {len(channels)} channels failed, trying them again in {wait} s", flush=True)
            time.sleep(wait)
        errors = []
        failed = set()
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(fetch_channel_rss, ch, max_per_ch): ch for ch in todo}
            for fut in as_completed(futs):
                items, err = fut.result()
                if err:
                    errors.append(err)
                    failed.add(futs[fut]["id"])
                raw_videos.extend(items)
        todo = [c for c in todo if c["id"] in failed]
        if not todo:
            break

    if write and channels and len(failed) == len(channels):
        msg = "every channel failed, keeping the old feed: " + "; ".join(errors)[:500]
        try:
            with open(FEED_PATH, encoding="utf-8") as f:
                old = json.load(f)
            age_h = (now_utc - _parse_iso(old["updated_utc"])).total_seconds() / 3600
        except (OSError, ValueError, KeyError, TypeError):
            raise SystemExit(msg)
        if age_h > MAX_FEED_AGE_HOURS:
            raise SystemExit(f"feed is {age_h:.0f} h old; {msg}")
        print(f"::warning::{msg}")   # the page is still rebuilt, so new summaries get through
        return old
    # A channel that did not answer keeps its videos from the last run
    if failed and os.path.exists(FEED_PATH):
        with open(FEED_PATH, encoding="utf-8") as f:
            raw_videos += [{**v, "description": v.get("summary_snippet", "")}
                           for v in json.load(f)["videos"] if v["channel_id"] in failed]

    # Deduplicate by video ID & filter by max_age_days
    dedup = {}
    for v in raw_videos:
        pub_dt = _parse_iso(v["published"])
        if pub_dt and (now_utc - pub_dt).total_seconds() / 86400.0 > max_age_days:
            continue
        if v["id"] not in dedup:
            dedup[v["id"]] = v

    videos = list(dedup.values())
    videos.sort(key=lambda x: x["published"], reverse=True)

    # Optional duration enrichment (disabled by default since UULF RSS already excludes Shorts)
    missing_ids = [v["id"] for v in videos if v["id"] not in durations_cache][:dur_limit] if dur_limit > 0 else []
    if missing_ids:
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(fetch_video_duration, vid): vid for vid in missing_ids}
            for fut in as_completed(futs):
                vid = futs[fut]
                dur = fut.result()
                if dur is not None:
                    durations_cache[vid] = dur

    # Keep duration cache bounded (latest 2000 videos)
    if len(durations_cache) > 2000:
        keep = set(v["id"] for v in videos)
        trimmed = {k: v for k, v in durations_cache.items() if k in keep}
        for k, v in list(durations_cache.items())[-1000:]:
            trimmed.setdefault(k, v)
        durations_cache = trimmed

    if write:
        with open(DURATIONS_PATH, "w", encoding="utf-8") as f:
            json.dump(durations_cache, f, indent=2, sort_keys=True)

    scored = []
    skipped_short = 0
    for v in videos:
        dur = durations_cache.get(v["id"])
        # Filter out Shorts / ultra-short clips (keep live/upcoming where dur == 0 if recent, skip 1..min_dur-1)
        if dur is not None and 0 < dur < min_dur:
            skipped_short += 1
            continue
        v["duration_sec"] = dur
        s = score_video(v, now_utc, topics)
        v.update(s)
        # Keep description compact in final JSON
        v["summary_snippet"] = re.sub(r"\s+", " ", v["description"]).strip()[:240]
        del v["description"]
        scored.append(v)

    scored.sort(key=lambda x: (x["score"], x["published"]), reverse=True)

    payload = {
        "updated_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channel_count": len(channels),
        "video_count": len(scored),
        "skipped_short": skipped_short,
        "errors": errors,
        "topics": [{"id": t["id"], "label": t["label"]} for t in topics],
        "channels": [
            {
                "id": c["id"],
                "name": c["name"],
                "handle": c.get("handle", ""),
                "category": c.get("category", ""),
                "weight": c.get("weight", 1.0),
            }
            for c in channels
        ],
        "videos": scored,
    }

    if write:
        with open(FEED_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

    print(
        f"Collected {len(scored)} videos from {len(channels)} channels "
        f"(skipped {skipped_short} short clips, {len(errors)} errors)"
    )
    if errors:
        for e in errors:
            print("  WARN:", e)
    return payload


if __name__ == "__main__":
    collect()
