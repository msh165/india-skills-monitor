"""
Step 2 of training: check your labels and pack everything for Google Colab.

Run from the project folder:
    python -m training.check_labels

Reads   data/training/label_skills.csv, label_sentences.csv   (filled in by you)
Writes  data/training/colab_upload.zip                        (upload this one file to Colab)

You can run it as often as you like, also halfway through, to see your progress.
"""

import hashlib
import json
import re
import zipfile

import pandas as pd

from training.prepare import OPTIONS, TRAINING_DIR, with_job

NO_MATCH = "0"      # answer for "ESCO has no skill for this"
MARKS = re.compile(r"\[\[(.+?)\]\]|\{\{(.+?)\}\}")     # [[a skill]] or {{knowledge}}
WORDS = re.compile(r"[\w][\w+#.]*[\w+#]|[\w]|[^\w\s]")  # same words as pipeline/jobbert.py


def read_labels(path):
    """Excel may save CSVs in another encoding or with semicolons - accept those too."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding, sep=None, engine="python",
                               keep_default_na=False)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Can't read {path.name}. In Excel, save it as 'CSV UTF-8'.")


def split_of(text):
    """Always the same split for the same text: half test, 20% validation, 30% train."""
    number = int(hashlib.md5(text.encode()).hexdigest(), 16) % 10
    return "test" if number < 5 else "validation" if number < 7 else "train"


def read_answer(answer, options, skill_names):
    """'2' -> [option 2], '2,5' -> both are right, '0' -> [], 'machine learning' -> that skill.
    Not answered ('' or '?') -> None. Raises ValueError if it can't be understood."""
    answer = answer.strip()
    if answer in ("", "?"):
        return None
    if answer.lower() in skill_names:
        return [skill_names[answer.lower()]]
    parts = [re.sub(r"\.0$", "", part.strip()) for part in re.split(r"[,;/ ]+", answer) if part.strip()]
    if parts == [NO_MATCH]:
        return []
    chosen = []
    for part in parts:
        if not part.isdigit() or not 1 <= int(part) <= len(options) or not options[int(part) - 1]:
            raise ValueError(f"'{answer}' is not an option number, 0, ?, or an exact ESCO skill name")
        chosen.append(options[int(part) - 1])
    return chosen


def read_marks(marked):
    """'Know {{SQL}} and [[lead a team]]' -> words plus B/I/O tags for skill and for knowledge"""
    text, spans, position = "", [], 0
    for match in MARKS.finditer(marked):
        text += marked[position:match.start()]
        kind = "skill" if match.group(1) else "knowledge"
        inside = match.group(1) or match.group(2)
        spans.append((len(text), len(text) + len(inside), kind))
        text += inside
        position = match.end()
    text += marked[position:]
    if re.search(r"\[\[|\]\]|\{\{|\}\}", text):
        raise ValueError("a [[ ]] or {{ }} is not closed, or one is inside another")

    found = list(WORDS.finditer(text))
    row = {"tokens": [word.group() for word in found]}
    for kind in ("skill", "knowledge"):
        tags, previous = [], None
        for word in found:
            span = next((s for s in spans if s[2] == kind and s[0] <= word.start() < s[1]), None)
            tags.append("O" if span is None else "I" if span == previous else "B")
            previous = span
        row[f"tags_{kind}"] = tags
    return row


def check_skills(frame, skill_names):
    """Returns (labelled rows, problems)."""
    rows, problems = [], []
    for number, row in enumerate(frame.to_dict("records"), start=2):       # row 1 is the header
        try:
            answer = read_answer(row["answer"], [row[f"option_{i + 1}"] for i in range(OPTIONS)], skill_names)
        except ValueError as error:
            problems.append(f"label_skills.csv row {number} ({row['text']}): {error}")
            continue
        if answer is not None:
            rows.append({"text": row["text"], "query": with_job(row["text"], row["job_title"]),
                         "seen": int(row["seen"]), "skills": answer, "split": split_of(row["text"])})
    return rows, problems


def check_sentences(frame):
    """Returns (labelled rows, problems). Only rows with something in the 'done' column count."""
    rows, problems = [], []
    for number, row in enumerate(frame.to_dict("records"), start=2):
        if not row["done"].strip():
            continue
        try:
            rows.append({**read_marks(row["marked"]), "split": split_of(row["original"])})
        except ValueError as error:
            problems.append(f"label_sentences.csv row {number}: {error}")
    return rows, problems


def write_jsonl(rows, path):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def main():
    names = pd.read_csv(TRAINING_DIR / "esco_labels.csv", dtype=str, keep_default_na=False)["skill"].unique()
    skill_frame = read_labels(TRAINING_DIR / "label_skills.csv")
    sentence_frame = read_labels(TRAINING_DIR / "label_sentences.csv")
    skills, problems = check_skills(skill_frame, {name.lower(): name for name in names})
    sentences, sentence_problems = check_sentences(sentence_frame)

    def by_split(rows):
        return pd.Series([row["split"] for row in rows], dtype=str).value_counts().to_dict()

    print(f"Skills:    {len(skills)} of {len(skill_frame)} labelled {by_split(skills)}, "
          f"{sum(not row['skills'] for row in skills)} with no ESCO match")
    print(f"Sentences: {len(sentences)} of {len(sentence_frame)} done {by_split(sentences)} (optional)")
    problems += sentence_problems
    if problems:
        print(f"\n{len(problems)} rows need fixing (they are left out until then):")
        print("\n".join("  " + problem for problem in problems[:20]))

    write_jsonl(skills, TRAINING_DIR / "skill_labels.jsonl")
    write_jsonl(sentences, TRAINING_DIR / "sentence_labels.jsonl")
    with zipfile.ZipFile(TRAINING_DIR / "colab_upload.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("esco_labels.csv", "esco_pairs.csv", "skill_labels.jsonl", "sentence_labels.jsonl"):
            archive.write(TRAINING_DIR / name, name)
    print(f"\nPacked {TRAINING_DIR / 'colab_upload.zip'}")
    if len(skills) < 300:
        print("Label at least 300 skills before the real training run, or the test scores won't mean much.")


if __name__ == "__main__":
    main()
