import hashlib
import os
import random
import time
import pandas as pd
import requests
from jobspy import scrape_jobs

SEARCHES = [
    ("HR Generalist", "Jakarta"),
    ("HR Supervisor", "Jakarta"),
    ("HR Operations", "Jakarta"),
    ("Payroll Specialist", "Jakarta"),
    ("HRIS", "Jakarta"),
    ("People Operations", "Jakarta"),
    ("Human Resources", "Bali"),
    ("HR Supervisor", "Bali"),
    ("HR Generalist", "Indonesia"),
]

# Glassdoor Indonesia has sparse HR volume and strict datacenter rate limits
SITES = ["linkedin", "indeed", "seek"]


def run():
    # Random startup jitter (5-45s) so scheduled runs never fire at an exact second
    time.sleep(random.uniform(5, 45))

    all_jobs = []
    seen_urls = set()

    for term, location in SEARCHES:
        try:
            df = scrape_jobs(
                site_name=SITES,
                search_term=term,
                location=location,
                results_wanted=15,
                hours_old=6,  # Short window for frequent polling; Sheet deduplicates 60 days
                country_indeed="Indonesia",
                linkedin_fetch_description=True,  # Needed so Code.gs can score CV skills
            )
        except Exception as e:
            print(f"Search failed ({term} / {location}): {e}")
            continue

        if df is None or df.empty:
            continue

        for _, row in df.iterrows():
            raw_url = str(row.get("job_url") or "").strip()
            title = str(row.get("title") or "").strip()
            if not raw_url or not title:
                continue

            # Strip tracking parameters so repeat scrapes produce the same ID
            clean_url = raw_url.split("?")[0]
            if clean_url in seen_urls:
                continue
            seen_urls.add(clean_url)

            site = str(row.get("site") or "jobspy").capitalize()
            if site.lower() == "seek":
                site = "JobStreet"

            loc = str(row.get("location") or location).strip()
            if row.get("is_remote") is True and "remote" not in loc.lower():
                loc = f"{loc} (remote)"

            posted = row.get("date_posted")
            posted_str = str(posted) if pd.notna(posted) else ""

            uid = hashlib.md5(clean_url.encode("utf-8")).hexdigest()[:12]
            all_jobs.append({
                "id": f"spy-{uid}",
                "source": f"JobSpy / {site}",
                "title": title,
                "company": str(row.get("company") or "").strip(),
                "details": loc,
                "description": str(row.get("description") or "")[:1500],
                "url": clean_url,
                "posted": posted_str,
            })

        time.sleep(random.uniform(4, 10))

    print(f"Collected {len(all_jobs)} unique raw jobs. Sending to Apps Script...")
    if not all_jobs:
        return

    resp = requests.post(
        os.environ["APPS_SCRIPT_URL"],
        json={"secret": os.environ["WEBHOOK_SECRET"], "jobs": all_jobs},
        timeout=120,
    )
    print("Apps Script response:", resp.status_code, resp.text[:300])


if __name__ == "__main__":
    run()
