# Training the models

| | Notebook 1: skill linker | Notebook 2: JobBERT |
|---|---|---|
| Job | matches a text ("Civil") to an ESCO skill ("civil engineering") | finds skill phrases in a sentence |
| Why | the weakest step now: "BEd" becomes "make the beds" | adds few skills now, because descriptions are short |
| Your labels | `label_skills.csv` (needed) | `label_sentences.csv` (needed to be better than the current models) |
| Priority | **do this first** | optional |

## Steps

1. `python -m training.prepare` makes the files in `data/training/`. (Already done. It never overwrites your labels.)
2. Label `data/training/label_skills.csv` by hand (see below).
3. `python -m training.check_labels` checks your labels and makes `data/training/colab_upload.zip`.
4. On https://colab.research.google.com: File > Upload notebook > `1_train_skill_linker.ipynb`.
5. Runtime > Change runtime type > **T4**. Run all, and choose `colab_upload.zip` when asked. This is a trial run.
6. If it finishes without errors: change to **A100**, set `TRIAL_RUN = False` and `SHUT_DOWN = True`, and run all again
   (a new machine asks for the zip again).
7. The model and `results.csv` are in Google Drive, in `india-skills-models/`.
8. Happy with the results? Set `UPLOAD = True` in a new run to put it on Hugging Face as a private model.

## How to label skills

Open `label_skills.csv` in Excel. Each row has a text, the job title it is most often seen with, and up to 8 ESCO skills.
Fill in the `answer` column:

| You type | Meaning |
|---|---|
| `3` | option 3 is right |
| `2,5` | options 2 and 5 are both right |
| `0` | this isn't a skill, or ESCO has no skill for it (AWS, bachelor, BPO) |
| `civil engineering` | none of the options, but this ESCO skill is right (exact name, search on https://esco.ec.europa.eu) |
| `?` or empty | not sure, leave it out |

- Think of the job title: "civil" for a Civil Engineer is civil engineering, not civil law.
- Don't pick something that is only roughly related. If nothing really fits, use `0`.
- **The current answers were filled in by an AI assistant (Claude) on 2026-12-21, not by a person.** Say so in the report.
  The scores then mean "agrees with Claude". Correct any answer you disagree with, and update the model card text in notebook 1
  if you have checked them all yourself.
- Ask a classmate to label the same 50 rows separately, and report how often you agree. Examiners like this.
- Save as **CSV UTF-8**. Close Excel before running `check_labels`.

Half of your labels are only used for the final test, 20% to choose the threshold and 30% for training.
The split depends on the text itself, so it stays the same when you add more labels.

## How to mark up sentences (only for notebook 2)

Open `label_sentences.csv`. In the `marked` column, put brackets around each phrase, then type `x` in `done`:

    Must {{know Excel}} and [[manage a sales team]]        <- wrong: "know" isn't part of the knowledge
    Must know {{Excel}} and [[manage a sales team]]        <- right

- `[[ ]]` for a **skill**: something you do, or a personal quality (manage a sales team, communicate clearly)
- `{{ }}` for **knowledge**: something you know (Excel, accounting, nursing)
- Sentences with nothing to mark count too: just type `x`.

## Rules

- Don't upload the scraped ads or these label files anywhere public. The notebooks only upload the model.
- Choose settings by the validation score. Look at the test score once, at the end.
- JobBERT's Hugging Face page states no licence: ask its author before publishing a model built on it.
