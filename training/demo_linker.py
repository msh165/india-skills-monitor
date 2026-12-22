"""
Demo: compare the trained skill linker with the original model on a few job-ad phrases.

1. Download the folder india-esco-skill-linker from Google Drive (india-skills-models/)
   and unzip it into models/ in the project folder, so models/india-esco-skill-linker/ exists.
2. Run from the project folder:
       python -m training.demo_linker
       python -m training.demo_linker "pcb designing" "Electrical Engineer"     # your own phrase and job title

For each phrase it prints the ESCO skill each model picks, with its similarity.
Below the threshold the model says "(no match)".
"""

import json
import sys
from pathlib import Path

from training.prepare import with_job

PROJECT = Path(__file__).resolve().parent.parent
TRAINED = PROJECT / "models" / "india-esco-skill-linker"
ORIGINAL = "sentence-transformers/all-MiniLM-L6-v2"
ORIGINAL_THRESHOLD = 0.75          # what the pipeline uses today

# (phrase, job title) pairs that the original model got wrong in the pipeline, plus easy ones
EXAMPLES = [
    ("civil", "Civil Engineer"),
    ("bed", "Teacher"),
    ("operations", "Store Manager"),
    ("manpower handling", "Production Supervisor"),
    ("excel", "Accountant"),
    ("python", "Data Analyst"),
    ("patient care", "Staff Nurse"),
    ("cold calling", "Business Development Manager"),
]


def load_esco_names():
    """ESCO skill names (preferred names only, so the demo is quick on a laptop)."""
    from pipeline import esco
    return list(esco.load_skills()["label"])


def best_matches(model, names, name_vectors, texts):
    """For each text: (best ESCO name, similarity)."""
    vectors = model.encode(texts, normalize_embeddings=True)
    similarity = vectors @ name_vectors.T
    return [(names[row.argmax()], float(row.max())) for row in similarity]


def show(label, match, threshold):
    name, similarity = match
    shown = name if similarity >= threshold else "(no match)"
    return f"{label:<10} {shown:<45} {similarity:.2f}"


def main(examples):
    from sentence_transformers import SentenceTransformer

    if not TRAINED.exists():
        sys.exit(f"Trained model not found in {TRAINED}. See step 1 at the top of this file.")
    settings = json.loads((TRAINED / "linker_settings.json").read_text(encoding="utf-8"))
    use_job = settings["best_input"] == "query"
    names = load_esco_names()

    print(f"Loading models and encoding {len(names):,} ESCO skills (about a minute) ...")
    original, trained = SentenceTransformer(ORIGINAL), SentenceTransformer(str(TRAINED))
    original_vectors = original.encode(names, batch_size=256, normalize_embeddings=True)
    trained_vectors = trained.encode(names, batch_size=256, normalize_embeddings=True)

    phrases = [text.lower() for text, _ in examples]
    trained_inputs = [with_job(text, job) if use_job else text.lower() for text, job in examples]
    before = best_matches(original, names, original_vectors, phrases)
    after = best_matches(trained, names, trained_vectors, trained_inputs)

    print(f"Trained model input: {'phrase + job title' if use_job else 'phrase only'}, "
          f"threshold {settings['threshold']}\n")
    for (text, job), old, new in zip(examples, before, after):
        print(f'"{text}"  (job: {job})')
        print("  " + show("original", old, ORIGINAL_THRESHOLD))
        print("  " + show("trained", new, settings["threshold"]))


if __name__ == "__main__":
    args = sys.argv[1:]
    main([(args[0], args[1])] if len(args) == 2 else EXAMPLES)
