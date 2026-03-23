"""
We Work Remotely Job Scraper — Entry Point
-------------------------------------------
Usage:
    python run.py
    python run.py --config my_config.yaml
    python run.py --no-notion
"""

import argparse
import csv
import json
import os
import sys
from datetime import datetime

import yaml

from scraper.wwr_jobs import fetch_wwr_jobs


def load_config(path: str) -> dict:
    with open(path, "r") as f:
        return yaml.safe_load(f)


def export(jobs, cfg: dict):
    output_cfg = cfg.get("output", {})
    formats    = output_cfg.get("formats", ["csv"])
    directory  = output_cfg.get("directory", "output")
    os.makedirs(directory, exist_ok=True)

    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    if "csv" in formats:
        path = os.path.join(directory, f"wwr_jobs_{ts}.csv")
        rows = [j.to_dict() for j in jobs]
        if rows:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        print(f"[export] CSV  -> {path}  ({len(jobs)} rows)")

    if "json" in formats:
        path = os.path.join(directory, f"wwr_jobs_{ts}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump([j.to_dict() for j in jobs], f, indent=2, ensure_ascii=False)
        print(f"[export] JSON -> {path}  ({len(jobs)} records)")


def main():
    parser = argparse.ArgumentParser(description="We Work Remotely Job Scraper")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--no-notion", action="store_true", help="Skip Notion push")
    args = parser.parse_args()

    if not os.path.exists(args.config):
        print(f"ERROR: Config file not found: {args.config}")
        sys.exit(1)

    cfg         = load_config(args.config)
    notion_cfg  = cfg.get("notion", {})
    notion_enabled = notion_cfg.get("enabled", False) and not args.no_notion

    print("=" * 50)
    print("  We Work Remotely Job Scraper")
    print("=" * 50)
    print(f"  Feeds:        {len(cfg.get('search', {}).get('feeds', []))}")
    print(f"  Notion push:  {'yes' if notion_enabled else 'no'}")
    print("=" * 50)

    jobs = fetch_wwr_jobs(cfg.get("search", {}))
    print(f"\n[done] Total jobs found: {len(jobs)}")

    if not jobs:
        print("[done] No jobs matched your filters.")
        return

    export(jobs, cfg)

    if notion_enabled:
        token = notion_cfg.get("token") or os.environ.get("NOTION_TOKEN")
        if not token:
            print("\n[notion] ERROR: No token found.")
            sys.exit(1)

        print(f"\n[notion] Pushing {len(jobs)} leads to Notion...")
        from scraper.notion_push import push_to_notion
        summary = push_to_notion(jobs, token, skip_duplicates=notion_cfg.get("skip_duplicates", True))
        print(f"[notion] Done — pushed: {summary['pushed']}, skipped: {summary['skipped']}, errors: {summary['errors']}")


if __name__ == "__main__":
    main()
