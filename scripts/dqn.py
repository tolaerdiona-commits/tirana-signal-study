"""A small deep Q-network in NumPy: two hidden layers, Adam, double DQN targets."""
import numpy as np


class Network:
    def __init__(self, sizes, rng):
        self.layers = [[rng.normal(0, np.sqrt(2 / a), (a, b)), np.zeros(b)]
                       for a, b in zip(sizes, sizes[1:])]

    def forward(self, x):
        """Outputs, plus every layer's input for the backward pass."""
        inputs = []
        for k, (w, b) in enumerate(self.layers):
            inputs.append(x)
            x = x @ w + b
            if k < len(self.layers) - 1:
                x = np.maximum(x, 0)
        return x, inputs

    def __call__(self, x):
        return self.forward(x)[0]

    def gradients(self, inputs, delta):
        """Gradients of the loss, given its derivative with respect to the outputs."""
        out = []
        for k in range(len(self.layers) - 1, -1, -1):
            out.append([inputs[k].T @ delta, delta.sum(0)])
            delta = (delta @ self.layers[k][0].T) * (inputs[k] > 0)
        return out[::-1]

    def copy(self):
        new = object.__new__(Network)
        new.layers = [[w.copy(), b.copy()] for w, b in self.layers]
        return new

    def save(self, path):
        np.savez_compressed(path, **{f"{n}{k}": v.astype(np.float32)
                                     for k, layer in enumerate(self.layers)
                                     for n, v in zip("wb", layer)})

    @classmethod
    def load(cls, path):
        new = object.__new__(cls)
        with np.load(path) as f:
            new.layers = [[f[f"w{k}"].astype(float), f[f"b{k}"].astype(float)]
                          for k in range(len(f.files) // 2)]
        return new


class Learner:
    def __init__(self, inputs, actions, seed, rate=3e-4, hidden=128, target_every=500,
                 dtype=float):
        self.rng = np.random.default_rng(seed)
        self.online = Network([inputs, hidden, hidden, actions], self.rng)
        self.online.layers = [[p.astype(dtype) for p in layer] for layer in self.online.layers]
        self.target = self.online.copy()
        self.rate, self.target_every, self.steps = rate, target_every, 0
        self.moments = [[[np.zeros_like(p), np.zeros_like(p)] for p in layer]
                        for layer in self.online.layers]

    def learn(self, batch):
        """One step on (state, action, reward, discount, next state) arrays."""
        s, a, r, g, s2 = batch
        rows = np.arange(len(a))
        best = self.online(s2).argmax(1)
        goal = r + g * self.target(s2)[rows, best]
        q, inputs = self.online.forward(s)
        error = q[rows, a] - goal
        delta = np.zeros_like(q)
        delta[rows, a] = np.clip(error, -1, 1) / len(a)  # Huber loss
        self.steps += 1
        for layer, grads, moments in zip(self.online.layers,
                                         self.online.gradients(inputs, delta), self.moments):
            for p, grad, m in zip(layer, grads, moments):
                m[0] += 0.1 * (grad - m[0])
                m[1] += 0.001 * (grad ** 2 - m[1])
                p -= self.rate * (m[0] / (1 - 0.9 ** self.steps)) / (
                    np.sqrt(m[1] / (1 - 0.999 ** self.steps)) + 1e-8)
        if self.steps % self.target_every == 0:
            self.target = self.online.copy()
        return float(np.abs(error).mean())
