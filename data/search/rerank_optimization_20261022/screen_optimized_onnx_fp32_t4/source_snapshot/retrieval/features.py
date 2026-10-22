"""Feature schema persisted with the trained towers; no user-ID memorization."""
import numpy as np

PRICE_EDGES = [30, 60, 100, 200, 400]

class Features:
    def __init__(self, categories, brands):
        self.categories = list(categories)
        self.brands = list(brands)
        self.dim = len(self.categories) + len(self.brands) + 7

    def vector(self, categories, brands, price):
        x = np.zeros(self.dim, dtype=np.float32)
        for value in categories:
            if value in self.categories:
                x[self.categories.index(value)] = 1 / max(1, len(categories))
        offset = len(self.categories)
        for value in brands:
            if value in self.brands:
                x[offset + self.brands.index(value)] = 1 / max(1, len(brands))
        offset += len(self.brands)
        x[offset + int(np.searchsorted(PRICE_EDGES, price, side="right"))] = 1
        x[-1] = 1
        return x

    def product_matrix(self, products):
        return np.stack([self.vector([p["category"]], [p["brand"]], p["price"]) for p in products])

    def user_vector(self, user=None, parsed=None):
        categories = user["preferred_categories"] if user else []
        brands = user["preferred_brands"] if user else []
        price = user["budget_target"] if user else 100
        if parsed:
            categories = parsed.categories or categories
            brands = parsed.brands or brands
            brands = [b for b in brands if b not in parsed.excluded_brands]
            if parsed.price_min is not None or parsed.price_max is not None:
                lo = parsed.price_min if parsed.price_min is not None else 0
                hi = parsed.price_max if parsed.price_max is not None else max(lo, price)
                price = (lo + hi) / 2
        return self.vector(categories, brands, price)
