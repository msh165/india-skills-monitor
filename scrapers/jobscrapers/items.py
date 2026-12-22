"""
The shape of one scraped job posting, before any filtering or ML.

Every source's spider produces this same item, so the later steps
(source filters, skill extraction) don't care where a posting came from.
"""

from dataclasses import dataclass, field


@dataclass
class RawJobPosting:
    source: str                 # "naukri", "indeed", ...
    source_job_id: str          # the site's own id for the posting
    url: str
    scraped_at: str             # ISO date-time, UTC

    title: str = ""
    company: str = ""
    description: str = ""       # plain text - this is what the ML model reads
    locations: list = field(default_factory=list)   # e.g. ["Bengaluru, Karnataka"]
    posted_date: str = ""       # YYYY-MM-DD
    valid_through: str = ""
    employment_type: str = ""   # FULL_TIME, PART_TIME, ...
    industry: str = ""
    experience_months: int | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str = ""
    salary_period: str = ""     # YEAR, MONTH, ...
    skills_listed: list = field(default_factory=list)  # skills the site itself tags
