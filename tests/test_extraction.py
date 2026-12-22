"""
Tests for skill extraction v2 (ESCO dictionary, JobBERT, linking).

They use a tiny ESCO sample in tests/fixtures/esco/ (same columns as the real
download). Tests that need the downloaded models are skipped if they can't load.
"""

from pathlib import Path

import pandas as pd
import pytest

from pipeline import esco
from pipeline.extract import one_row_per_skill
from pipeline.occupations import clean_title

FIXTURE = Path(__file__).parent / "fixtures" / "esco"


@pytest.fixture
def sample_esco(monkeypatch, tmp_path):
    monkeypatch.setattr(esco, "ESCO_DIR", FIXTURE)
    monkeypatch.setattr(esco, "CACHE_DIR", tmp_path / "cache")


# --- ESCO loading ----------------------------------------------------------

def test_skill_types_come_from_esco_collections(sample_esco):
    skills = esco.load_skills().set_index("label")
    assert skills.loc["Python (computer programming)", "skill_type"] == "Digital"
    assert skills.loc["work in teams", "skill_type"] == "Transversal"
    assert skills.loc["machine learning", "skill_type"] == "Technical"
    assert skills.loc["machine learning", "alt_labels"] == ["ML", "machine learning techniques"]


def test_occupation_group_from_isco_code(sample_esco):
    occupations = esco.load_occupations().set_index("label")
    assert occupations.loc["data scientist", "isco_code"] == "2511"
    assert occupations.loc["data scientist", "occupation_group"] == "Professionals"


# --- dictionary baseline ---------------------------------------------------

def test_dictionary_matches_lemmatised_labels_longest_first(sample_esco):
    pytest.importorskip("spacy")
    try:
        nlp = esco.load_spacy()
    except OSError:
        pytest.skip("spaCy model en_core_web_sm not installed")
    skills = esco.load_skills()
    matcher = esco.DictionaryMatcher(skills, nlp)

    found = {skills.iloc[row]["label"] for _, row in
             matcher.find("Managed data pipelines with Python and machine learning; teamwork")}
    # "Managed data pipelines" matches the lemmatised alt-label "managing data pipelines"
    assert found == {"manage data pipelines", "Python (computer programming)", "machine learning", "work in teams"}


# --- JobBERT ---------------------------------------------------------------

def test_jobbert_finds_spans_in_a_job_ad():
    pytest.importorskip("transformers")
    from pipeline.jobbert import JobBert
    try:
        model = JobBert("knowledge")
    except OSError:
        pytest.skip("JobBERT model not downloaded and no internet")
    spans = [span for span, _ in model.find_spans(
        "Strong experience with Python, SQL and machine learning frameworks such as PyTorch.")]
    assert "Python" in spans
    assert all(0 < confidence <= 1 for _, confidence in model.find_spans("Knowledge of SQL"))


# --- small helpers ---------------------------------------------------------

def test_clean_title_removes_noise():
    assert clean_title("Gen AI Engineer || HCLTech || Noida/Pune") == "Gen AI Engineer"
    assert clean_title("Walk-in || Gen AI Engineer") == ""          # nothing left after "||" -> caller falls back
    assert clean_title("Sr. Gen AI Engineer (7+ Years)") == "Gen AI Engineer"
    assert clean_title("Immediate Hiring - RAG Engineer") == "RAG Engineer"


def test_each_skill_kept_once_from_the_most_trusted_method():
    rows = pd.DataFrame([
        {"job_id": "1", "skill": "machine learning", "skill_type": "Technical", "method": "jobbert_knowledge",
         "esco_uri": "u", "span": "ML", "confidence": 0.9},
        {"job_id": "1", "skill": "machine learning", "skill_type": "Technical", "method": "esco_dictionary",
         "esco_uri": "u", "span": "machine learning", "confidence": 1.0},
    ])
    kept = one_row_per_skill(rows)
    assert list(kept["method"]) == ["esco_dictionary"]
