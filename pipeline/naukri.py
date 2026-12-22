"""
Naukri source: load the scraped CSVs and clean them.

This is the Naukri-specific filter step. It
  - combines every scrape and removes duplicate ads
  - drops ads that are broken or irrelevant (no title, outside India)
  - strips emails / phone numbers (no personal data is stored)
  - turns text fields into numbers ("5-10 Yrs" -> 5 and 10)
"""

import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from pipeline.locations import REMOTE, parse_location
from pipeline.occupations import classify_title

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "naukri"

# Places that mean the job is not in India
OUTSIDE_INDIA = {
    "germany", "usa", "united states", "uk", "united kingdom", "canada", "australia",
    "singapore", "dubai", "uae", "united arab emirates", "saudi arabia", "qatar",
    "netherlands", "france", "ireland", "japan",
}


def load_raw(raw_dir=RAW_DIR):
    """Read every scraped CSV (search_*.csv) into one table."""
    files = sorted(Path(raw_dir).glob("search_*.csv"))
    if not files:
        return pd.DataFrame()
    # dtype=str keeps job ids like "061125018030" exactly as they are
    return pd.concat([pd.read_csv(file, dtype=str) for file in files], ignore_index=True)


def clean(raw):
    """Return (jobs table, report of what was dropped)."""
    report = {"raw rows": len(raw)}
    if raw.empty:
        return pd.DataFrame(), report

    jobs = raw.dropna(subset=["job_id", "title"]).copy()
    report["dropped: no id or title"] = len(raw) - len(jobs)

    # The same ad appears in several scrapes - keep the newest copy.
    before = len(jobs)
    jobs = jobs.sort_values("scraped_on").drop_duplicates(subset="job_id", keep="last")
    report["dropped: duplicates"] = before - len(jobs)

    rows = [clean_row(row) for row in jobs.to_dict("records")]
    cleaned = pd.DataFrame([row for row in rows if row is not None])
    report["dropped: outside India"] = len(rows) - len(cleaned)
    report["jobs kept"] = len(cleaned)
    return cleaned, report


def clean_row(row):
    """Clean one ad. Returns None if the ad should be dropped."""
    # Empty cells come out of pandas as NaN - turn them into "" first.
    row = {key: ("" if pd.isna(value) else value) for key, value in row.items()}

    work_mode, cities, states = parse_location(row.get("location"))
    if cities and all(city.lower() in OUTSIDE_INDIA for city in cities):
        return None

    if work_mode == REMOTE:
        state = REMOTE
    elif not cities:
        state = "Not stated"
    else:
        state = states[0] if states else "Unknown"   # first listed location

    experience_min, experience_max = parse_experience(row.get("experience"))
    salary_min, salary_max = parse_salary(row.get("salary"))
    occupation, occupation_group = classify_title(row["title"], row.get("search_keyword"))

    return {
        "job_id": row["job_id"],
        "source": row.get("source", "naukri"),
        "posted_date": row.get("posted_date_approx") or posted_date(row.get("posted"), row.get("scraped_on")),
        "title": remove_personal_data(row["title"]),
        "company": row.get("company") or "Not disclosed",
        "occupation": occupation,
        "occupation_group": occupation_group,
        "state": state,
        "city": cities[0] if cities else work_mode,
        "all_cities": "; ".join(cities),
        "all_states": "; ".join(states),
        "work_mode": work_mode,
        "experience_years": experience_min,
        "experience_max_years": experience_max,
        "salary_min_lpa": salary_min,
        "salary_max_lpa": salary_max,
        "short_description": remove_personal_data(row.get("short_description")),
        "tags": row.get("tags") or "",
        "url": row.get("url"),
        "search_keyword": row.get("search_keyword"),
        "scraped_on": row.get("scraped_on"),
    }


# ---------------------------------------------------------------------------
# Field parsers
# ---------------------------------------------------------------------------

def parse_experience(text):
    """'5-10 Yrs' -> (5, 10), '2 Yrs' -> (2, 2), missing -> (None, None)"""
    numbers = [int(n) for n in re.findall(r"\d+", str(text or ""))]
    if not numbers:
        return None, None
    return numbers[0], numbers[-1]


def parse_salary(text):
    """'20-27.5 Lacs PA' -> (20.0, 27.5) in lakh per annum. Not disclosed -> (None, None)"""
    text = str(text or "")
    if "lac" not in text.lower():
        return None, None
    numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))]
    if not numbers:
        return None, None
    return numbers[0], numbers[-1]


def posted_date(posted, scraped_on):
    """'2 weeks ago' scraped on 2026-11-26 -> '2026-11-12' (approximate)"""
    scraped = date.fromisoformat(scraped_on) if scraped_on else date.today()
    text = str(posted or "").lower()
    number = re.search(r"\d+", text)
    days = int(number.group()) if number else 0
    if "week" in text:
        days *= 7
    elif "month" in text:
        days *= 30
    return (scraped - timedelta(days=days)).isoformat()


def remove_personal_data(text):
    """Replace email addresses and phone numbers."""
    text = str(text or "")
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email removed]", text)
    text = re.sub(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b", "[phone removed]", text)
    return text
