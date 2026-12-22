"""
Offline tests - no internet needed.  Run from the scrapers/ folder:  pytest
"""

from pathlib import Path

from scrapy.http import HtmlResponse, XmlResponse

from jobscrapers.jobposting import find_job_posting, html_to_text, to_item
from jobscrapers.spiders.naukri import NaukriSpider, job_id_from_url

JOB_URL = "https://www.naukri.com/job-listings-data-analyst-example-analytics-bengaluru-2-to-5-years-201126500123"


def fake_response(html, url=JOB_URL):
    return HtmlResponse(url=url, body=html.encode("utf-8"), encoding="utf-8")


def sample_page():
    return fake_response((Path(__file__).parent / "sample_job_page.html").read_text(encoding="utf-8"))


def test_reads_every_field_from_a_job_page():
    item = to_item(find_job_posting(sample_page()), "naukri", "201126500123", JOB_URL)

    assert item.title == "Data Analyst"
    assert item.company == "Example Analytics Pvt Ltd"
    assert item.locations == ["Bengaluru, Karnataka", "Pune, Maharashtra"]
    assert item.posted_date == "2026-11-20"
    assert item.experience_months == 24
    assert (item.salary_min, item.salary_max, item.salary_currency) == (600000, 900000, "INR")
    assert item.skills_listed == ["SQL", "MS Excel", "Power BI"]
    assert "Strong SQL & Excel" in item.description
    assert "<" not in item.description


def test_spider_yields_one_item_per_job_page():
    items = list(NaukriSpider().parse_job(sample_page()))
    assert len(items) == 1
    assert items[0].source_job_id == "201126500123"


def test_page_without_job_data_gives_nothing():
    page = fake_response("<html><body>Not a job</body></html>")
    assert list(NaukriSpider().parse_job(page)) == []


def test_job_id_from_url():
    assert job_id_from_url(JOB_URL) == "201126500123"
    assert job_id_from_url(JOB_URL + "?src=jobsearch&sid=1") == "201126500123"


def test_html_to_text():
    assert html_to_text("<p>Know <b>SQL</b> &amp; Excel</p><p>Hindi</p>") == "Know SQL & Excel\nHindi"


def test_main_sitemap_leads_to_job_sitemaps_only():
    # Same layout as Naukri's real sitemap/sitemap.xml: job sitemaps listed as <url> entries.
    main_sitemap = XmlResponse(
        url="https://www.naukri.com/sitemap/sitemap.xml",
        body=b"""<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://www.naukri.com/sitemap/company-pages.xml</loc></url>
          <url><loc>https://www.naukri.com/sitemap/jobDescPagesBangalore.xml</loc></url>
          <url><loc>https://www.naukri.com/sitemap/jobDescPagesPune-1.xml.gz</loc></url>
        </urlset>""",
    )
    spider = NaukriSpider()
    requests = list(spider._parse_sitemap(main_sitemap))

    assert [request.url for request in requests] == [
        "https://www.naukri.com/sitemap/jobDescPagesBangalore.xml",
        "https://www.naukri.com/sitemap/jobDescPagesPune-1.xml.gz",
    ]
    assert all(request.callback == spider._parse_sitemap for request in requests)


def test_job_sitemap_leads_to_job_pages():
    job_sitemap = XmlResponse(
        url="https://www.naukri.com/sitemap/jobDescPagesBangalore.xml",
        body=f"""<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>{JOB_URL}</loc><lastmod>2099-01-01</lastmod></url>
        </urlset>""".encode(),
    )
    spider = NaukriSpider()
    requests = list(spider._parse_sitemap(job_sitemap))

    assert [request.url for request in requests] == [JOB_URL]
    assert requests[0].callback == spider.parse_job


def test_sitemap_filter_skips_old_entries():
    spider = NaukriSpider(days="7")
    entries = [
        {"loc": "new", "lastmod": "2099-01-01"},
        {"loc": "old", "lastmod": "2001-01-01"},
        {"loc": "no-date"},
    ]
    assert [entry["loc"] for entry in spider.sitemap_filter(entries)] == ["new", "no-date"]
