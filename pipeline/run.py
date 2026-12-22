"""
Run the whole pipeline: scraped ads -> clean -> skills -> dashboard data.

Run from the project folder:
    python -m pipeline.run              JobBERT + ESCO (falls back to keywords if ESCO isn't downloaded)
    python -m pipeline.run --keywords   the simple keyword method only (fast, no models)

Reads   data/raw/naukri/search_*.csv   (written by the scraper notebook)
Writes  data/jobs.csv                  one row per job ad
        data/job_skills.csv            one row per (job ad, skill)
        data/unlinked_spans.csv        spans the models found but couldn't link to ESCO (for review)

The dashboard picks up the new files automatically.
"""

import argparse
from pathlib import Path

import pandas as pd

from pipeline import esco, naukri
from pipeline.skills import extract_skills

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def main(keywords_only=False):
    print("1. Loading scraped Naukri ads ...")
    raw = naukri.load_raw()

    print("2. Cleaning ...")
    jobs, report = naukri.clean(raw)
    for step, count in report.items():
        print(f"   {step}: {count}")
    if jobs.empty:
        print("No jobs to process. Run the scraper first.")
        return

    use_models = not keywords_only and esco.esco_available()
    if not keywords_only and not use_models:
        print("   ESCO not found in data/esco/ - using the keyword method instead.")
        print("   Download ESCO v1.2 (English, CSV) from https://esco.ec.europa.eu/en/use-esco/download")

    if use_models:
        job_skills, unlinked = extract_with_models(jobs)
    else:
        job_skills, unlinked = extract_with_keywords(jobs), None

    print(f"   {len(job_skills)} skill mentions, {job_skills['skill'].nunique()} distinct skills")
    print("   by method:", job_skills["method"].value_counts().to_dict())
    print("   occupations by method:", jobs["occupation_method"].value_counts().to_dict())

    unknown = sorted(set(jobs.loc[jobs["state"] == "Unknown", "all_cities"]))
    if unknown:
        print(f"   Cities with no known state (add them to pipeline/locations.py): {unknown}")

    print("4. Saving ...")
    save_csv(jobs, DATA_DIR / "jobs.csv")
    save_csv(job_skills, DATA_DIR / "job_skills.csv")
    if unlinked is not None:
        save_csv(unlinked, DATA_DIR / "unlinked_spans.csv")
        print(f"   {len(unlinked)} spans could not be linked to ESCO -> data/unlinked_spans.csv")
    print(f"   {len(jobs)} jobs, {len(job_skills)} skills saved in {DATA_DIR}")
    print("Done. Refresh the dashboard.")


def extract_with_models(jobs):
    from pipeline.extract import SkillExtractor
    from pipeline.linking import EscoLinker
    from pipeline.occupations import OCCUPATION_LINK_THRESHOLD, classify_titles_with_esco

    print("3. Extracting skills with JobBERT + ESCO ...")
    extractor = SkillExtractor()
    job_skills, unlinked = extractor.extract(jobs)

    print("   Matching job titles to ESCO occupations ...")
    occupations = esco.load_occupations()
    linker = EscoLinker(occupations, "occupations", OCCUPATION_LINK_THRESHOLD)
    results = classify_titles_with_esco(list(jobs["title"]), linker, occupations, list(jobs["search_keyword"]))
    jobs["occupation"], jobs["occupation_group"], jobs["isco_code"], jobs["occupation_method"] = zip(*results)
    return job_skills, unlinked


def extract_with_keywords(jobs):
    print("3. Extracting skills with keywords ...")
    rows = []
    for job in jobs.to_dict("records"):
        rows.extend(extract_skills(job))
    jobs["isco_code"] = ""
    jobs["occupation_method"] = "rules"
    return pd.DataFrame(rows, columns=["job_id", "skill", "skill_type", "method"])


def save_csv(frame, path):
    """Write to a temporary file first, so the dashboard never reads a half-written file."""
    temporary = path.with_suffix(".tmp")
    frame.to_csv(temporary, index=False, encoding="utf-8")
    temporary.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Turn scraped job ads into dashboard data.")
    parser.add_argument("--keywords", action="store_true", help="use the simple keyword method only")
    main(keywords_only=parser.parse_args().keywords)
