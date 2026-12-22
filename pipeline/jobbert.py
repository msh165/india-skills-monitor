"""
Span extraction with JobBERT, a BERT model pretrained on job ads.

Two fine-tuned versions from the SkillSpan paper (Zhang et al., NAACL 2022):
  jjzha/jobbert_skill_extraction      finds SKILL spans     ("work in a team")
  jjzha/jobbert_knowledge_extraction  finds KNOWLEDGE spans ("Python", "machine learning")

Both label every word B (begins a span), I (inside a span) or O (outside).
We join each B with the I's after it into one span:

    words:  Hands-on  experience  with  machine  learning  and  Python
    labels: O         O           O     B        I         O    B
    spans:  "machine learning", "Python"

Runs on a GPU when there is one (e.g. on Colab), otherwise on the CPU. The models (~440 MB each) are downloaded on first use.
"""

import re

MODELS = {
    "skill": "jjzha/jobbert_skill_extraction",
    "knowledge": "jjzha/jobbert_knowledge_extraction",
}

# Words: letters/digits plus the symbols used in tech names (C++, C#, Node.js, CI/CD),
# or a single punctuation mark.
WORD_PATTERN = re.compile(r"[\w][\w+#.]*[\w+#]|[\w]|[^\w\s]")
WORDS_PER_CHUNK = 200   # BERT reads at most 512 tokens, so long ads are split


class JobBert:
    def __init__(self, kind):
        from transformers import AutoModelForTokenClassification, AutoTokenizer

        self.kind = kind                     # "skill" or "knowledge"
        name = MODELS[kind]
        self.tokenizer = AutoTokenizer.from_pretrained(name)
        self.model = AutoModelForTokenClassification.from_pretrained(name)
        self.model.eval()
        import torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model.to(self.device)
        self.labels = self.model.config.id2label   # {0: "B", 1: "I", 2: "O"}

    def find_spans(self, text):
        """Return [(span text, confidence)] found in `text`."""
        words = [(m.group(), m.start(), m.end()) for m in WORD_PATTERN.finditer(str(text))]
        spans = []
        for first in range(0, len(words), WORDS_PER_CHUNK):
            chunk = words[first:first + WORDS_PER_CHUNK]
            spans.extend(self._spans_in_chunk(str(text), chunk))
        return spans

    def _spans_in_chunk(self, text, words):
        import torch

        if not words:
            return []
        encoded = self.tokenizer([w for w, _, _ in words], is_split_into_words=True,
                                 truncation=True, max_length=512, return_tensors="pt")
        with torch.no_grad():
            inputs = {name: tensor.to(self.device) for name, tensor in encoded.items()}
            probabilities = self.model(**inputs).logits.softmax(dim=-1)[0].cpu()

        # A word may be split into several word-pieces; use the first piece's label.
        word_labels = {}
        for piece, word_index in enumerate(encoded.word_ids()):
            if word_index is not None and word_index not in word_labels:
                best = int(probabilities[piece].argmax())
                word_labels[word_index] = (self.labels[best], float(probabilities[piece][best]))

        spans, current = [], None    # current = [first word, last word, confidences]
        for index in range(len(words)):
            label, confidence = word_labels.get(index, ("O", 1.0))
            if label == "B" or (label == "I" and current is None):
                if current:
                    spans.append(current)
                current = [index, index, [confidence]]
            elif label == "I":
                current[1] = index
                current[2].append(confidence)
            else:
                if current:
                    spans.append(current)
                current = None
        if current:
            spans.append(current)

        result = []
        for start, end, confidences in spans:
            span_text = text[words[start][1]:words[end][2]].strip(" .,;:-/")
            if len(span_text) >= 2 and re.search(r"[A-Za-z]", span_text):   # not just "/" or "-"
                result.append((span_text, round(sum(confidences) / len(confidences), 3)))
        return result
