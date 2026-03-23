"""
Pushes We Work Remotely job leads into the Notion Master Lead Database.
"""

from datetime import date
from notion_client import Client
from notion_client.errors import APIResponseError

DATABASE_ID = "af8f4c74-0083-446b-aa4d-c1a43c1e0839"

_ICP_STRONG = ["founding", "head of", "head,", "vp ", "vice president",
               "director", "chief", "lead,", "lead "]


def _score_icp(title: str) -> str:
    t = title.lower()
    if any(kw in t for kw in _ICP_STRONG):
        return "4 - Strong"
    return "3 - Good"


def _already_exists(notion: Client, company: str, title: str) -> bool:
    try:
        results = notion.databases.query(
            database_id=DATABASE_ID,
            filter={
                "and": [
                    {"property": "Company Name",         "title":     {"equals": company}},
                    {"property": "Job Title Hiring For",  "rich_text": {"equals": title}},
                ]
            }
        )
        return len(results.get("results", [])) > 0
    except APIResponseError:
        return False


def push_to_notion(jobs, token: str, skip_duplicates: bool = True) -> dict:
    notion = Client(auth=token)
    pushed = skipped = errors = 0

    for job in jobs:
        try:
            if skip_duplicates and _already_exists(notion, job.company, job.title):
                print(f"[notion] Skip (exists): {job.company} — {job.title}")
                skipped += 1
                continue

            today  = date.today().isoformat()
            signal = f"weworkremotely.com | {job.category} | {job.job_type}"
            if job.date:
                signal += f" | Posted: {job.date}"

            props = {
                "Company Name":         {"title":     [{"text": {"content": job.company}}]},
                "Job Title Hiring For": {"rich_text": [{"text": {"content": job.title}}]},
                "Source":               {"select":    {"name": "Job Board"}},
                "Platform":             {"select":    {"name": "We Work Remotely"}},
                "Template Used":        {"select":    {"name": "Hiring Template"}},
                "Outreach Status":      {"select":    {"name": "Not Started"}},
                "ICP Score":            {"select":    {"name": _score_icp(job.title)}},
                "Signal Detail":        {"rich_text": [{"text": {"content": signal}}]},
                "Date Added":           {"date":      {"start": today}},
                "Posted":               {"rich_text": [{"text": {"content": job.date}}]},
            }

            if job.url:
                props["Job URL"] = {"url": job.url}

            notion.pages.create(
                parent={"database_id": DATABASE_ID},
                properties=props,
            )
            print(f"[notion] Added: {job.company} — {job.title}")
            pushed += 1

        except APIResponseError as e:
            print(f"[notion] API error for {job.company}: {e}")
            errors += 1
        except Exception as e:
            print(f"[notion] Error for {job.company}: {e}")
            errors += 1

    return {"pushed": pushed, "skipped": skipped, "errors": errors}
