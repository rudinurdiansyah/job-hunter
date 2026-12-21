import hashlib
import os
import re
import time
import requests
from jobspy import scrape_jobs

# (job title, location, country, abroad?)
SEARCHES = [
    # Indonesia: all cities
    ("HR Generalist", "Indonesia", "Indonesia", False),
    ("HR Supervisor", "Indonesia", "Indonesia", False),
    ("HR Operations", "Indonesia", "Indonesia", False),
    ("HR Manager", "Indonesia", "Indonesia", False),
    ("HR Business Partner", "Indonesia", "Indonesia", False),
    ("HRD", "Indonesia", "Indonesia", False),
    ("Payroll Specialist", "Indonesia", "Indonesia", False),
    ("HRIS", "Indonesia", "Indonesia", False),
    ("People Operations", "Indonesia", "Indonesia", False),
    ("Compensation and Benefits", "Indonesia", "Indonesia", False),
    ("Talent Acquisition", "Indonesia", "Indonesia", False),
    ("Recruiter", "Indonesia", "Indonesia", False),
    ("Learning and Development", "Indonesia", "Indonesia", False),
    ("Employee Relations", "Indonesia", "Indonesia", False),
    ("Talent Management", "Indonesia", "Indonesia", False),
    ("Human Resources", "Indonesia", "Indonesia", False),
    ("Human Resources", "Bali", "Indonesia", False),
    ("HR Supervisor", "Bali", "Indonesia", False),
    ("HR Manager", "Bali", "Indonesia", False),
    ("Management Trainee", "Indonesia", "Indonesia", False),
    ("Management Trainee HR", "Indonesia", "Indonesia", False),
    ("Officer Development Program", "Indonesia", "Indonesia", False),
    ("Management Associate", "Indonesia", "Indonesia", False),
    ("Leadership Development Program", "Indonesia", "Indonesia", False),
    # Abroad: only kept if the job mentions visa / relocation support
    ("HR Manager visa sponsorship", "Singapore", "Singapore", True),
    ("HRIS visa sponsorship", "Singapore", "Singapore", True),
    ("HR Manager visa sponsorship", "Dubai", "United Arab Emirates", True),
    ("HR Manager visa sponsorship", "Australia", "Australia", True),
    ("HR Manager visa sponsorship", "Netherlands", "Netherlands", True),
]

# Seek (JobStreet) only filters by whole days, so it gets a wider window.
SITE_GROUPS = [
    (["linkedin", "indeed"], 4),
    (["seek"], 48),
]

PROXIES = [p.strip() for p in os.environ.get("PROXIES", "").split(",") if p.strip()] or None

VISA_RE = re.compile(
    r"visa sponsor|sponsorship|sponsor (a )?(work )?visa|relocation (package|assistance|support)"
    r"|work permit|visa support|we sponsor",
    re.I,
)
NO_VISA_RE = re.compile(
    r"no (visa )?sponsorship|not (able|eligible) to sponsor|unable to sponsor|without sponsorship"
    r"|not (offer|provide) (visa )?sponsorship|cannot sponsor|will not sponsor",
    re.I,
)


def clean_url(u):
    return u.split("?")[0].rstrip("/")


def norm(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())

def fetch(term, location, country, abroad):
    frames = []
    for sites, hours in SITE_GROUPS:
        try:
            df = scrape_jobs(
                site_name=sites,
                search_term=term,
                location=location,
                results_wanted=20,
                hours_old=48 if abroad else hours,
                country_indeed=country,
                linkedin_fetch_description=abroad,
                proxies=PROXIES,
            )
        except Exception as e:
            print(f"Search failed ({term} / {location} / {sites}): {e}")
            continue

        errs = df.attrs.get("errors") if df is not None else None
        if errs:
            print(f"  Site errors ({term} / {location}): {errs}")
        if df is not None and not df.empty:
            frames.append(df)
    return frames


def run():
    all_jobs = []
    seen_urls = set()
    seen_keys = set()
    raw_count = {}
    kept_count = {}

    for term, location, country, abroad in SEARCHES:
        for df in fetch(term, location, country, abroad):
            for s, n in df["site"].value_counts().items():
                raw_count[s] = raw_count.get(s, 0) + int(n)

            df = df.fillna("")
            for _, row in df.iterrows():
                url = clean_url(str(row.get("job_url", "")).strip())
                title = str(row.get("title", "")).strip()
                company = str(row.get("company", "")).strip()
                loc = str(row.get("location", location)).strip()
                desc = str(row.get("description", ""))

                if abroad:
                    if not VISA_RE.search(desc) or NO_VISA_RE.search(desc):
                        continue

                key = norm(company) + "|" + norm(title) + "|" + norm(loc)
                if not url or not title or url in seen_urls or key in seen_keys:
                    continue
                seen_urls.add(url)
                seen_keys.add(key)

                site = str(row.get("site", "jobspy")).capitalize()
                if site.lower() == "seek":
                    site = "JobStreet"
                kept_count[site] = kept_count.get(site, 0) + 1

                uid = hashlib.md5(url.encode("utf-8")).hexdigest()[:12]
                all_jobs.append({
                    "id": f"spy-{uid}",
                    "source": f"JobSpy / {site}" + (" (Abroad-Visa)" if abroad else ""),
                    "title": title,
                    "company": company,
                    "details": loc,
                    "description": desc[:1500],
                    "url": url,
                    "abroad": abroad,
                    "visa": abroad,
                })

        time.sleep(4)

    print("Raw jobs per site:", raw_count)
    print("Kept (unique) per site:", kept_count)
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
