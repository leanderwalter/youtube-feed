#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m collect.feeds
python3 build.py
