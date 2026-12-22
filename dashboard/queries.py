"""
Everything that reads or summarises the job data lives here.

The dashboard works with two tables:
    jobs    one row per job posting
    skills  one row per (job_id, skill) pair

Each function takes already-filtered tables and returns a small pandas
DataFrame that a chart or table can show directly.
"""

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent.parent / "data"

# Values for the "Period" filter: (value in the URL, label shown to the user)
PERIODS = [
    ("all", "All time"),
    ("12", "Last 12 months"),
    ("6", "Last 6 months"),
    ("3", "Last 3 months"),
]

# A week is only drawn on the trend charts if it has at least this many ads,
# posted on at least this many different days. Leaves out half-scraped weeks.
MIN_ADS_PER_WEEK = 30
MIN_DAYS_PER_WEEK = 5

SKILL_TYPES = ["Technical", "Digital", "Transversal"]


# ---------------------------------------------------------------------------
# Loading and filtering
# ---------------------------------------------------------------------------

JOBS_FILE = DATA_DIR / "jobs.csv"
SKILLS_FILE = DATA_DIR / "job_skills.csv"

# The last data we read, and the file times it was read at.
_cache = {"file_times": None, "jobs": None, "skills": None}


def load_data():
    """Return (jobs, skills). The CSVs are re-read only when the pipeline has
    written new ones, so a pipeline run shows up on the next page refresh."""
    if not JOBS_FILE.exists() or not SKILLS_FILE.exists():
        return empty_data()

    file_times = (JOBS_FILE.stat().st_mtime, SKILLS_FILE.stat().st_mtime)
    if _cache["file_times"] != file_times:
        # dtype=str keeps job ids like "061125018030" exactly as they are
        jobs = pd.read_csv(JOBS_FILE, dtype={"job_id": str}, parse_dates=["posted_date"])
        skills = pd.read_csv(SKILLS_FILE, dtype={"job_id": str})
        jobs["week"] = week_start(jobs["posted_date"])
        _cache.update(file_times=file_times, jobs=jobs, skills=skills)
    return _cache["jobs"], _cache["skills"]


def week_start(dates):
    """First day of each ad's week, counting back in 7-day steps from the newest ad.

    Newest ad 21 Dec:  15-21 Dec -> 15 Dec,  8-14 Dec -> 8 Dec, ...
    Calendar weeks would leave a nearly empty last week whenever the scrape
    isn't on a Sunday. Incomplete weeks get no value, so charts skip them.
    """
    newest = dates.max()
    weeks_back = (newest - dates).dt.days // 7
    weeks = newest - pd.to_timedelta(weeks_back * 7 + 6, unit="D")
    ads = dates.groupby(weeks).transform("size")
    days = dates.groupby(weeks).transform("nunique")
    return weeks.where((ads >= MIN_ADS_PER_WEEK) & (days >= MIN_DAYS_PER_WEEK))


def empty_data():
    """Used before the pipeline has run for the first time."""
    jobs = pd.DataFrame(columns=[
        "job_id", "source", "posted_date", "week", "title", "company", "occupation",
        "occupation_group", "state", "experience_years", "salary_min_lpa",
    ])
    jobs["posted_date"] = pd.to_datetime(jobs["posted_date"])
    skills = pd.DataFrame(columns=["job_id", "skill", "skill_type", "method"])
    return jobs, skills


def data_summary(jobs):
    """One line for the page footer: where the data comes from and how fresh it is."""
    if jobs.empty:
        return "No data yet - run the scraper, then: python -m pipeline.run"
    sources = ", ".join(sorted(jobs["source"].str.title().unique()))
    latest = jobs["scraped_on"].max() if "scraped_on" in jobs else "?"
    return f"{len(jobs):,} job ads from {sources}, last scraped {latest}"


def read_filters(args):
    """Read the filter values from the URL (?source=...&state=...)."""
    return {
        "source": args.get("source", ""),
        "state": args.get("state", ""),
        "occupation_group": args.get("occupation_group", ""),
        "period": args.get("period", "all"),
    }


def apply_filters(jobs, skills, filters, ignore=()):
    """Keep only the postings that match the filters.

    `ignore` lists filters to skip, e.g. the Regions page ignores the
    global state filter because it has its own state picker.
    """
    for column in ["source", "state", "occupation_group"]:
        value = filters[column]
        if value and column not in ignore:
            jobs = jobs[jobs[column] == value]

    if filters["period"] != "all" and not jobs.empty:
        months = int(filters["period"])
        cutoff = jobs["posted_date"].max() - pd.DateOffset(months=months)
        jobs = jobs[jobs["posted_date"] > cutoff]

    skills = skills[skills["job_id"].isin(jobs["job_id"])]
    return jobs, skills


def filter_options(jobs):
    """The choices shown in each filter drop-down."""
    return {
        "source": sorted(jobs["source"].unique()),
        "state": sorted(jobs["state"].unique()),
        "occupation_group": sorted(jobs["occupation_group"].unique()),
        "period": PERIODS,
    }


# ---------------------------------------------------------------------------
# Summaries used by the pages
# ---------------------------------------------------------------------------

def headline_numbers(jobs, skills):
    """The numbers shown in the tiles at the top of the overview page."""
    if jobs.empty:
        return {"postings": 0, "skills": 0, "employers": 0, "skills_per_posting": 0}
    return {
        "postings": len(jobs),
        "skills": skills["skill"].nunique(),
        "employers": jobs["company"].nunique(),
        "skills_per_posting": round(len(skills) / len(jobs), 1),
    }


def top_skills(jobs, skills, n=15, skill_type=None):
    """Most requested skills, with the % of postings that mention each one."""
    if skill_type:
        skills = skills[skills["skill_type"] == skill_type]
    counts = skills.groupby("skill")["job_id"].nunique().nlargest(n)
    return pd.DataFrame({
        "skill": counts.index,
        "postings": counts.values,
        "share": (counts.values / max(len(jobs), 1) * 100).round(1),
    })


def postings_by(jobs, column, n=15):
    """Number of postings for each value of `column` (state, sector, ...)."""
    counts = jobs[column].value_counts().head(n)
    return pd.DataFrame({column: counts.index, "postings": counts.values})


def postings_per_week(jobs):
    counts = jobs.groupby("week").size()
    return pd.DataFrame({"week": counts.index, "postings": counts.values})


def skill_trend(jobs, skills, skill):
    """For each week: % of that week's postings that mention `skill`."""
    jobs_with_skill = skills.loc[skills["skill"] == skill, "job_id"]
    weekly = jobs.groupby("week").agg(
        total=("job_id", "size"),
        with_skill=("job_id", lambda ids: ids.isin(jobs_with_skill).sum()),
    )
    weekly["share"] = (weekly["with_skill"] / weekly["total"] * 100).round(1)
    return weekly.reset_index()


def skill_breakdown(jobs, skills, skill, column, n=10):
    """Where is `skill` asked for? Postings mentioning it, per `column`."""
    jobs_with_skill = jobs[jobs["job_id"].isin(skills.loc[skills["skill"] == skill, "job_id"])]
    return postings_by(jobs_with_skill, column, n)


def skills_asked_together(skills, skill, n=10):
    """Skills that most often appear in the same postings as `skill`."""
    job_ids = skills.loc[skills["skill"] == skill, "job_id"]
    others = skills[skills["job_id"].isin(job_ids) & (skills["skill"] != skill)]
    counts = others["skill"].value_counts().head(n)
    return pd.DataFrame({
        "skill": counts.index,
        "share": (counts.values / max(len(job_ids), 1) * 100).round(1),
    })


def compare_skills(region_jobs, region_skills, all_jobs, all_skills, n=12):
    """Top skills in one region next to the same skills across India."""
    region = top_skills(region_jobs, region_skills, n)
    national = top_skills(all_jobs, all_skills, n=1000).set_index("skill")["share"]
    region["india_share"] = region["skill"].map(national).fillna(0)
    return region


def skill_share_by_state(jobs, skills, n_skills=12, n_states=10):
    """Grid of: % of each state's postings that mention each top skill."""
    top = top_skills(jobs, skills, n_skills)["skill"]
    states = jobs["state"].value_counts().head(n_states).index

    merged = skills[skills["skill"].isin(top)].merge(jobs[["job_id", "state"]], on="job_id")
    counts = merged.groupby(["skill", "state"])["job_id"].nunique().unstack(fill_value=0)
    totals = jobs["state"].value_counts()
    share = (counts / totals * 100).round(1)
    return share.reindex(index=top, columns=states).fillna(0)
