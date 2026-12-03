"""BM25 Okapi écrit sans framework (composant « sans framework » du sujet).

score(q, d) = Σ_t idf(t) · tf(t,d)·(k1+1) / (tf(t,d) + k1·(1 − b + b·|d|/avgdl))
idf(t)      = ln(1 + (N − df(t) + 0,5) / (df(t) + 0,5))
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

STOPWORDS = set("""
a au aux avec ce ces cette d dans de des du elle en est et etre il ils je l la le les
leur lui ma mais me meme mes moi mon ne nos notre nous on ou par pas pour qu que qui
s sa se ses son sont sur ta te tes toi ton tu un une vos votre vous y c j m n t
est-ce ai as avons avez ont suis es sommes etes ete fait faire peut peuvent doit
quel quelle quels quelles comment combien quand si plus tres tout tous toute toutes
""".split())


def fold(text: str) -> str:
    """minuscules, sans accents, apostrophes typographiques normalisées."""
    text = text.lower().replace("’", "'")
    text = unicodedata.normalize("NFD", text)
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def stem(tok: str) -> str:
    """Racinisation française minimale : pluriels et quelques suffixes."""
    if tok.isdigit() or len(tok) <= 3:
        return tok
    for suf in ("ements", "ement", "ations", "ation", "euses", "euse", "eaux", "aux",
                "ees", "ee", "es", "s", "x", "e"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 4:
            return tok[: -len(suf)]
    return tok


def tokenize(text: str) -> list[str]:
    # garde ensemble les nombres « 38 000 » et les sigles « eco-ptz »
    text = re.sub(r"(?<=\d)[\s .](?=\d{3}\b)", "", fold(text))
    toks = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text)
    return [stem(t) for t in toks if t not in STOPWORDS]


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [tokenize(d) for d in docs]
        self.tf = [Counter(d) for d in self.docs]
        self.len = [len(d) for d in self.docs]
        self.avgdl = sum(self.len) / max(len(self.docs), 1)
        n = len(self.docs)
        df = Counter(t for d in self.tf for t in d)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> list[float]:
        q = tokenize(query)
        out = []
        for tf, dl in zip(self.tf, self.len):
            s = 0.0
            norm = self.k1 * (1 - self.b + self.b * dl / self.avgdl)
            for t in q:
                f = tf.get(t)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + norm)
            out.append(s)
        return out

    def search(self, query: str, k: int) -> list[tuple[int, float]]:
        s = self.scores(query)
        top = sorted(range(len(s)), key=lambda i: s[i], reverse=True)[:k]
        return [(i, s[i]) for i in top if s[i] > 0]
