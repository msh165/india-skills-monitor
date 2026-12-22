"""
Occupation from job title - version 1 (rules).

Each rule is (words to look for in the title, occupation, NCO-2015 division).
The first rule that matches wins, so more specific rules come first.
Later this becomes title -> nearest ESCO occupation -> ISCO-08 / NCO-2015 code.
"""

import re

MANAGERS = "Managers"
PROFESSIONALS = "Professionals"
TECHNICIANS = "Technicians & Associate Professionals"
CLERICAL = "Clerical Support Workers"
NOT_CLASSIFIED = "Not classified"

# Groups follow the NCO-2015 / ISCO-08 division of the usual ESCO match for that job.
RULES = [
    (["video", "editor", "content creator", "creator"], "Content Creator / Video Editor", TECHNICIANS),
    (["staff nurse", "nurse", "nurses", "nursing", "gnm", "anm"], "Nurse", PROFESSIONALS),
    (["pharmacist", "pharmacists", "pharmacy"], "Pharmacist", PROFESSIONALS),
    (["medical representative", "medical rep", "medical sales"], "Medical Representative", TECHNICIANS),
    (["teacher", "teachers", "teaching", "educator", "educators", "faculty", "prt", "tgt", "pgt",
      "lecturer", "tutor"], "Teacher", PROFESSIONALS),
    (["instructional designer", "instructional desginer", "e-learning", "elearning"], "Instructional Designer", PROFESSIONALS),
    (["chef", "chefs", "cook", "commis"], "Chef", TECHNICIANS),
    (["data scientist"], "Data Scientist", PROFESSIONALS),
    (["data engineer", "databricks", "data brick"], "Data Engineer", PROFESSIONALS),
    (["data analyst", "data analytics"], "Data Analyst", PROFESSIONALS),
    (["cyber", "security analyst", "soc analyst"], "Cyber Security Analyst", PROFESSIONALS),
    (["devops", "sre", "cloud engineer"], "DevOps Engineer", PROFESSIONALS),
    (["sdet", "qa", "tester", "testing"], "Software Tester", PROFESSIONALS),
    (["architect"], "Solution / AI Architect", PROFESSIONALS),
    (["full stack", "fullstack", "mean stack", "angular", ".net"], "Full Stack Developer", PROFESSIONALS),
    (["gen ai", "genai", "llm", "ai", "ml", "machine learning", "rag"], "AI / Software Engineer", PROFESSIONALS),
    (["civil"], "Civil Engineer", PROFESSIONALS),
    (["mechanical"], "Mechanical Engineer", PROFESSIONALS),
    (["electrical", "electronics"], "Electrical Engineer", PROFESSIONALS),
    (["production"], "Production Supervisor", TECHNICIANS),
    (["quality", "qc", "inspector"], "Quality Inspector", TECHNICIANS),
    (["accountant", "accountants", "accounts", "accounting", "ca", "cma", "bookkeeper"], "Accountant", PROFESSIONALS),
    (["tax", "gst"], "Tax Consultant", PROFESSIONALS),
    (["financial analyst", "finance analyst", "finance"], "Financial Analyst", PROFESSIONALS),
    (["insurance"], "Insurance Advisor", TECHNICIANS),
    (["relationship manager"], "Relationship Manager", MANAGERS),
    (["business development manager", "bdm"], "Business Development Manager", MANAGERS),
    (["business development", "bde"], "Business Development Executive", TECHNICIANS),
    (["hr", "recruiter", "recruitment", "talent acquisition", "human resource"], "HR Recruiter", TECHNICIANS),
    (["customer support", "customer service", "customer care", "bpo", "voice process", "call centre",
      "call center", "telecaller", "cse"], "Customer Support Executive", CLERICAL),
    (["data entry", "back office", "typist", "mis"], "Data Entry Operator", CLERICAL),
    (["front office", "office admin", "office administrator", "office administration", "administration",
      "receptionist", "admin"], "Office Administrator", CLERICAL),
    (["digital marketing", "seo", "social media", "performance marketing"], "Digital Marketing", PROFESSIONALS),
    (["supply chain", "scm", "purchase", "procurement", "logistics", "last mile"], "Supply Chain Executive", TECHNICIANS),
    (["warehouse"], "Warehouse Supervisor", CLERICAL),
    (["store manager", "retail", "store"], "Store Manager", MANAGERS),
    (["sales"], "Sales Executive", TECHNICIANS),
    (["analyst"], "Analyst", PROFESSIONALS),
    (["manager", "head of"], "Manager", MANAGERS),
    (["lead"], "Technical Lead", PROFESSIONALS),
    (["consultant"], "Consultant", PROFESSIONALS),
    (["engineer", "developer", "programmer", "specialist", "fde"], "Software Engineer", PROFESSIONALS),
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


def classify_titles_with_esco(titles, linker, occupations, keywords=None):
    """Titles -> list of (occupation, occupation_group, isco_code, method).

    Uses the nearest ESCO occupation when it is similar enough, otherwise the rules below
    (with the search keyword as a fallback for titles like "Any Fresher").
    """
    keywords = keywords if keywords is not None else [None] * len(titles)
    cleaned = [clean_title(title) or str(title) for title in titles]
    results = []
    for title, keyword, (row, _, _) in zip(titles, keywords, linker.link(cleaned)):
        if row is not None:
            occupation = occupations.iloc[row]
            results.append((occupation["label"], occupation["occupation_group"], occupation["isco_code"], "esco"))
        else:
            name, group = classify_title(title, keyword)
            results.append((name, group, "", "rules"))
    return results


def classify_title(title, keyword=None):
    """'Sr. Gen AI Architect' -> ('Solution / AI Architect', 'Professionals')
    A title the rules can't place uses the keyword it was found with:
    ('Any Fresher', 'data entry operator') -> ('Data Entry Operator', 'Clerical Support Workers')"""
    text = " " + str(title or "").lower() + " "
    for words, occupation, group in RULES:
        for word in words:
            # whole words only; "_" counts as a separator ("Developer_ IRIS")
            if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text):
                return occupation, group
    if keyword:
        return classify_title(keyword)
    return "Unclassified", NOT_CLASSIFIED
