"""
Occupation from job title - version 1 (rules).

Each rule is (words to look for in the title, occupation, NCO-2015 division).
The first rule that matches wins, so more specific rules come first.
Later this becomes title -> nearest ESCO occupation -> ISCO-08 / NCO-2015 code.
"""

import re

PROFESSIONALS = "Professionals"
TECHNICIANS = "Technicians & Associate Professionals"
MANAGERS = "Managers"
NOT_CLASSIFIED = "Not classified"

RULES = [
    (["video", "editor", "content creator", "creator"], "Content Creator / Video Editor", TECHNICIANS),
    (["data scientist"], "Data Scientist", PROFESSIONALS),
    (["data engineer", "databricks", "data brick"], "Data Engineer", PROFESSIONALS),
    (["data analyst", "data analytics"], "Data Analyst", PROFESSIONALS),
    (["architect"], "Solution / AI Architect", PROFESSIONALS),
    (["full stack", "fullstack", "mean stack", "angular", ".net"], "Full Stack Developer", PROFESSIONALS),
    (["manager", "head of"], "Engineering Manager", MANAGERS),
    (["lead"], "Technical Lead", PROFESSIONALS),
    (["consultant"], "Consultant", PROFESSIONALS),
    (["engineer", "developer", "programmer", "specialist", "fde"], "AI / Software Engineer", PROFESSIONALS),
]


# Words in Naukri titles that say nothing about the occupation.
TITLE_NOISE = [
    r"\|\|.*$",                                   # "Gen AI Engineer || HCLTech || Noida"
    r"\(.*?\)",                                   # "(7+ Years)", "(Angular)"
    r"\b(walk[- ]?in|hiring( for)?|we are hiring|looking for|urgent( opening)?|immediate( joiners?)?)\b",
    r"\b(sr|senior|jr|junior|lead|associate|principal)\b\.?",
    r"\d+\+? ?(yrs|years)",
]

# Similarity needed to accept an ESCO occupation for a title.
OCCUPATION_LINK_THRESHOLD = 0.55


def clean_title(title):
    """'Sr. Gen AI Engineer || HCLTech || Noida' -> 'Gen AI Engineer'"""
    text = str(title or "")
    for pattern in TITLE_NOISE:
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    return " ".join(text.replace("/", " / ").split()).strip(" -,:/_.")


def classify_titles_with_esco(titles, linker, occupations):
    """Titles -> list of (occupation, occupation_group, isco_code, method).

    Uses the nearest ESCO occupation when it is similar enough, otherwise the rules below.
    """
    cleaned = [clean_title(title) or str(title) for title in titles]
    results = []
    for title, (row, _, _) in zip(titles, linker.link(cleaned)):
        if row is not None:
            occupation = occupations.iloc[row]
            results.append((occupation["label"], occupation["occupation_group"], occupation["isco_code"], "esco"))
        else:
            name, group = classify_title(title)
            results.append((name, group, "", "rules"))
    return results


def classify_title(title):
    """'Sr. Gen AI Architect' -> ('Solution / AI Architect', 'Professionals')"""
    text = " " + str(title or "").lower() + " "
    for words, occupation, group in RULES:
        for word in words:
            # whole words only; "_" counts as a separator ("Developer_ IRIS")
            if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text):
                return occupation, group
    return "Unclassified", NOT_CLASSIFIED
