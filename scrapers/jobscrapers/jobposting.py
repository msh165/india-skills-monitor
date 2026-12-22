"""
Read a job posting out of a page's schema.org "JobPosting" data.

Most job sites (Naukri, Indeed, LinkedIn, ...) put a block like this in each
job page so that Google can show the job in search results:

    <script type="application/ld+json">
      {"@type": "JobPosting", "title": "...", "description": "...", ...}
    </script>

Reading this block is much more reliable than picking text out of the page
layout, which changes often. It is shared by all spiders.
"""

import html
import json
import re
from datetime import datetime, timezone

from w3lib.html import remove_tags

from jobscrapers.items import RawJobPosting


def find_job_posting(response):
    """Return the JobPosting dict from a page, or None if there isn't one."""
    for script in response.css('script[type="application/ld+json"]::text').getall():
        try:
            data = json.loads(script, strict=False)
        except json.JSONDecodeError:
            continue
        for block in _all_blocks(data):
            if _is_job_posting(block):
                return block
    return None


def to_item(data, source, source_job_id, url):
    """Turn a JobPosting dict into our RawJobPosting item."""
    salary = _salary(data.get("baseSalary"))
    return RawJobPosting(
        source=source,
        source_job_id=source_job_id,
        url=url,
        scraped_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        title=_text(data.get("title")),
        company=_text(_name(data.get("hiringOrganization"))),
        description=html_to_text(data.get("description", "")),
        locations=_locations(data.get("jobLocation")),
        posted_date=_text(data.get("datePosted"))[:10],
        valid_through=_text(data.get("validThrough"))[:10],
        employment_type=_text(_first(data.get("employmentType"))),
        industry=_text(_first(data.get("industry"))),
        experience_months=_experience_months(data.get("experienceRequirements")),
        salary_min=salary["min"],
        salary_max=salary["max"],
        salary_currency=salary["currency"],
        salary_period=salary["period"],
        skills_listed=_skills(data.get("skills")),
    )


def html_to_text(value):
    """'<p>Know <b>SQL</b> &amp; Excel</p><p>Hindi</p>' -> 'Know SQL & Excel\\nHindi'"""
    text = html.unescape(str(value or ""))
    # Put a line break where paragraphs, list items and <br> were, so words
    # from different lines don't get glued together ("ExcelHindi").
    text = re.sub(r"<br\s*/?>|</(p|li|div|h\d|tr)>", "\n", text, flags=re.IGNORECASE)
    text = html.unescape(remove_tags(text))
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


# ---------------------------------------------------------------------------
# Small helpers - JSON-LD fields can be a string, a dict or a list, so each
# helper accepts all three.
# ---------------------------------------------------------------------------

def _all_blocks(data):
    """JSON-LD may be one object, a list, or an object with an "@graph" list."""
    if isinstance(data, list):
        for entry in data:
            yield from _all_blocks(entry)
    elif isinstance(data, dict):
        yield data
        yield from _all_blocks(data.get("@graph", []))


def _is_job_posting(block):
    types = block.get("@type", [])
    return "JobPosting" in (types if isinstance(types, list) else [types])


def _first(value):
    return value[0] if isinstance(value, list) and value else value


def _text(value):
    return " ".join(str(value).split()) if value not in (None, "") else ""


def _name(value):
    return value.get("name") if isinstance(value, dict) else value


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _locations(value):
    places = value if isinstance(value, list) else [value]
    result = []
    for place in places:
        if not isinstance(place, dict):
            continue
        address = place.get("address", {})
        if isinstance(address, dict):
            parts = [address.get("addressLocality"), address.get("addressRegion")]
            text = ", ".join(_text(part) for part in parts if part)
        else:
            text = _text(address)
        if text:
            result.append(text)
    return result


def _experience_months(value):
    if isinstance(value, dict):
        months = _number(value.get("monthsOfExperience"))
        return int(months) if months is not None else None
    return None


def _salary(value):
    salary = {"min": None, "max": None, "currency": "", "period": ""}
    if not isinstance(value, dict):
        return salary
    amount = value.get("value", {})
    salary["currency"] = _text(value.get("currency"))
    if isinstance(amount, dict):
        salary["min"] = _number(amount.get("minValue", amount.get("value")))
        salary["max"] = _number(amount.get("maxValue", amount.get("value")))
        salary["period"] = _text(amount.get("unitText"))
    else:
        salary["min"] = salary["max"] = _number(amount)
    return salary


def _skills(value):
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list):
        return []
    return [_text(_name(skill)) for skill in value if _text(_name(skill))]
