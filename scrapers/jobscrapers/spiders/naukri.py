"""
Naukri.com spider.

How it finds jobs
    Naukri's search result pages are built by JavaScript, so their HTML has no
    job links in it. Instead, this spider uses the sitemaps that Naukri lists
    in its robots.txt - the files Naukri publishes so that search engines can
    find every job page. Each job page then contains a schema.org JobPosting
    block, which `jobposting.py` turns into an item.

Run (from the scrapers/ folder)
    scrapy crawl naukri -s CLOSESPIDER_ITEMCOUNT=20      # quick test: 20 jobs
    scrapy crawl naukri -a days=1                        # only jobs updated in the last day
    scrapy crawl naukri -a urls_file=my_urls.txt         # specific job pages, one URL per line

Output
    data/raw/naukri/<date and time>.jsonl
"""

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import scrapy
from scrapy.spiders import SitemapSpider

from jobscrapers.jobposting import find_job_posting, to_item


class NaukriSpider(SitemapSpider):
    name = "naukri"
    allowed_domains = ["naukri.com"]

    # Scrapy reads the "Sitemap:" lines from robots.txt and follows them.
    sitemap_urls = ["https://www.naukri.com/robots.txt"]

    sitemap_rules = [
        # Naukri's main sitemap (sitemap/sitemap.xml) lists its job sitemaps,
        # e.g. jobDescPagesBangalore.xml, as if they were normal pages. This
        # rule tells Scrapy to open them as sitemaps (`_parse_sitemap` is
        # Scrapy's own sitemap reader). Other sitemaps, like company pages,
        # are skipped.
        (r"/sitemap/jobDescPages", "_parse_sitemap"),
        # Pages whose URL contains "/job-listings-" are job postings.
        (r"/job-listings-", "parse_job"),
    ]

    def __init__(self, days="7", urls_file=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_age = timedelta(days=int(days))
        self.urls_file = urls_file

    async def start(self):
        """With -a urls_file=..., scrape those pages instead of the sitemaps."""
        if self.urls_file:
            for url in Path(self.urls_file).read_text(encoding="utf-8").split():
                yield scrapy.Request(url, callback=self.parse_job)
        else:
            async for request in super().start():
                yield request

    def sitemap_filter(self, entries):
        """Skip sitemap entries older than `days`, so each run only fetches recent jobs."""
        oldest_allowed = datetime.now(timezone.utc) - self.max_age
        for entry in entries:
            last_modified = parse_date(entry.get("lastmod"))
            if last_modified is None or last_modified >= oldest_allowed:
                yield entry

    def parse_job(self, response):
        data = find_job_posting(response)
        if data is None:
            self.logger.warning(f"No JobPosting data on {response.url}")
            return
        yield to_item(data, source="naukri", source_job_id=job_id_from_url(response.url), url=response.url)


def job_id_from_url(url):
    """'.../job-listings-data-analyst-acme-pune-2-to-5-years-120624500123?src=x' -> '120624500123'"""
    match = re.search(r"-(\d+)/?(?:[?#]|$)", url)
    return match.group(1) if match else url


def parse_date(text):
    """Sitemap dates look like '2026-11-20' or '2026-11-20T10:30:00+05:30'."""
    if not text:
        return None
    try:
        date = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return date if date.tzinfo else date.replace(tzinfo=timezone.utc)
