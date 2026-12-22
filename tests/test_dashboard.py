"""
Every dashboard page should load - with data, and before the pipeline has ever run.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dashboard"))

import app as dashboard   # noqa: E402  (dashboard/app.py)
import queries            # noqa: E402

PAGES = ["/", "/skills", "/occupations", "/regions", "/data",
         "/download/jobs.csv", "/download/job_skills.csv",
         "/?state=Karnataka&period=3", "/skills?skill=Python"]


@pytest.fixture
def client():
    return dashboard.app.test_client()


@pytest.mark.parametrize("url", PAGES)
def test_pages_load_with_pipeline_data(client, url):
    assert client.get(url).status_code == 200


@pytest.mark.parametrize("url", PAGES)
def test_pages_load_before_first_pipeline_run(client, url, monkeypatch, tmp_path):
    monkeypatch.setattr(queries, "JOBS_FILE", tmp_path / "missing.csv")
    assert client.get(url).status_code == 200


def test_job_titles_link_to_the_original_ad(client):
    page = client.get("/data").get_data(as_text=True)
    first_url = queries.load_data()[0]["url"].iloc[0]
    assert f'<a href="{first_url}" target="_blank"' in page


def test_weeks_count_back_from_the_newest_ad():
    dates = pd.Series(pd.date_range("2026-12-08", "2026-12-21").repeat(5))
    weeks = queries.week_start(dates)
    assert weeks.value_counts().to_dict() == {pd.Timestamp("2026-12-15"): 35, pd.Timestamp("2026-12-08"): 35}


def test_incomplete_weeks_are_left_out():
    full_week = pd.Series(pd.date_range("2026-12-15", "2026-12-21").repeat(5))
    three_days = pd.Series(pd.date_range("2026-12-12", "2026-12-14").repeat(50))   # many ads, few days
    weeks = queries.week_start(pd.concat([full_week, three_days], ignore_index=True))
    assert weeks.dropna().unique().tolist() == [pd.Timestamp("2026-12-15")]
    assert weeks.isna().sum() == 150


def test_skill_trend_is_a_share_of_each_week():
    jobs = pd.DataFrame({"job_id": list("abcd"), "week": pd.to_datetime(["2026-12-08"] * 2 + ["2026-12-15"] * 2)})
    skills = pd.DataFrame({"job_id": ["a", "c", "d"], "skill": ["SQL"] * 3})
    assert queries.skill_trend(jobs, skills, "SQL")["share"].tolist() == [50.0, 100.0]
