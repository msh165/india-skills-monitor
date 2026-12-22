"""
Tests for the pipeline steps.  Run from the project folder:  pytest
"""

import pandas as pd

from pipeline.locations import parse_location
from pipeline.naukri import clean, parse_experience, parse_salary, posted_date, remove_personal_data
from pipeline.occupations import classify_title
from pipeline.skills import extract_skills, skills_from_tags, skills_from_text


# --- locations -------------------------------------------------------------

def test_hybrid_location_with_several_cities():
    assert parse_location("Hybrid - Noida, Pune, Mumbai (All Areas)") == (
        "Hybrid", ["Noida", "Pune", "Mumbai"], ["Uttar Pradesh", "Maharashtra"])


def test_remote_and_missing_location():
    assert parse_location("Remote") == ("Remote", [], [])
    assert parse_location("") == ("Not stated", [], [])


def test_city_names_are_tidied():
    assert parse_location("Bengaluru(JP Nagar), Delhi / NCR")[1:] == (["Bengaluru", "Delhi NCR"], ["Karnataka", "Delhi"])


def test_smaller_places_and_state_names():
    assert parse_location("Bhiwadi, karnataka")[2] == ["Rajasthan", "Karnataka"]
    assert parse_location("Hybrid") == ("Hybrid", [], [])
    assert parse_location("Nagar")[2] == []      # several states have a Nagar


# --- field parsers ---------------------------------------------------------

def test_parse_experience():
    assert parse_experience("5-10 Yrs") == (5, 10)
    assert parse_experience("") == (None, None)


def test_parse_salary():
    assert parse_salary("20-27.5 Lacs PA") == (20.0, 27.5)
    assert parse_salary("Not disclosed") == (None, None)


def test_posted_date():
    assert posted_date("2 weeks ago", "2026-11-26") == "2026-11-12"
    assert posted_date("Just now", "2026-11-26") == "2026-11-26"


def test_personal_data_is_removed():
    text = remove_personal_data("Mail hr@example.com or call +91 9876543210")
    assert "example.com" not in text and "9876543210" not in text


# --- occupations -----------------------------------------------------------

def test_classify_title():
    assert classify_title("Sr. Gen AI Architect") == ("Solution / AI Architect", "Professionals")
    assert classify_title("Gen AI Developer_ IRIS Software") == ("AI / Software Engineer", "Professionals")
    assert classify_title("AI Video Editor Intern")[0] == "Content Creator / Video Editor"
    assert classify_title("Gen AI") == ("AI / Software Engineer", "Professionals")
    assert classify_title("Walk-in || Required Female Staff Nurse- Pune")[0] == "Nurse"
    assert classify_title("Any Fresher") == ("Unclassified", "Not classified")
    assert classify_title("Any Fresher", "data entry operator") == ("Data Entry Operator", "Clerical Support Workers")


def test_every_search_keyword_has_an_occupation():
    import glob, re
    keywords = {re.search(r"search_(.+)_last30days", f).group(1).replace("-", " ")
                for f in glob.glob("data/raw/naukri/*last30days*.csv")}
    assert not [k for k in keywords if classify_title(k)[1] == "Not classified"]


# --- skills ----------------------------------------------------------------

def test_tag_noise_is_dropped_and_spellings_merged():
    tags = "Gen, Machine, generative ai, genai, Python, AWS, Intelligence, .NET"
    assert skills_from_tags(tags) == ["Generative AI", "Python", "AWS", ".NET"]


def test_skills_found_in_text_match_whole_words_only():
    found = skills_from_text("Hands-on with RAG pipelines, Python and Tally; storage experience")
    assert set(found) == {"RAG", "Python", "Tally ERP"}     # not "rag" inside "storage"


def test_each_skill_counted_once_per_ad():
    job = {"job_id": "1", "title": "Python Developer", "short_description": "Python, SQL", "tags": "Python"}
    rows = extract_skills(job)
    assert [(r["skill"], r["method"]) for r in rows] == [("Python", "tag"), ("SQL", "text")]
    assert {r["skill_type"] for r in rows} == {"Digital"}


# --- whole cleaning step ---------------------------------------------------

def test_clean_drops_duplicates_and_jobs_outside_india():
    raw = pd.DataFrame([
        {"job_id": "001", "title": "Gen AI Engineer", "location": "Noida", "scraped_on": "2026-11-20",
         "posted": "1 day ago", "experience": "2-5 Yrs", "salary": None, "tags": "Python"},
        {"job_id": "001", "title": "Gen AI Engineer", "location": "Noida", "scraped_on": "2026-11-26",
         "posted": "1 day ago", "experience": "2-5 Yrs", "salary": None, "tags": "Python"},
        {"job_id": "002", "title": "AI Engineer", "location": "Germany", "scraped_on": "2026-11-26",
         "posted": "1 day ago", "experience": "2-5 Yrs", "salary": None, "tags": "Python"},
    ])
    jobs, report = clean(raw)

    assert list(jobs["job_id"]) == ["001"]
    assert jobs.iloc[0]["scraped_on"] == "2026-11-26"        # newest copy kept
    assert jobs.iloc[0]["state"] == "Uttar Pradesh"
    assert report["dropped: duplicates"] == 1
    assert report["dropped: outside India"] == 1
