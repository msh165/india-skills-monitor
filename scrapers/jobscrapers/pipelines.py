"""
Steps every scraped posting goes through before it is saved.

These are only basic clean-up steps. The real "is this a good job posting?"
filter for each source comes later, as its own step in the pipeline.
"""

from scrapy.exceptions import DropItem

from jobscrapers.settings import RAW_DATA_DIR


class DropIncompletePostings:
    """A posting without a title or description is useless to the ML model."""

    def process_item(self, item):
        if not item.title or not item.description:
            raise DropItem(f"Missing title or description: {item.url}")
        return item


class SkipAlreadySeenPostings:
    """Remember every posting we have saved, so scheduled runs only keep new ones.

    The ids are stored in data/raw/<spider>/seen_ids.txt, one per line.
    """

    @classmethod
    def from_crawler(cls, crawler):
        pipeline = cls()
        pipeline.crawler = crawler   # gives us access to the running spider
        return pipeline

    def open_spider(self):
        spider = self.crawler.spider
        self.seen_file = RAW_DATA_DIR / spider.name / "seen_ids.txt"
        self.seen_file.parent.mkdir(parents=True, exist_ok=True)
        self.seen_ids = set()
        if self.seen_file.exists():
            self.seen_ids = set(self.seen_file.read_text(encoding="utf-8").split())
        self.new_ids = []

    def process_item(self, item):
        if item.source_job_id in self.seen_ids:
            raise DropItem(f"Already scraped: {item.source_job_id}")
        self.seen_ids.add(item.source_job_id)
        self.new_ids.append(item.source_job_id)
        return item

    def close_spider(self):
        with self.seen_file.open("a", encoding="utf-8") as file:
            for job_id in self.new_ids:
                file.write(job_id + "\n")
        self.crawler.spider.logger.info(f"Saved {len(self.new_ids)} new postings")
