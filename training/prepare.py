"""
Step 1 of training: make the training data and the files to label by hand.

Run from the project folder, after python -m pipeline.run:
    python -m training.prepare

Writes to data/training/
    esco_labels.csv     every ESCO skill name and alternative name (what a text is matched against)
    esco_pairs.csv      training pairs made from ESCO: text -> correct skill
    label_skills.csv    TO LABEL: 500 tags / phrases from the job ads, with suggested ESCO skills
    label_sentences.csv TO LABEL (optional, for JobBERT): 300 sentences from the job ads

The two label_ files are never overwritten once they exist, so your labels are safe.
Next step: fill them in, then run  python -m training.check_labels
"""

import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from pipeline import esco
from pipeline.extract import INDIAN_SKILLS
from pipeline.occupations import clean_title

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TRAINING_DIR = DATA_DIR / "training"
RELATIONS_FILE = "occupationSkillRelations_en.csv"

SEED = 42
TEXTS_TO_LABEL = 500
SENTENCES_TO_LABEL = 300
CONTEXTS_PER_SKILL = 4        # training examples with a job title, per ESCO skill
OPTIONS = 8                   # suggested ESCO skills per text
LINKED_METHODS = ["naukri_tag", "jobbert_knowledge", "jobbert_skill"]   # the ones that use the matching model


def with_job(text, job_title):
    """What the matching model reads: ('Civil', 'Civil Engineer') -> 'civil | job: civil engineer'"""
    text, job_title = str(text).lower().strip(), str(job_title or "").lower().strip()
    return f"{text} | job: {job_title}" if job_title else text


# ---------------------------------------------------------------------------
# Training pairs from ESCO
# ---------------------------------------------------------------------------

def words(text):
    return re.findall(r"[a-z][a-z+#]{3,}", text.lower())


def esco_pairs(skills, occupations, relations, rng):
    """Rows of (text, skill): the text on the left should be matched to the ESCO skill on the right.

    Three kinds:
      name     another name of the skill:           'ML' -> machine learning
      job      a name plus a job that needs it:     'ml | job: data scientist' -> machine learning
      word     one word of the name plus the job:   'civil | job: civil engineer' -> civil engineering
               (Naukri splits phrases into single-word tags, so the model must learn this)
    """
    pairs = [(alt.lower(), row.label, "name") for row in skills.itertuples() for alt in row.alt_labels]

    skill_by_uri = {row.uri: row for row in skills.itertuples()}
    job_names = {row.uri: [row.label, *row.alt_labels] for row in occupations.itertuples()}
    jobs_of_skill, skills_of_job = defaultdict(list), defaultdict(list)
    for relation in relations.itertuples():
        if relation.skillUri in skill_by_uri and relation.occupationUri in job_names:
            jobs_of_skill[relation.skillUri].append(relation.occupationUri)
            skills_of_job[relation.occupationUri].append(relation.skillUri)

    # A single word is only a fair example if just one skill of that job contains it.
    word_counts = {job: Counter(w for uri in uris for w in set(words(skill_by_uri[uri].label)))
                   for job, uris in skills_of_job.items()}

    for uri, jobs in jobs_of_skill.items():
        skill = skill_by_uri[uri]
        for job in rng.sample(jobs, min(CONTEXTS_PER_SKILL, len(jobs))):
            job_name = rng.choice(job_names[job])
            pairs.append((with_job(rng.choice([skill.label, *skill.alt_labels]), job_name), skill.label, "job"))
            if skill.esco_type == "knowledge":       # these names are nouns, like Naukri's tags
                unique = [w for w in words(skill.label) if word_counts[job][w] == 1]
                if unique and len(skill.label.split()) > 1:
                    pairs.append((with_job(rng.choice(unique), job_name), skill.label, "word"))

    return pd.DataFrame(pairs, columns=["text", "skill", "kind"]).drop_duplicates(["text", "skill"])


# ---------------------------------------------------------------------------
# Files to label
# ---------------------------------------------------------------------------

def texts_from_ads(jobs, job_skills, unlinked):
    """Every tag / phrase the matching model had to handle: text, job_title (most common), seen."""
    used = job_skills[job_skills["method"].isin(LINKED_METHODS)]
    texts = pd.concat([used[["job_id", "span"]], unlinked[["job_id", "span"]]]).dropna()
    texts["text"] = texts["span"].str.lower().str.strip()
    texts = texts[~texts["text"].isin(INDIAN_SKILLS) & texts["text"].str.len().between(2, 80)]
    titles = {row.job_id: clean_title(row.title) or row.title for row in jobs.itertuples()}
    texts["job_title"] = texts["job_id"].map(titles)
    return (texts.groupby("text")
            .agg(job_title=("job_title", lambda t: t.mode().iloc[0] if t.notna().any() else ""), seen=("job_id", "nunique"))
            .reset_index().sort_values(["seen", "text"], ascending=[False, True], ignore_index=True))


def choose_texts(texts, n):
    """Half the most common texts, half picked at random from the rest (so rare ones are tested too)."""
    top = texts.head(n // 2)
    rest = texts.iloc[n // 2:]
    rest = rest.sample(min(n - len(top), len(rest)), random_state=SEED)
    return pd.concat([top, rest]).sample(frac=1, random_state=SEED).reset_index(drop=True)


def suggest_skills(chosen, skills, linker):
    """Up to OPTIONS possible ESCO skills per text, in random order so no method is favoured."""
    names = list(skills["label"])
    suggestions = []
    by_text = top_skills(linker, list(chosen["text"]), 4)
    by_text_and_job = top_skills(linker, [with_job(t, j) for t, j in zip(chosen["text"], chosen["job_title"])], 3)
    for text, first, second in zip(chosen["text"], by_text, by_text_and_job):
        pattern = re.compile(r"(?<![a-z0-9])" + re.escape(text) + r"(?![a-z0-9])")
        containing = sorted((n for n in names if pattern.search(n.lower())), key=len)[:3]
        options = list(dict.fromkeys([*first, *second, *containing]))[:OPTIONS]
        random.Random(f"{SEED}{text}").shuffle(options)
        suggestions.append(options)
    return suggestions


def top_skills(linker, texts, n):
    """The n most similar ESCO skills for each text."""
    vectors = linker.model.encode(texts, batch_size=128, normalize_embeddings=True)
    results = []
    for vector in vectors:
        order = (linker.label_vectors @ vector).argsort()[::-1][:200]
        rows = list(dict.fromkeys(int(linker.label_rows[i]) for i in order))[:n]
        results.append([linker.table.iloc[row]["label"] for row in rows])
    return results


def sentences_from_ads(jobs, n):
    """Description snippets to mark up, spread evenly over the search keywords."""
    jobs = jobs.dropna(subset=["short_description"]).drop_duplicates("short_description").copy()
    # Naukri cuts descriptions off, so drop the broken last word.
    jobs["text"] = [t[:-3].rsplit(" ", 1)[0] if t.endswith("...") else t for t in jobs["short_description"]]
    jobs = jobs[jobs["text"].str.split().str.len() >= 6].sample(frac=1, random_state=SEED)
    jobs["turn"] = jobs.groupby("search_keyword").cumcount()       # 1st of each keyword, then 2nd, ...
    return list(jobs.sort_values("turn", kind="stable")["text"].head(n))


def save_for_labelling(frame, path):
    if path.exists():
        print(f"   {path.name} already exists - kept as it is (your labels are safe)")
        return
    frame.to_csv(path, index=False, encoding="utf-8-sig")          # utf-8-sig: opens correctly in Excel
    print(f"   {path.name}: {len(frame)} rows to label")


def main():
    TRAINING_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    skills, occupations = esco.load_skills(), esco.load_occupations()

    print("1. Training pairs from ESCO ...")
    labels = pd.DataFrame([(name, skills["label"][row]) for name, row in esco.all_labels(skills)],
                          columns=["name", "skill"])
    labels.to_csv(TRAINING_DIR / "esco_labels.csv", index=False, encoding="utf-8")
    relations = pd.read_csv(esco.find_esco_dir() / RELATIONS_FILE, dtype=str)
    pairs = esco_pairs(skills, occupations, relations, rng)
    pairs.to_csv(TRAINING_DIR / "esco_pairs.csv", index=False, encoding="utf-8")
    print(f"   {len(labels):,} names, {len(pairs):,} pairs {pairs['kind'].value_counts().to_dict()}")

    print("2. Files to label ...")
    jobs = pd.read_csv(DATA_DIR / "jobs.csv", dtype=str)
    if not (TRAINING_DIR / "label_skills.csv").exists():
        from pipeline.extract import SKILL_LINK_THRESHOLD
        from pipeline.linking import EscoLinker

        texts = texts_from_ads(jobs, pd.read_csv(DATA_DIR / "job_skills.csv", dtype=str),
                               pd.read_csv(DATA_DIR / "unlinked_spans.csv", dtype=str))
        chosen = choose_texts(texts, TEXTS_TO_LABEL)
        options = suggest_skills(chosen, skills, EscoLinker(skills, "skills", SKILL_LINK_THRESHOLD))
        chosen.insert(0, "answer", "")
        for i in range(OPTIONS):
            chosen[f"option_{i + 1}"] = [o[i] if i < len(o) else "" for o in options]
    else:
        chosen = None
    save_for_labelling(chosen, TRAINING_DIR / "label_skills.csv")

    sentences = sentences_from_ads(jobs, SENTENCES_TO_LABEL)
    save_for_labelling(pd.DataFrame({"done": "", "marked": sentences, "original": sentences}),
                       TRAINING_DIR / "label_sentences.csv")
    print("Done. Fill in the label_ files (see training/README.md), then: python -m training.check_labels")


if __name__ == "__main__":
    main()
