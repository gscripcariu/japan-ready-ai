"""Check the curated prospect list before a live run.

    python scripts/validate_seeds.py            # structure + reachability (fetches each site politely)
    python scripts/validate_seeds.py --offline  # structure only

Structure: every entry needs a name and its own https website; no duplicate domains; a known
channel_type. Reachability: the site answers, robots.txt allows us, and we can read text from it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CHANNELS = {"importer", "distributor", "trading_company", "retailer", "department_store",
            "e_commerce", "food_service", "other"}


def validate_structure(data: dict) -> list[str]:
    problems, seen = [], {}
    rows = data.get("prospects")
    if not isinstance(rows, list):
        return ["Top-level key 'prospects' must be a list."]
    for i, row in enumerate(rows, 1):
        label = f"#{i} {row.get('name', '(no name)')}"
        if not row.get("name"):
            problems.append(f"{label}: missing name")
        url = row.get("url", "")
        parts = urlparse(url)
        if parts.scheme != "https" or not parts.netloc:
            problems.append(f"{label}: url must be the company's own https:// website (got {url!r})")
        elif parts.netloc in seen:
            problems.append(f"{label}: duplicate domain {parts.netloc} (also {seen[parts.netloc]})")
        else:
            seen[parts.netloc] = label
        if row.get("channel_type") and row["channel_type"] not in CHANNELS:
            problems.append(f"{label}: channel_type must be one of {sorted(CHANNELS)}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="data/seeds/prospects.json")
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    problems = validate_structure(data)
    rows = data.get("prospects", [])
    print(f"{len(rows)} prospects in {args.file}")
    for p in problems:
        print("  ✗", p)
    if not args.offline and not problems:
        from integrations.sources import SourceFetcher
        fetcher = SourceFetcher()
        for row in rows:
            page = fetcher.fetch(row["url"], max_chars=2000)
            status = f"ok — {page.title[:50]!r}, {len(page.text)} chars" if page.ok else f"FAILED: {page.error}"
            print(f"  {'✓' if page.ok else '✗'} {row['name']}: {status}")
            problems += [] if page.ok else [row["name"]]
    if not rows:
        print("  (empty — add companies you have checked yourself; see the _instructions key)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
