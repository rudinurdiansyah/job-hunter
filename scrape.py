import hashlib
import os
import time
import requests
from jobspy import scrape_jobs

# (job title, location, country for Indeed/Glassdoor)
SEARCHES = [
    ("HR Generalist", "Jakarta", "Indonesia"),
    ("HR Supervisor", "Jakarta", "Indonesia"),
    ("HR Operations", "Jakarta", "Indonesia"),
    ("Payroll Specialist", "Jakarta", "Indonesia"),
    ("HRIS", "Jakarta", "Indonesia"),
    ("Human Resources", "Bali", "Indonesia"),
    ("HR Supervisor", "Bali", "Indonesia"),
    ("HR Manager", "Singapore", "Singapore"),
    ("HRIS", "Singapore", "Singapore"),
    ("HR Manager", "Dubai", "United Arab Emirates"),
    ("HR Generalist", "Kuala Lumpur", "Malaysia"),
    ("Human Resources", "Auckland", "New Zealand"), 
]

SITES = ["linkedin", "indeed", "seek", "glassdoor"]


def clean_url(u):
    return u.split("?")[0].rstrip("/")


def norm(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())


def run():
    all_jobs = []
    seen_urls = set()
    seen_keys = set()

    for term, location, country in SEARCHES:
        try:
            df = scrape_jobs(
                site_name=SITES,
                search_term=term,
                location=location,
                results_wanted=20,
                hours_old=6,
                country_indeed=country,
            )
        except Exception as e:
            print(f"Search failed ({term} / {location}): {e}")
            continue

        if df is None or df.empty:
            continue

        df = df.fillna("")
        for _, row in df.iterrows():
            url = clean_url(str(row.get("job_url", "")).strip())
            title = str(row.get("title", "")).strip()
            company = str(row.get("company", "")).strip()
            loc = str(row.get("location", location)).strip()
            key = norm(company) + "|" + norm(title) + "|" + norm(loc)
            if not url or not title or url in seen_urls or key in seen_keys:
                continue
            seen_urls.add(url)
            seen_keys.add(key)

            site = str(row.get("site", "jobspy")).capitalize()
            if site.lower() == "seek":
                site = "JobStreet"

            uid = hashlib.md5(url.encode("utf-8")).hexdigest()[:12]
            all_jobs.append({
                "id": f"spy-{uid}",
                "source": f"JobSpy / {site}",
                "title": title,
                "company": company,
                "details": loc,
                "description": str(row.get("description", ""))[:1500],
                "url": url,
            })

        time.sleep(3)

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
