# CLAUDE.md

India Skills Monitor (prototype): a dashboard, modelled on Cedefop's Skills OVATE, showing which skills Indian online job ads ask for. Student research project. Python 3.13 on Windows, virtualenv in `venv/`.

`README.md` has the user-facing setup and the full column list of the output tables. This file covers how the parts fit together and what is easy to get wrong.

## Commands

Run from the project root unless noted.

```powershell
venv\Scripts\Activate.ps1
pip install -r requirements.txt      # install CPU torch and en_core_web_sm first, see the comments in that file

python -m pipeline.run               # scraped CSVs -> data/*.csv (JobBERT + ESCO if data/esco/ exists, else keywords)
python -m pipeline.run --keywords    # force the fast keyword method, no models
python dashboard/app.py              # http://127.0.0.1:5000

pytest                                              # pipeline + dashboard tests (~40 s, mostly model loading)
pytest tests/test_pipeline.py tests/test_dashboard.py   # the quick ones
pytest tests/test_pipeline.py::test_parse_salary        # one test

cd scrapers; pytest                  # the Scrapy project has its own pytest.ini and tests
```

Run the pipeline as a module (`-m pipeline.run`), not as a script: it uses `from pipeline import ...`. The dashboard is the opposite: `app.py` does `import charts, queries`, so it runs as a script and is not a package.

## Data flow

```
x.ipynb (Selenium)  ->  data/raw/naukri/search_<keyword>_<date>.csv
                              |
                    pipeline/run.py
                      naukri.py       load all search_*.csv, dedupe, clean
                      skills.py       keyword method   \  one or the
                      extract.py      JobBERT + ESCO   /  other
                              |
        data/jobs.csv + data/job_skills.csv (+ data/unlinked_spans.csv, model method only)
                              |
                    dashboard/ (Flask + pandas + Plotly)
```

The two CSVs are the only contract between pipeline and dashboard. A new extraction method or source only has to write the same columns. Everything in `data/` is git-ignored and regenerated.

### 1. Scraping

**`x.ipynb` is the scraper that works.** It opens a real Chrome window, reads job cards for each of the `KEYWORDS` (cell 2, grouped by domain) with Naukri's `?jobAge=30` filter, and saves one CSV per keyword and day. It keeps opening pages until each of the last 4 weeks has `ADS_PER_WEEK` ads (between `MIN_PAGES` and `MAX_PAGES`), so the number of ads per week is a sampling choice, not demand: compare shares within a week. The first 6 digits of a `job_id` are the creation date (DDMMYY); `posted_date()` uses it when it agrees with Naukri's "2 weeks ago" label, otherwise the ad was re-posted and the label is used. Keywords already saved today are skipped, so it can be rerun after a stop. It only sees search cards, so descriptions are short and cut off with `...`. `naukri html` (no extension) is a saved copy of a results list with 20 cards, useful for checking CSS selectors.

**`scrapers/` (Scrapy) is a separate route that is not connected to the pipeline:**
- It writes `data/raw/naukri/<timestamp>.jsonl` in the `RawJobPosting` format (`items.py`). `pipeline/naukri.py` only reads `search_*.csv`, with different columns, so nothing consumes the JSONL.
- It currently saves nothing. It relies on a schema.org `JobPosting` JSON-LD block in each job page, and the pages cached in `.scrapy_cache/` (Nov 2026) are JavaScript shells without one. The tests pass because they use a hand-made `sample_job_page.html`.
- Flow: robots.txt -> `jobDescPages*` sitemaps -> `/job-listings-` pages -> `jobposting.py` -> item pipelines (drop incomplete, skip ids in `seen_ids.txt`).
- `settings.py` is deliberately polite: obeys robots.txt, 3 s delay, one request at a time, honest User-Agent. Keep it that way. Pages are cached for 24 h; use `-s HTTPCACHE_ENABLED=False` for scheduled runs.

### 2. Cleaning (`pipeline/naukri.py`)

Drops rows with no id or title, keeps the newest copy of each `job_id` (by `scraped_on`), and drops ads whose cities are all in `OUTSIDE_INDIA`. Emails and phone numbers are stripped from the title and description. Text becomes numbers: experience in years, salary in lakh per annum (empty if not disclosed).

`locations.py` splits the location into work mode, cities and states. `state` is the first listed state, or `Remote`, `Not stated` or `Unknown`. The pipeline prints cities with an unknown state; add them to `CITY_TO_STATE` or `MORE_CITIES`. Names shared by several states (Nagar, Una) are left out on purpose.

### 3. Skills and occupations

`run.py` picks the method: models if `esco.esco_available()` finds all five ESCO CSVs under `data/esco/` (sub-folders are fine), otherwise keywords.

| | Keyword method | Model method |
|---|---|---|
| Skills | `skills.py`: Naukri tags, then known names in title + description | `extract.py`: ESCO dictionary, Indian terms, tags, two JobBERT models |
| `method` values | `tag`, `text` | `esco_dictionary`, `india_dictionary`, `naukri_tag`, `jobbert_knowledge`, `jobbert_skill` |
| Occupation | title rules in `occupations.py` | nearest ESCO occupation (similarity >= 0.55), falling back to the rules |
| Extra columns | none | `esco_uri`, `span`, `confidence` |

Model method, per ad:
1. `job_text()` joins the cleaned title and the description, minus its broken last word.
2. `esco.DictionaryMatcher` looks up lemmatised runs of 1-6 words, longest first.
3. `jobbert.py` tags words B/I/O and joins them into spans (200 words per chunk, CPU).
4. JobBERT spans and tags go to `linking.EscoLinker`: MiniLM embeddings, nearest ESCO label, accepted at cosine >= 0.75 (`SKILL_LINK_THRESHOLD`). The rest go to `unlinked_spans.csv` for review rather than being forced onto a wrong skill.
5. `one_row_per_skill` keeps each (job, skill) once, preferring the earliest method in `METHOD_ORDER`.

`INDIAN_SKILLS` in `extract.py` covers terms ESCO lacks (Tally, GST, TDS, ...) and bypasses linking. The keyword method has its own lists in `skills.py`: `ALIASES` (spellings), `NOT_SKILLS` (tag noise), `DIGITAL`, `TRANSVERSAL`. `skills_from_tags` is used by both methods.

`skill_type` is always `Technical`, `Digital` or `Transversal`. `occupation_group` is an NCO-2015 division, taken from the first digit of the ISCO-08 code.

The first model run downloads about 1 GB of models and builds caches in `data/esco/cache/`. The dictionary cache refreshes only when `skills_en.csv` is newer than it, so **delete `dictionary_lookup.pkl` after changing `lemmatise()` or the lookup logic**. The embedding caches are keyed by the label text but not the model name, so delete the `.npy` files if you change `EMBEDDING_MODEL`.

### 4. Dashboard (`dashboard/`)

- `app.py`: one function per page (`/`, `/skills`, `/occupations`, `/regions`, `/data`), plus `/download/<jobs|job_skills>.csv` and `/plotly.js` (served from the Python package, so it works offline).
- `queries.py`: all loading, filtering and summary tables. `load_data()` re-reads the CSVs when their modified time changes, so a pipeline run shows up on refresh without a restart.
- Trends are weekly: `queries.week_start()` counts 7-day weeks back from the newest ad and leaves out incomplete ones. Compare shares, not counts, and ideally within one occupation group.
- `charts.py`: summary table -> Plotly figure as a dict.
- `templates/`: `base.html` has the nav and shared filter bar; `_macros.html` has cards, tiles and pickers. `static/dashboard.js` draws the charts and handles dark mode.

Filters live in the URL (`source`, `state`, `occupation_group`, `period`). `/regions` ignores the global `state` filter because it has its own `region` picker.

**Adding a chart:** write a summary function in `queries.py`, add it to the page's `charts={...}` dict through a `charts.py` helper, then put `chart_card("<same key>", ...)` in the template. The JS matches the key to `<div id="chart-<key>">`.

### 5. Training (`training/`)

Fine-tunes the models on Google Colab; `training/README.md` has the steps and labelling rules.
- `prepare.py` makes ESCO training pairs and the files to label in `data/training/`. It never overwrites `label_*.csv`: they can't be regenerated. The answers in `label_skills.csv` were filled in by Claude (2026-12-21), not by a person; any report or model card must say so.
- `check_labels.py` validates the labels and packs `colab_upload.zip`. The train/validation/test split is a hash of the text, so it stays fixed; don't change `split_of`.
- `1_train_skill_linker.ipynb` fine-tunes the ESCO matching model (the weakest step), `2_train_jobbert.ipynb` JobBERT (optional).
- The linker is trained on text with and without the job title (`with_job()`: `civil | job: civil engineer`). **The pipeline doesn't use the trained models yet.** `EscoLinker.link` only gets the text, so using job titles needs a change in `extract.py`, plus the new threshold from `linker_settings.json`.

## Rules to keep

- **Read `job_id` as a string** (`dtype=str`). Ids have leading zeros, such as `061125018030`.
- Never store personal data: new text fields must go through `remove_personal_data`.
- The dashboard must work before the first pipeline run. New columns it needs also belong in `queries.empty_data()`.
- Write output through `save_csv` in `run.py` (temp file, then rename) so the dashboard never reads half a file.
- Import heavy libraries (torch, transformers, spaCy, sentence-transformers) inside functions so the keyword method stays fast and works without them.
- Match skill names as whole words, so `rag` doesn't match `storage`.
- Only link to scraped URLs that start with `http://` or `https://` (see `data.html`).
- Code style: small functions, a docstring with an input -> output example, plain-English comments.

## Tests

- `tests/test_extraction.py` uses a tiny ESCO sample in `tests/fixtures/esco/`. Tests needing spaCy or JobBERT skip themselves if the library or model isn't available.
- `test_job_titles_link_to_the_original_ad` reads the real `data/jobs.csv` and fails if the pipeline has never been run.

## Current state (December 2026)

- `data/raw/naukri/` holds one 30-day scrape of 31 keywords (`*_last30days_2026-12-21.csv`). Five busy keywords (accountant, business development manager, customer support executive, relationship manager, sales executive) hit `MAX_PAGES`, so they have almost no ads older than 2 weeks.
- The committed `data/jobs.csv` and `data/job_skills.csv` (used by the Render deploy) come from the model method run on Colab with the trained linker (`training/3_run_pipeline_on_colab.ipynb`), then the extended title rules applied to the jobs ESCO could not match. A full local CPU run takes about an hour.
- Earlier scrapes are in `data/raw/naukri/old_scrapes/`, which the pipeline doesn't read. They date "3+ weeks ago" ads as 21 days old though most are months older: don't move them back.
- `data/esco/` was built from the official ESCO API (v1.2.0, English), not the website zip, because the download was failing. It has only the columns `pipeline/esco.py` uses.
- `data/esco/occupationSkillRelations_en.csv` also comes from the API. Only `training/prepare.py` uses it.
