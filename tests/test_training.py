"""
Tests for preparing the training data and reading the hand-made labels.
"""

import random

import pandas as pd
import pytest

from training.check_labels import read_answer, read_labels, read_marks, split_of
from training.prepare import esco_pairs, save_for_labelling, with_job

OPTIONS = ["civil law", "civil engineering", ""]
NAMES = {"machine learning": "machine learning"}


def test_answers():
    assert read_answer("2", OPTIONS, NAMES) == ["civil engineering"]
    assert read_answer("1, 2", OPTIONS, NAMES) == ["civil law", "civil engineering"]
    assert read_answer("2.0", OPTIONS, NAMES) == ["civil engineering"]       # Excel may add ".0"
    assert read_answer("0", OPTIONS, NAMES) == []                            # no ESCO skill
    assert read_answer("Machine Learning", OPTIONS, NAMES) == ["machine learning"]
    assert read_answer("?", OPTIONS, NAMES) is None and read_answer("", OPTIONS, NAMES) is None


@pytest.mark.parametrize("answer", ["3", "9", "engineering"])                # empty option, no such option, not in ESCO
def test_wrong_answers_are_reported(answer):
    with pytest.raises(ValueError):
        read_answer(answer, OPTIONS, NAMES)


def test_marks_become_word_tags():
    row = read_marks("Know {{MS Excel}} and [[lead a team]].")
    assert row["tokens"] == ["Know", "MS", "Excel", "and", "lead", "a", "team", "."]
    assert row["tags_knowledge"] == ["O", "B", "I", "O", "O", "O", "O", "O"]
    assert row["tags_skill"] == ["O", "O", "O", "O", "B", "I", "I", "O"]


def test_unclosed_mark_is_reported():
    with pytest.raises(ValueError):
        read_marks("Know {{Excel and SQL")


def test_split_never_changes():
    assert split_of("civil") == split_of("civil")
    assert {split_of(str(i)) for i in range(100)} == {"train", "validation", "test"}


def test_reads_files_saved_by_excel(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_bytes("answer;text\n2;caf\xe9 manager\n".encode("cp1252"))
    assert read_labels(path).to_dict("records") == [{"answer": "2", "text": "café manager"}]


def test_labels_are_never_overwritten(tmp_path):
    path = tmp_path / "label_skills.csv"
    path.write_text("my labels")
    save_for_labelling(pd.DataFrame({"answer": [""]}), path)
    assert path.read_text() == "my labels"


def test_pairs_use_the_job_to_explain_single_words():
    skills = pd.DataFrame([
        {"uri": "s1", "label": "civil engineering", "alt_labels": ["construction engineering"], "esco_type": "knowledge"},
        {"uri": "s2", "label": "read plans", "alt_labels": [], "esco_type": "skill/competence"}])
    occupations = pd.DataFrame([{"uri": "o1", "label": "civil engineer", "alt_labels": []}])
    relations = pd.DataFrame([{"occupationUri": "o1", "skillUri": "s1"}, {"occupationUri": "o1", "skillUri": "s2"}])
    pairs = esco_pairs(skills, occupations, relations, random.Random(1))

    assert ("construction engineering", "civil engineering", "name") in set(pairs.itertuples(index=False, name=None))
    word = pairs[pairs["kind"] == "word"].iloc[0]
    assert word["text"] in (with_job("civil", "Civil Engineer"), with_job("engineering", "Civil Engineer"))
    assert word["skill"] == "civil engineering"


def test_pipeline_formats_text_like_the_training_data():
    from pipeline.extract import with_job as pipeline_with_job
    from training.prepare import with_job as training_with_job
    for text, job in [("Civil", "Civil Engineer"), (" SQL ", ""), ("BEd", None)]:
        assert pipeline_with_job(text, job) == training_with_job(text, job)


def test_original_linker_is_used_without_the_trained_folder(tmp_path):
    from pipeline.extract import SKILL_LINK_THRESHOLD, linker_choice
    from pipeline.linking import EMBEDDING_MODEL
    assert linker_choice(tmp_path) == (EMBEDDING_MODEL, SKILL_LINK_THRESHOLD, False)
    (tmp_path / "linker_settings.json").write_text('{"best_input": "query", "threshold": 0.79}')
    assert linker_choice(tmp_path) == (str(tmp_path), 0.79, True)
