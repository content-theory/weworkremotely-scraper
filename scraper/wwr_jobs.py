import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from typing import Optional

import feedparser

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
}


@dataclass
class WWRJob:
    title: str
    company: str
    location: str
    job_type: str
    url: str
    date: str
    category: str
    feed_source: str

    def to_dict(self) -> dict:
        return asdict(self)


def _parse_title(raw_title: str) -> tuple[str, str]:
    """
    WWR titles are formatted as 'Company Name: Job Title'.
    Returns (company, job_title).
    """
    if ": " in raw_title:
        parts = raw_title.split(": ", 1)
        return parts[0].strip(), parts[1].strip()
    return "", raw_title.strip()


def _matches_keywords(title: str, keywords: list, excluded: list) -> bool:
    t = title.lower()
    for ex in excluded:
        if ex.lower() in t:
            return False
    if not keywords:
        return True
    return any(kw.lower() in t for kw in keywords)


def _parse_pub_date(entry) -> Optional[datetime]:
    """Parse published date from a feedparser entry."""
    # feedparser provides published_parsed (struct_time in UTC)
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        try:
            return datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
        except Exception:
            pass
    # fallback: raw string
    raw = getattr(entry, "published", "") or ""
    if raw:
        try:
            return parsedate_to_datetime(raw)
        except Exception:
            pass
    return None


def fetch_wwr_jobs(cfg: dict) -> list[WWRJob]:
    """
    Fetch We Work Remotely jobs via RSS feeds using feedparser.
    """
    feeds    = cfg.get("feeds", [])
    keywords = cfg.get("keywords", [])
    excluded = cfg.get("excluded_keywords", [])
    days     = cfg.get("posted_within_days", 7)
    delay    = cfg.get("request_delay", 2)

    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=days) if days else None

    print(f"[wwr] Feeds:          {len(feeds)}")
    print(f"[wwr] Keywords:       {keywords}")
    print(f"[wwr] Excluded:       {excluded}")
    if cutoff:
        print(f"[wwr] Date filter:    posted after {cutoff.strftime('%Y-%m-%d')}")

    all_jobs: list[WWRJob] = []
    seen_urls: set[str] = set()

    for i, feed_url in enumerate(feeds):
        print(f"\n[wwr] Fetching: {feed_url}")

        feed = feedparser.parse(
            feed_url,
            request_headers=HEADERS,
            agent=HEADERS["User-Agent"],
        )

        if feed.bozo and not feed.entries:
            print(f"[wwr]   Parse error: {feed.bozo_exception}")
            if i < len(feeds) - 1:
                time.sleep(delay)
            continue

        status = getattr(feed, "status", None)
        if status and status >= 400:
            print(f"[wwr]   HTTP {status} — skipping.")
            if i < len(feeds) - 1:
                time.sleep(delay)
            continue

        print(f"[wwr]   HTTP {status or '?'} — {len(feed.entries)} entries")

        feed_new = 0

        for entry in feed.entries:
            url = getattr(entry, "link", "") or ""
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)

            # Date filter
            if cutoff:
                pub_date = _parse_pub_date(entry)
                if pub_date and pub_date < cutoff:
                    continue

            raw_title = getattr(entry, "title", "") or ""
            company, job_title = _parse_title(raw_title)

            # Keyword filter on job title
            if not _matches_keywords(job_title, keywords, excluded):
                continue

            # WWR custom fields — feedparser exposes them under weworkremotely_*
            # or via tags/category
            region   = (getattr(entry, "weworkremotely_region",   None)
                        or getattr(entry, "region",   None)
                        or "Remote")
            job_type = (getattr(entry, "weworkremotely_type",     None)
                        or getattr(entry, "type",     None)
                        or "")
            category = (getattr(entry, "weworkremotely_category", None)
                        or getattr(entry, "category", None)
                        or "")

            # Fallback: derive category from feed URL
            if not category and "remote-marketing" in feed_url:
                category = "Marketing"
            elif not category and "remote-sales" in feed_url:
                category = "Sales"

            pub_date_str = getattr(entry, "published", "") or ""

            all_jobs.append(WWRJob(
                title=job_title,
                company=company,
                location=region,
                job_type=job_type,
                url=url,
                date=pub_date_str[:16] if pub_date_str else "",
                category=category,
                feed_source=feed_url,
            ))
            feed_new += 1

        print(f"[wwr]   -> {feed_new} new jobs (total so far: {len(all_jobs)})")

        if i < len(feeds) - 1:
            time.sleep(delay)

    return all_jobs
