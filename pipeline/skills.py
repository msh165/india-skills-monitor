"""
Skill extraction - version 1 (keyword baseline).

Two sources of skills for each job ad:
  1. "tag":  Naukri's own skill tags, cleaned up (noise removed, spellings merged)
  2. "text": known skill names found in the job title and description

Every skill gets a type, matching the dashboard's three groups:
  Technical   - methods and knowledge areas (Machine Learning, NLP, ...)
  Digital     - named software, languages, tools and platforms (Python, AWS, ...)
  Transversal - soft skills and languages (Communication, Leadership, ...)

Later, the JobBERT span model + ESCO linking will be added as a third method.
The output format (job_id, skill, skill_type, method) stays the same.
"""

import re

# Naukri splits phrases into single-word tags ("Machine", "Intelligence") and
# adds generic words. These are not skills on their own, so they are dropped.
NOT_SKILLS = {
    "ai", "gen", "generation", "intelligence", "machine", "languages", "language",
    "engineering", "data", "processing", "process", "sr", "senior", "development",
    "science", "production", "computer", "application", "deployment", "large",
    "hiring", "open", "microsoft", "bricks", "workflow", "framework", "management",
    "quality", "certified", "searching", "stack", "core", "semantic", "graphics",
    "creative", "digital", "video", "content", "film", "editing", "building", "tools",
    "coding", "assessment", "security", "delta", "catalog", "rest", "boot", "spring",
    "vector", "orchestration", "modeling", "vision", "algorithms", "telecommunication",
}

# Different spellings of the same skill -> one name. Keys are lowercase.
ALIASES = {
    "generative ai": "Generative AI", "genai": "Generative AI", "gen ai": "Generative AI",
    "agentic ai": "Agentic AI",
    "artificial intelligence": "Artificial Intelligence",
    "aiml": "AI/ML", "ai/ml": "AI/ML", "ai ml": "AI/ML",
    "machine learning": "Machine Learning", "ml": "Machine Learning",
    "deep learning": "Deep Learning",
    "natural language processing": "NLP", "nlp": "NLP",
    "large language models": "LLM", "llm": "LLM", "llms": "LLM", "rag llm": "RAG",
    "rag": "RAG", "retrieval augmented generation": "RAG",
    "prompt engineering": "Prompt Engineering",
    "data bricks": "Databricks", "databricks": "Databricks",
    "react": "React", "react.js": "React", "reactjs": "React", "angular / react": "React",
    "node.js": "Node.js", "nodejs": "Node.js",
    "devops": "DevOps", "pyspark": "PySpark", "tensorflow": "TensorFlow",
    "langchain": "LangChain", "langgraph": "LangGraph",
    "microsoft azure": "Azure", "azure": "Azure", "aws": "AWS", "gcp": "GCP",
    ".net": ".NET", ".net core": ".NET", "dbms": "DBMS", "sql": "SQL", "mysql": "MySQL",
    "api": "APIs", "apis": "APIs", "rest api": "APIs",
    "aftereffects": "After Effects", "after effects": "After Effects",
    "premiere pro": "Premiere Pro", "unity3d": "Unity",
    "communication skills": "Communication", "communication": "Communication",
    "communication and interpersonal skills": "Communication",
    "analytical skills": "Analytical Skills",
    "continuous integration": "CI/CD", "ci/cd": "CI/CD", "ci / cd": "CI/CD",
    "elastic search": "Elasticsearch", "aks": "Azure Kubernetes",
    # Indian-market tools and terms
    "tally": "Tally ERP", "tally erp": "Tally ERP", "tally prime": "Tally ERP",
    "gst": "GST Filing", "gst filing": "GST Filing", "gst return": "GST Filing",
    "ms excel": "MS Excel", "excel": "MS Excel", "advanced excel": "MS Excel", "adv excel": "MS Excel",
}

# Named software / languages / platforms -> "Digital"
DIGITAL = {
    "Python", "Java", "C++", "JavaScript", "TypeScript", ".NET", "SQL", "MySQL", "DBMS",
    "AWS", "Azure", "GCP", "Azure Kubernetes", "Azure App Services", "Docker", "Kubernetes",
    "Databricks", "PySpark", "Kafka", "TensorFlow", "PyTorch", "LangChain", "LangGraph",
    "Semantic Kernel", "React", "Angular", "Node.js", "Spring Boot", "Elasticsearch",
    "Power BI", "Tableau", "MS Excel", "Tally ERP", "SAP", "Git", "After Effects",
    "Premiere Pro", "Illustrator", "Unity", "APIs", "MCP",
}

# Soft skills and spoken languages -> "Transversal"
TRANSVERSAL = {
    "Communication", "Leadership", "Teamwork", "Problem Solving", "Analytical Skills",
    "Time Management", "Negotiation", "Stakeholder Management", "Mentoring",
    "English", "Hindi",
}

# Skills worth looking for in free text (titles, descriptions). Only curated
# names, so that short generic words don't produce false matches.
TEXT_SKILLS = sorted(set(ALIASES) | {s.lower() for s in DIGITAL | TRANSVERSAL}, key=len, reverse=True)


def clean_skill(raw):
    """One raw tag -> a clean skill name, or None if it isn't a skill."""
    text = " ".join(str(raw).split()).strip(" ,;-").rstrip(".")   # keep the dot in ".NET"
    key = text.lower()
    if not key or key in NOT_SKILLS:
        return None
    if key in ALIASES:
        return ALIASES[key]
    for name in DIGITAL | TRANSVERSAL:
        if key == name.lower():
            return name
    # Unknown skill: keep it, with tidy capitalisation ("data pipelines" -> "Data Pipelines")
    return text if any(c.isupper() for c in text) else text.title()


def skill_type(skill):
    if skill in DIGITAL:
        return "Digital"
    if skill in TRANSVERSAL:
        return "Transversal"
    return "Technical"


def skills_from_tags(tags_text):
    """'Python, Gen, generative ai, AWS' -> ['Python', 'Generative AI', 'AWS']"""
    skills = []
    for raw in str(tags_text or "").split(","):
        skill = clean_skill(raw)
        if skill and skill not in skills:
            skills.append(skill)
    return skills


def skills_from_text(text):
    """Find known skill names in free text, e.g. a title or description."""
    text = " " + str(text or "").lower() + " "
    found = []
    for name in TEXT_SKILLS:
        # match whole words only: "rag" must not match "storage"
        if re.search(r"(?<![\w.+])" + re.escape(name) + r"(?![\w+])", text):
            skill = clean_skill(name)
            if skill and skill not in found:
                found.append(skill)
    return found


def extract_skills(job):
    """All skills for one job ad, as rows for job_skills.csv."""
    rows = []
    seen = set()
    for method, skills in [
        ("tag", skills_from_tags(job.get("tags"))),
        ("text", skills_from_text(f"{job.get('title', '')} . {job.get('short_description', '')}")),
    ]:
        for skill in skills:
            if skill not in seen:          # count each skill once per ad
                seen.add(skill)
                rows.append({
                    "job_id": job["job_id"],
                    "skill": skill,
                    "skill_type": skill_type(skill),
                    "method": method,
                })
    return rows
