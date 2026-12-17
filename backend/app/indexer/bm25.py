"""Small dependency-free BM25 with code-aware tokenisation (splits camelCase / snake_case)."""
import math
import re
from collections import Counter, defaultdict

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+")
_PARTS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
STOP = {"the", "a", "an", "of", "to", "in", "is", "and", "or", "for", "on", "with", "this", "that", "it", "be", "as", "by", "at"}


def _stem(t: str) -> str:
    """Very light suffix stripping so 'formatting', 'formats' and 'format' meet. Applied to index and query alike."""
    if t.endswith("ing") and len(t) > 5:
        t = t[:-3]
        if len(t) > 3 and t[-1] == t[-2] and t[-1] not in "aeiouls":
            t = t[:-1]
    elif t.endswith("ed") and len(t) > 4:
        t = t[:-2]
    elif t.endswith("es") and len(t) > 4:
        t = t[:-2]
    elif t.endswith("s") and not t.endswith("ss") and len(t) > 3:
        t = t[:-1]
    return t


def tokenize(text: str) -> list:
    out = []
    for w in _WORD.findall(text):
        low = w.lower()
        parts = [p.lower() for p in _PARTS.findall(w)]
        if len(parts) > 1:
            out.append(low.replace("_", ""))  # whole identifier still matches exactly
        out.extend(_stem(p) for p in parts if p not in STOP and len(p) > 1)
    return out


class BM25:
    def __init__(self, docs: list, k1: float = 1.4, b: float = 0.75):
        self.k1, self.b = k1, b
        self.doc_len = [len(d) for d in docs]
        self.avg = (sum(self.doc_len) / len(docs)) if docs else 0.0
        self.tf = [Counter(d) for d in docs]
        self.postings = defaultdict(list)
        for i, c in enumerate(self.tf):
            for t in c:
                self.postings[t].append(i)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self.postings.items()}

    def scores(self, query_tokens: list) -> dict:
        scores = defaultdict(float)
        for t in set(query_tokens):
            idf = self.idf.get(t)
            if idf is None:
                continue
            for i in self.postings[t]:
                tf = self.tf[i][t]
                norm = tf + self.k1 * (1 - self.b + self.b * self.doc_len[i] / (self.avg or 1))
                scores[i] += idf * tf * (self.k1 + 1) / norm
        return scores
