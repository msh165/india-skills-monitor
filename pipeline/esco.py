"""
ESCO: the European skills and occupations taxonomy (v1.2, English, CSV).

Download it from https://esco.ec.europa.eu/en/use-esco/download
(version 1.2, English, CSV) and unzip it into data/esco/.

This module
  - loads ESCO skills and occupations into tables
  - gives every skill one of the dashboard's three types
  - provides the BASELINE extractor: find ESCO labels / alt-labels in a job ad
    by matching lowercased, lemmatised word n-grams
"""

import pickle
from pathlib import Path

import pandas as pd

ESCO_DIR = Path(__file__).resolve().parent.parent / "data" / "esco"
CACHE_DIR = ESCO_DIR / "cache"

SKILLS_FILE = "skills_en.csv"
OCCUPATIONS_FILE = "occupations_en.csv"
DIGITAL_FILE = "digitalSkillsCollection_en.csv"
TRANSVERSAL_FILE = "transversalSkillsCollection_en.csv"
LANGUAGE_FILE = "languageSkillsCollection_en.csv"
REQUIRED_FILES = [SKILLS_FILE, OCCUPATIONS_FILE, DIGITAL_FILE, TRANSVERSAL_FILE, LANGUAGE_FILE]

# ISCO-08 major group (first digit of the code) -> NCO-2015 division name.
# NCO-2015 follows ISCO-08 at this level, so the codes are the same.
OCCUPATION_GROUPS = {
    "0": "Armed Forces",
    "1": "Managers",
    "2": "Professionals",
    "3": "Technicians & Associate Professionals",
    "4": "Clerical Support Workers",
    "5": "Service & Sales Workers",
    "6": "Skilled Agricultural & Fishery Workers",
    "7": "Craft & Related Trades Workers",
    "8": "Plant & Machine Operators",
    "9": "Elementary Occupations",
}


def find_esco_dir():
    """ESCO zips sometimes unzip into a sub-folder - find the folder that has skills_en.csv."""
    if (ESCO_DIR / SKILLS_FILE).exists():
        return ESCO_DIR
    for path in ESCO_DIR.rglob(SKILLS_FILE):
        return path.parent
    return None


def esco_available():
    folder = find_esco_dir()
    return folder is not None and all((folder / name).exists() for name in REQUIRED_FILES)


def _read(name):
    return pd.read_csv(find_esco_dir() / name, dtype=str).fillna("")


def _split_labels(text):
    """ESCO puts alternative labels in one cell, one per line."""
    return [label.strip() for label in str(text).split("\n") if label.strip()]


def load_skills():
    """One row per ESCO skill: uri, label, alt_labels, esco_type, skill_type."""
    skills = _read(SKILLS_FILE)
    skills = skills[skills["status"].isin(["released", ""])] if "status" in skills else skills

    digital = set(_read(DIGITAL_FILE)["conceptUri"])
    transversal = set(_read(TRANSVERSAL_FILE)["conceptUri"]) | set(_read(LANGUAGE_FILE)["conceptUri"])

    def dashboard_type(row):
        if row["conceptUri"] in transversal or row.get("reuseLevel") == "transversal":
            return "Transversal"
        if row["conceptUri"] in digital:
            return "Digital"
        return "Technical"

    return pd.DataFrame({
        "uri": skills["conceptUri"],
        "label": skills["preferredLabel"],
        "alt_labels": skills["altLabels"].map(_split_labels),
        "esco_type": skills["skillType"],            # "knowledge" or "skill/competence"
        "skill_type": skills.apply(dashboard_type, axis=1),
    }).reset_index(drop=True)


def load_occupations():
    """One row per ESCO occupation: uri, label, alt_labels, isco_code, occupation_group."""
    occupations = _read(OCCUPATIONS_FILE)
    return pd.DataFrame({
        "uri": occupations["conceptUri"],
        "label": occupations["preferredLabel"],
        "alt_labels": occupations["altLabels"].map(_split_labels),
        "isco_code": occupations["iscoGroup"],
        "occupation_group": occupations["iscoGroup"].str[:1].map(OCCUPATION_GROUPS).fillna("Not classified"),
    }).reset_index(drop=True)


def all_labels(table):
    """(label text, row number) for every preferred and alternative label."""
    pairs = []
    for row_number, row in table.iterrows():
        pairs.append((row["label"], row_number))
        pairs.extend((alt, row_number) for alt in row["alt_labels"])
    return pairs


# ---------------------------------------------------------------------------
# Baseline: dictionary matching on lemmatised n-grams
# ---------------------------------------------------------------------------

def load_spacy():
    """Small English spaCy model, only the parts needed for lemmas (faster)."""
    import spacy
    return spacy.load("en_core_web_sm", disable=["parser", "ner"])


def lemmatise(doc):
    """spaCy doc -> list of lowercase lemmas, punctuation removed.
    'Managing data pipelines' -> ['manage', 'data', 'pipeline']"""
    return [token.lemma_.lower() for token in doc if not token.is_punct and not token.is_space]


class DictionaryMatcher:
    """Find ESCO skill labels in text.

    Every ESCO label and alt-label is lemmatised once ("managing teams" ->
    "manage team") and stored in a lookup table. A job ad is lemmatised the
    same way, and every run of 1-6 words is looked up. Longer matches win, so
    "machine learning" beats "learning".
    """

    MAX_WORDS = 6

    def __init__(self, skills, nlp):
        self.skills = skills
        self.nlp = nlp
        self.lookup = self._build_lookup()

    def _build_lookup(self):
        cache = CACHE_DIR / "dictionary_lookup.pkl"
        if cache.exists() and cache.stat().st_mtime > (find_esco_dir() / SKILLS_FILE).stat().st_mtime:
            return pickle.loads(cache.read_bytes())

        print("   Building the ESCO dictionary (first run only, ~1-2 minutes) ...")
        pairs = all_labels(self.skills)
        lookup = {}
        docs = self.nlp.pipe((label for label, _ in pairs), batch_size=2000)
        for doc, (_, row_number) in zip(docs, pairs):
            key = " ".join(lemmatise(doc))
            if len(key) >= 2 and key not in lookup:     # preferred labels come first, so they win
                lookup[key] = row_number

        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(pickle.dumps(lookup))
        return lookup

    def find(self, text):
        """Return [(matched text, ESCO row number)] found in `text`."""
        tokens = [t for t in self.nlp(str(text)) if not t.is_punct and not t.is_space]
        lemmas = [t.lemma_.lower() for t in tokens]
        used = [False] * len(tokens)
        matches = []
        for size in range(self.MAX_WORDS, 0, -1):            # longest first
            for start in range(len(tokens) - size + 1):
                end = start + size
                if any(used[start:end]):
                    continue
                row_number = self.lookup.get(" ".join(lemmas[start:end]))
                if row_number is not None:
                    matched_text = " ".join(t.text for t in tokens[start:end])
                    matches.append((matched_text, row_number))
                    used[start:end] = [True] * size
        return matches
