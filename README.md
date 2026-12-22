# India Skills Monitor (prototype)

A Skills OVATE–style dashboard for Indian online job postings.

```
x.ipynb (Selenium)      pipeline/naukri.py     pipeline/skills.py         pipeline/run.py      dashboard/
scrape Naukri search -> clean + filter      -> extract skills          -> data/jobs.csv     -> charts
data/raw/naukri/*.csv   (dedupe, India only,   (Naukri tags + keyword      data/job_skills.csv  (reloads when
                         no personal data)      matching; JobBERT later)                         files change)
```

## Run it

```
venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1. scrape: run x.ipynb top to bottom  -> data/raw/naukri/search_<keyword>_<date>.csv
# 2. process every scrape so far:
python -m pipeline.run
# 3. dashboard (leave it running - it picks up new pipeline output on refresh):
python dashboard/app.py                 # open http://127.0.0.1:5000

pytest                                  # tests for the pipeline and dashboard
```

## Skill extraction (JobBERT + ESCO)

One-time setup:
1. Download ESCO from https://esco.ec.europa.eu/en/use-esco/download - **v1.2, English, CSV** - and unzip into `data/esco/`.
2. The first `python -m pipeline.run` downloads the models (~1 GB) and builds caches in `data/esco/cache/` (a few minutes). Later runs are fast.

| method (in `job_skills.csv`) | how | file |
|---|---|---|
| `esco_dictionary` | baseline: ESCO labels + alt-labels found in the text, after lowercasing and lemmatising (spaCy), longest n-gram first | `pipeline/esco.py` |
| `india_dictionary` | Indian tools / terms ESCO doesn't name (Tally, GST filing, TDS, ...) | `pipeline/extract.py` |
| `jobbert_knowledge`, `jobbert_skill` | span extraction with JobBERT fine-tuned on SkillSpan (`jjzha/jobbert_*_extraction`) | `pipeline/jobbert.py` |
| `naukri_tag` | Naukri's own skill tags | `pipeline/skills.py` |

Spans from JobBERT and tags are linked to the nearest ESCO skill with sentence-transformers (`all-MiniLM-L6-v2`, cosine similarity >= 0.75, `pipeline/linking.py`). Spans below the threshold are written to `data/unlinked_spans.csv` for review instead of being forced onto a wrong skill.
Job titles are matched to ESCO occupations the same way; the ISCO-08 code gives the NCO-2015 division.

Without ESCO, or with `python -m pipeline.run --keywords`, the pipeline uses the simple keyword method so the dashboard always works.

## The dataset (what the pipeline must produce)

**data/jobs.csv** - one row per posting

| column | example |
|---|---|
| job_id | 061125018030 (Naukri's own id) |
| source | naukri |
| posted_date | 2026-11-19 (approximate - Naukri shows "1 week ago") |
| title, company | Gen AI Developer, Capgemini |
| occupation, occupation_group | AI / Software Engineer, Professionals (NCO-2015 division) |
| state, city | Uttar Pradesh, Noida (first listed location) |
| all_cities, all_states | Noida; Pune; Chennai |
| work_mode | Hybrid / On-site / Remote / Not stated |
| experience_years, experience_max_years | 2, 7 |
| salary_min_lpa, salary_max_lpa | 8.0, 18.0 (empty when not disclosed) |
| short_description, tags, url, search_keyword, scraped_on | as scraped |

**data/job_skills.csv** - one row per skill found in a posting

| column | example |
|---|---|
| job_id | 061125018030 |
| skill | LangChain |
| skill_type | Technical / Digital / Transversal |
| method | `tag` (Naukri's skill tags) or `text` (found in title/description) |

Any future extraction method (JobBERT + ESCO) only has to write rows in this same format - the dashboard needs no changes.

## Scrapers (Scrapy)

```
cd scrapers
scrapy crawl naukri -s CLOSESPIDER_ITEMCOUNT=20   # quick test run, 20 jobs
scrapy crawl naukri -a days=1                     # scheduled run: jobs from the last day
pytest                                            # offline tests
```

Each run writes `data/raw/<source>/<timestamp>.jsonl` (one raw posting per line).
`data/raw/<source>/seen_ids.txt` remembers what was already saved, so repeated runs only add new jobs.

| file | what it does |
|---|---|
| `scrapers/jobscrapers/spiders/naukri.py` | finds Naukri job pages through the sitemaps in its robots.txt |
| `scrapers/jobscrapers/jobposting.py` | reads the schema.org JobPosting block from any job page (shared by all sources) |
| `scrapers/jobscrapers/items.py` | the raw posting format every spider produces |
| `scrapers/jobscrapers/pipelines.py` | drops incomplete postings and ones already scraped |
| `scrapers/jobscrapers/settings.py` | polite-crawling settings: obeys robots.txt, 3 s delay, honest User-Agent |

## Code layout

| file | what it does |
|---|---|
| `dashboard/app.py` | Flask routes - one function per page |
| `dashboard/queries.py` | pandas: loading, filtering, and every summary table |
| `dashboard/charts.py` | turns a summary table into a Plotly chart |
| `dashboard/templates/` | HTML pages (Jinja) |
| `dashboard/static/` | CSS and the small script that draws the charts |
