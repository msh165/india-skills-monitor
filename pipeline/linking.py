"""
Link free text to ESCO with sentence embeddings.

A sentence-transformers model turns any short text into a vector (a list of
384 numbers) so that texts with similar meaning get similar vectors:

    "ML"  ~  "machine learning"  ~  "utilise machine learning"

We embed every ESCO label once (cached on disk), then for each extracted span
pick the ESCO entry whose label is most similar (cosine similarity).
If even the best match is below a threshold, the span is left unlinked
rather than forced onto a wrong ESCO skill.
"""

import hashlib

import numpy as np

from pipeline.esco import CACHE_DIR, all_labels

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"   # small and fast on CPU


class EscoLinker:
    def __init__(self, table, name, threshold, model_name=EMBEDDING_MODEL):
        """`table` is the skills or occupations table from pipeline.esco.
        `model_name` is a Hugging Face name or a folder, e.g. the trained linker in models/."""
        from sentence_transformers import SentenceTransformer

        self.table = table
        self.threshold = threshold
        self.model_name = str(model_name)
        self.model = SentenceTransformer(self.model_name)
        pairs = all_labels(table)
        self.label_texts = [label for label, _ in pairs]
        self.label_rows = np.array([row for _, row in pairs])
        self.label_vectors = self._label_vectors(name)

    def _label_vectors(self, name):
        """Embedding of every ESCO label, cached so it's only computed once."""
        # Another model gives other vectors, so it gets its own cache file.
        key = "\n".join(self.label_texts)
        if self.model_name != EMBEDDING_MODEL:
            key = self.model_name + "\n" + key
        fingerprint = hashlib.md5(key.encode()).hexdigest()[:10]
        cache = CACHE_DIR / f"{name}_vectors_{fingerprint}.npy"
        if cache.exists():
            return np.load(cache)
        print(f"   Embedding {len(self.label_texts):,} ESCO {name} labels (first run only) ...")
        vectors = self.model.encode(self.label_texts, batch_size=256, normalize_embeddings=True,
                                    show_progress_bar=True)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        np.save(cache, vectors)
        return vectors

    def link(self, texts):
        """For each text: (ESCO row number or None, similarity, matched ESCO label)."""
        if not texts:
            return []
        vectors = self.model.encode(list(texts), batch_size=256, normalize_embeddings=True)
        similarities = vectors @ self.label_vectors.T          # cosine, since vectors are normalised
        best = similarities.argmax(axis=1)
        results = []
        for i, label_index in enumerate(best):
            score = float(similarities[i, label_index])
            row = int(self.label_rows[label_index]) if score >= self.threshold else None
            results.append((row, round(score, 3), self.label_texts[label_index]))
        return results
