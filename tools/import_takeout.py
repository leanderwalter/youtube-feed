"""
Import YouTube subscriptions from Google Takeout `subscriptions.csv`
or a plain text file of YouTube handles/URLs into `channels.json`.

Usage:
  python3 tools/import_takeout.py path/to/subscriptions.csv
  python3 tools/import_takeout.py path/to/handles.txt --category "Imported" --weight 1.0
"""
import argparse
import csv
import json
import os
import re
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "channels.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/124.0 Safari/537.36"}


def resolve_handle(token):
    token = token.strip()
    if not token:
        return None
    if re.fullmatch(r"UC[a-zA-Z0-9_-]{22}", token):
        return token, token, ""
    url = token if token.startswith("http") else f"https://www.youtube.com/{token if token.startswith('@') else '@' + token}"
    try:
        html = urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=12).read().decode("utf-8", "ignore")
        m = re.search(r'"externalId":"(UC[a-zA-Z0-9_-]{22})"', html) or re.search(r'"channelId":"(UC[a-zA-Z0-9_-]{22})"', html)
        t = re.search(r"<title>(.*?)</title>", html)
        if not m:
            return None
        name = t.group(1).replace(" - YouTube", "").strip() if t else token
        handle = token if token.startswith("@") else ""
        return m.group(1), name, handle
    except Exception as exc:
        print(f"  WARN: could not resolve {token}: {exc}")
        return None


def main():
    p = argparse.ArgumentParser(description="Import YouTube subscriptions into channels.json")
    p.add_argument("source", help="Path to Google Takeout subscriptions.csv or text file of handles/URLs")
    p.add_argument("--category", default="Subscriptions", help="Default category for newly added channels")
    p.add_argument("--weight", type=float, default=1.0, help="Default priority weight for newly added channels")
    args = p.parse_args()

    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)

    existing = {c["id"]: c for c in cfg.get("channels", [])}
    added = 0

    if args.source.lower().endswith(".csv"):
        with open(args.source, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                cid = (row.get("Channel Id") or row.get("Kanal-ID") or "").strip()
                title = (row.get("Channel Title") or row.get("Kanaltitel") or "").strip()
                if not cid or cid in existing:
                    continue
                cfg["channels"].append({
                    "id": cid,
                    "name": title or cid,
                    "handle": "",
                    "category": args.category,
                    "weight": args.weight,
                    "enabled": True,
                })
                existing[cid] = True
                added += 1
    else:
        with open(args.source, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                res = resolve_handle(line)
                if not res:
                    continue
                cid, name, handle = res
                if cid in existing:
                    continue
                cfg["channels"].append({
                    "id": cid,
                    "name": name,
                    "handle": handle,
                    "category": args.category,
                    "weight": args.weight,
                    "enabled": True,
                })
                existing[cid] = True
                added += 1

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(f"Imported {added} new channels (total: {len(cfg['channels'])})")


if __name__ == "__main__":
    main()
