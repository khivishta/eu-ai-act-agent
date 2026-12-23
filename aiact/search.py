"""Keyword search over the law, using the BM25 ranking formula.

BM25 scores a passage higher when it contains rare words from the query. It needs no
model and no database, so it is a fair baseline to compare with vector search later.
"""

import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache

from aiact import law

# Standard BM25 settings: K1 limits the effect of repeated words, B corrects for length.
K1 = 1.5
B = 0.75

STOPWORDS = set(
    """
    a an and any are as at be by can do does for from has have how i if in is it its my of on or
    our shall such that the their this to we what when where which who will with you your
    au aux avec ce ces cette dans de des du elle en est et il ils la le les leur leurs ma mon nos
    notre nous ou par pour quand que quel quelle quelles quels qui sa se ses son sont sur un une
    vos votre vous
    """.split()
)


def tokenize(text: str) -> list[str]:
    """Lower case, no accents, no common words, no plural "s"."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    words = re.findall(r"[a-z0-9]+", text)
    words = [word[:-1] if len(word) > 3 and word.endswith("s") else word for word in words]
    return [word for word in words if len(word) > 1 and word not in STOPWORDS]


class Index:
    def __init__(self, passages: list[law.Passage]) -> None:
        self.passages = passages
        self.counts = [Counter(tokenize(f"{p.reference} {p.title} {p.text}")) for p in passages]
        self.lengths = [sum(count.values()) for count in self.counts]
        self.average_length = sum(self.lengths) / len(passages)
        self.document_frequency = Counter(word for count in self.counts for word in count)

    def _score(self, position: int, words: set[str]) -> float:
        count = self.counts[position]
        length = 1 - B + B * self.lengths[position] / self.average_length
        score = 0.0
        for word in words & count.keys():
            frequency = self.document_frequency[word]
            rarity = math.log(1 + (len(self.passages) - frequency + 0.5) / (frequency + 0.5))
            score += rarity * count[word] * (K1 + 1) / (count[word] + K1 * length)
        return score

    def search(self, query: str, limit: int = 5) -> list[law.Passage]:
        words = set(tokenize(query))
        scores = [(self._score(i, words), i) for i in range(len(self.passages))]
        best = sorted((item for item in scores if item[0] > 0), key=lambda item: (-item[0], item[1]))
        return [self.passages[i] for _, i in best[:limit]]


@lru_cache
def index(language: str) -> Index:
    return Index([passage for section in law.load(language) for passage in section.passages])
