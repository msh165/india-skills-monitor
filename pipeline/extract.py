"""
Skill extraction - version 2 (JobBERT + ESCO).

For every job ad, candidate skills come from four places:

    method                where from
    -------------------   --------------------------------------------------
    esco_dictionary       ESCO labels found word-for-word (baseline)
    jobbert_knowledge     spans found by the JobBERT knowledge model
    jobbert_skill         spans found by the JobBERT skill model
    naukri_tag            Naukri's own skill tags (cleaned)

Candidates that aren't already ESCO matches are linked to ESCO with sentence
embeddings (pipeline/linking.py). A few Indian tools and terms that ESCO
doesn't name (Tally, GST filing, ...) are handled by INDIAN_SKILLS first.

Each skill is counted once per ad; when several methods find it, the row
keeps the method listed first in METHOD_ORDER.
"""

import json
import re
from pathlib import Path

import pandas as pd

from pipeline import esco
from pipeline.jobbert import JobBert
from pipeline.linking import EMBEDDING_MODEL, EscoLinker
from pipeline.occupations import clean_title
from pipeline.skills import skills_from_tags

# Similarity needed before a span is linked to an ESCO skill (0 to 1).
# Raise it if wrong links appear in the output; lower it if too much is left unlinked.
SKILL_LINK_THRESHOLD = 0.75

# The skill linker fine-tuned on Google Colab (training/1_train_skill_linker.ipynb).
# Used instead of the original model when this folder exists; its threshold and
# input format come from linker_settings.json in the same folder.
TRAINED_LINKER = Path(__file__).resolve().parent.parent / "models" / "india-esco-skill-linker"

METHOD_ORDER = ["esco_dictionary", "india_dictionary", "naukri_tag", "jobbert_knowledge", "jobbert_skill"]

# Indian tools / terms -> (skill name, dashboard type). Keys are lowercase.
INDIAN_SKILLS = {
    "tally": ("Tally ERP", "Digital"), "tally erp": ("Tally ERP", "Digital"),
    "tally prime": ("Tally ERP", "Digital"), "tally erp 9": ("Tally ERP", "Digital"),
    "busy accounting": ("Busy accounting software", "Digital"),   # not just "busy" - a common word
    "zoho books": ("Zoho Books", "Digital"),
    "gst": ("GST filing", "Technical"), "gst filing": ("GST filing", "Technical"),
    "gst return": ("GST filing", "Technical"), "gst returns": ("GST filing", "Technical"),
    "tds": ("TDS (tax deducted at source)", "Technical"),
    "epf": ("PF / ESI compliance", "Technical"), "esi": ("PF / ESI compliance", "Technical"),
    "pf": ("PF / ESI compliance", "Technical"),
    "hindi": ("Hindi", "Transversal"),
}

COLUMNS = ["job_id", "skill", "skill_type", "method", "esco_uri", "span", "confidence"]
UNLINKED_COLUMNS = ["job_id", "span", "method", "closest_esco_label", "similarity"]


def linker_choice(folder=TRAINED_LINKER):
    """(model, threshold, add job title?) - the trained linker if it is there, else the original."""
    settings_file = Path(folder) / "linker_settings.json"
    if not settings_file.exists():
        return EMBEDDING_MODEL, SKILL_LINK_THRESHOLD, False
    settings = json.loads(settings_file.read_text(encoding="utf-8"))
    return str(folder), float(settings["threshold"]), settings["best_input"] == "query"


def with_job(text, job_title):
    """What the trained linker reads: ('Civil', 'Civil Engineer') -> 'civil | job: civil engineer'.
    Must stay the same as training/prepare.py's with_job, which made its training data."""
    text, job_title = str(text).lower().strip(), str(job_title or "").lower().strip()
    return f"{text} | job: {job_title}" if job_title else text


def job_text(job):
    """The text the models read: cleaned title + description.

    Naukri search cards cut descriptions off ("... model registryIde..."), so the
    broken last word is dropped. The title is cleaned so that company names and
    cities in it ("|| HCLTech || Noida/Bangalore") aren't read as skills.
    """
    description = str(job.get("short_description") or "")
    if description.endswith("..."):
        description = description[:-3].rsplit(" ", 1)[0]
    title = clean_title(job.get("title")) or str(job.get("title") or "")
    return f"{title}. {description}".strip()


class SkillExtractor:
    def __init__(self):
        print("   Loading ESCO ...")
        self.skills = esco.load_skills()
        self.nlp = esco.load_spacy()
        self.dictionary = esco.DictionaryMatcher(self.skills, self.nlp)
        print("   Loading JobBERT models ...")
        self.jobbert = [JobBert("knowledge"), JobBert("skill")]
        model, threshold, self.add_job_title = linker_choice()
        print(f"   Loading the skill linker: {model} (threshold {threshold}"
              f"{', with job titles' if self.add_job_title else ''}) ...")
        self.linker = EscoLinker(self.skills, "skills", threshold, model)

    def extract(self, jobs):
        """Return (job_skills table, unlinked spans table)."""
        linked = []        # rows that already have an ESCO (or Indian) skill
        to_link = []       # (job_id, span, method, confidence) still needing ESCO linking
        titles = {}        # job_id -> title, for the trained linker

        for job in jobs.to_dict("records"):
            job_id = job["job_id"]
            titles[job_id] = clean_title(job.get("title")) or str(job.get("title") or "")
            text = job_text(job)

            for matched_text, row in self.dictionary.find(text):
                linked.append(self._esco_row(job_id, row, "esco_dictionary", matched_text, 1.0))

            for model in self.jobbert:
                for span, confidence in model.find_spans(text):
                    to_link.append((job_id, span, f"jobbert_{model.kind}", confidence))

            for tag in skills_from_tags(job.get("tags")):
                to_link.append((job_id, tag, "naukri_tag", 1.0))

            for key, (name, kind) in INDIAN_SKILLS.items():
                if re.search(r"(?<![a-z])" + re.escape(key) + r"(?![a-z])", text.lower()):
                    linked.append(self._custom_row(job_id, name, kind, "india_dictionary", key))

        # Spans / tags that are Indian terms skip ESCO linking.
        remaining = []
        for job_id, span, method, confidence in to_link:
            if span.lower() in INDIAN_SKILLS:
                name, kind = INDIAN_SKILLS[span.lower()]
                linked.append(self._custom_row(job_id, name, kind, method, span))
            else:
                remaining.append((job_id, span, method, confidence))

        # Link everything else to ESCO in one batch (much faster than one by one).
        unlinked = []
        if self.add_job_title:
            texts = [with_job(span, titles[job_id]) for job_id, span, _, _ in remaining]
        else:
            texts = [span for _, span, _, _ in remaining]
        results = self.linker.link(texts)
        for (job_id, span, method, confidence), (row, similarity, closest) in zip(remaining, results):
            if row is None:
                unlinked.append({"job_id": job_id, "span": span, "method": method,
                                 "closest_esco_label": closest, "similarity": similarity})
            else:
                linked.append(self._esco_row(job_id, row, method, span, round(confidence * similarity, 3)))

        return one_row_per_skill(pd.DataFrame(linked, columns=COLUMNS)), pd.DataFrame(unlinked, columns=UNLINKED_COLUMNS)

    def _esco_row(self, job_id, row, method, span, confidence):
        skill = self.skills.iloc[row]
        return {"job_id": job_id, "skill": skill["label"], "skill_type": skill["skill_type"],
                "method": method, "esco_uri": skill["uri"], "span": span, "confidence": confidence}

    @staticmethod
    def _custom_row(job_id, name, kind, method, span):
        return {"job_id": job_id, "skill": name, "skill_type": kind, "method": method,
                "esco_uri": "", "span": span, "confidence": 1.0}


def one_row_per_skill(rows):
    """Keep each (job, skill) once - the row from the most trusted method."""
    if rows.empty:
        return rows
    rows = rows.copy()
    rows["order"] = rows["method"].map({m: i for i, m in enumerate(METHOD_ORDER)})
    rows = rows.sort_values(["order", "confidence"], ascending=[True, False])
    return rows.drop_duplicates(subset=["job_id", "skill"]).drop(columns="order").sort_values("job_id")
