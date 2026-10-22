"""Two independently learned MLP towers, dot-product retrieval, BPR training."""
import numpy as np

class TwoTower:
    def __init__(self, input_dim, hidden_dim=48, embedding_dim=24, seed=42):
        rng = np.random.default_rng(seed)
        self.params = {}
        for tower in ("u", "i"):
            self.params[tower + "1"] = rng.normal(0, 1 / np.sqrt(input_dim), (input_dim, hidden_dim)).astype(np.float32)
            self.params[tower + "2"] = rng.normal(0, 1 / np.sqrt(hidden_dim), (hidden_dim, embedding_dim)).astype(np.float32)

    def forward(self, x, tower):
        hidden = np.tanh(x @ self.params[tower + "1"])
        return hidden, hidden @ self.params[tower + "2"]

    def encode(self, x, tower):
        return self.forward(x, tower)[1]

    def loss_and_gradients(self, users, positives, negatives, regularization=1e-5):
        uh, u = self.forward(users, "u")
        ph, p = self.forward(positives, "i")
        nh, n = self.forward(negatives, "i")
        difference = np.sum(u * (p - n), axis=1)
        loss = np.logaddexp(0, -difference).mean()
        d = (-1 / (1 + np.exp(np.clip(difference, -50, 50))))[:, None] / len(users)
        du, dp, dn = d * (p - n), d * u, -d * u
        grads = {
            "u2": uh.T @ du,
            "u1": users.T @ ((du @ self.params["u2"].T) * (1 - uh ** 2)),
            "i2": ph.T @ dp + nh.T @ dn,
            "i1": positives.T @ ((dp @ self.params["i2"].T) * (1 - ph ** 2))
                + negatives.T @ ((dn @ self.params["i2"].T) * (1 - nh ** 2)),
        }
        for name, weight in self.params.items():
            loss += regularization / 2 * np.sum(weight ** 2)
            grads[name] += regularization * weight
        return float(loss), grads

    def fit(self, user_features, item_features, pairs, seen, epochs=25, batch_size=512, seed=42):
        rng = np.random.default_rng(seed)
        first = {k: np.zeros_like(v) for k, v in self.params.items()}
        second = {k: np.zeros_like(v) for k, v in self.params.items()}
        step, history = 0, []
        for epoch in range(epochs):
            losses = []
            for batch in np.array_split(rng.permutation(len(pairs)), max(1, int(np.ceil(len(pairs) / batch_size)))):
                users, positives = pairs[batch].T
                negatives = rng.integers(0, len(item_features), len(batch))
                for j, uid in enumerate(users):
                    while int(negatives[j]) in seen[int(uid)]:
                        negatives[j] = rng.integers(0, len(item_features))
                loss, grads = self.loss_and_gradients(user_features[users], item_features[positives], item_features[negatives])
                if not np.isfinite(loss):
                    raise ValueError("Non-finite training loss")
                step += 1
                for name, gradient in grads.items():
                    first[name] = .9 * first[name] + .1 * gradient
                    second[name] = .999 * second[name] + .001 * gradient ** 2
                    self.params[name] -= .003 * (first[name] / (1 - .9 ** step)) / (np.sqrt(second[name] / (1 - .999 ** step)) + 1e-8)
                losses.append(loss)
            history.append(float(np.mean(losses)))
            print(f"epoch {epoch + 1}/{epochs}: loss={history[-1]:.5f}", flush=True)
        return history

    def save(self, path):
        np.savez_compressed(path, **self.params)

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as data:
            obj = cls(data["u1"].shape[0], data["u1"].shape[1], data["u2"].shape[1])
            obj.params = {k: data[k].copy() for k in obj.params}
        return obj
