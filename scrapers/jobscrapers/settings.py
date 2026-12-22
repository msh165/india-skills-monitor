"""
Scrapy settings shared by every job-site spider.

The main goal is to be a polite, honest crawler:
  - obey robots.txt
  - say who we are in the User-Agent
  - crawl slowly, one request at a time per site
"""

from pathlib import Path

BOT_NAME = "jobscrapers"
SPIDER_MODULES = ["jobscrapers.spiders"]
NEWSPIDER_MODULE = "jobscrapers.spiders"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"

# --- Politeness ------------------------------------------------------------
ROBOTSTXT_OBEY = True
USER_AGENT = "IndiaSkillsMonitor/0.1 (student research project; non-commercial)"
CONCURRENT_REQUESTS_PER_DOMAIN = 1
DOWNLOAD_DELAY = 3                 # seconds between requests to the same site
AUTOTHROTTLE_ENABLED = True        # slow down further if the site gets slow
AUTOTHROTTLE_START_DELAY = 3
AUTOTHROTTLE_MAX_DELAY = 30
RETRY_TIMES = 2

# While developing, keep a copy of every page we download so re-running the
# spider doesn't hit the site again. Turn off for scheduled runs:
#   scrapy crawl naukri -s HTTPCACHE_ENABLED=False
HTTPCACHE_ENABLED = True
HTTPCACHE_DIR = str(PROJECT_ROOT / ".scrapy_cache")
HTTPCACHE_EXPIRATION_SECS = 24 * 60 * 60

# --- What happens to each scraped posting ----------------------------------
ITEM_PIPELINES = {
    "jobscrapers.pipelines.DropIncompletePostings": 100,
    "jobscrapers.pipelines.SkipAlreadySeenPostings": 200,
}

# Each run writes a new file: data/raw/<spider name>/<date and time>.jsonl
FEEDS = {
    str(RAW_DATA_DIR / "%(name)s" / "%(time)s.jsonl"): {
        "format": "jsonlines",
        "encoding": "utf8",
        "mode": "create",
    },
}

LOG_LEVEL = "INFO"
MEMUSAGE_ENABLED = False   # this extension doesn't work on Windows
FEED_EXPORT_ENCODING = "utf-8"
