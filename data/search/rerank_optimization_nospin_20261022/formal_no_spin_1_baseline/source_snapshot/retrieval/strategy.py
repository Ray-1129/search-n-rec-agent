"""Small BM25 inverted index for positive parsed keywords."""
import math
import re
from collections import Counter, defaultdict

def tokenize(text):
    text = re.sub(r"学习款\d+|\[模拟\]", "", text.lower())
    tokens = re.findall(r"[a-z]+|\d+(?:\.\d+)?", text)
    for segment in re.findall(r"[\u4e00-\u9fff]+", text):
        tokens.extend(segment[i:i + 2] for i in range(max(1, len(segment) - 1)))
    return tokens

class Strategy:
    def __init__(self, products):
        self.postings = defaultdict(list)
        self.lengths = []
        for index, product in enumerate(products):
            text = " ".join([product["category"]] * 3 + [product["brand"]] * 2 + [product["title"]])
            terms = Counter(tokenize(text))
            self.lengths.append(sum(terms.values()))
            for term, count in terms.items():
                self.postings[term].append((index, count))
        self.average = sum(self.lengths) / max(1, len(products))
        self.count = len(products)

    def scores(self, parsed):
        # Excluded terms must never become positive evidence.
        return self.score_text(" ".join(parsed.keywords))

    def score_text(self, query):
        terms = sorted(set(tokenize(query)))
        scores = defaultdict(float)
        for term in terms:
            entries = self.postings.get(term, [])
            idf = math.log(1 + (self.count - len(entries) + .5) / (len(entries) + .5))
            for index, frequency in entries:
                norm = frequency + 1.2 * (.25 + .75 * self.lengths[index] / self.average)
                scores[index] += idf * frequency * 2.2 / norm
        return scores
