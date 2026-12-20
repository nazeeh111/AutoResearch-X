"""Independent NumPy decoder and input builder. No code from the experiment controller."""

from __future__ import annotations

import hashlib
import json
import math
import random
import subprocess


def sample_seed(*values):
    encoded = json.dumps(values, separators=(",", ":"), ensure_ascii=True).encode()
    return int.from_bytes(hashlib.sha256(encoded).digest()[:4], "big")


def source_text(panel, work):
    if panel == "rtl":
        return None
    if panel == "novel":
        repo = "Pride-and-Prejudice_1342"
        spec = "81db45c9c48c592f0b77f01fc59e677ad0a5634e:1342-0.txt"
        expected = "48e0522844402a86a3ea98f0947ba85ea54838db3c59022299298ed968a5a163"
    else:
        repo = "char-rnn"
        spec = "6f9487a6fe5b420b7ca9afb0d7c078e37c1d1b4e:data/tinyshakespeare/input.txt"
        expected = "86c4e6aa9db7c042ec79f339dcb96d42b0075e16b8fc2e86bf0ca57e2dc565ed"
    raw = subprocess.check_output(["git", "-C", work / repo, "cat-file", "blob", spec])
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("unexpected public text")
    return raw


def examples(panel, seed, split, text):
    import numpy as np

    if panel == "novel":
        off = random.Random(sample_seed(seed, "heldout")).randrange(101808)
        block = np.frombuffer(text, dtype=np.uint8, offset=580000 + off, count=8193)
        return block[:-1].reshape(-1, 64), block[1:].reshape(-1, 64)
    if split not in ("final", "transfer"):
        raise ValueError("expected a terminal setting")
    draw = sample_seed(seed, split, 0)
    if panel == "rtl":
        origin = 176 if split == "final" else 216
        order = range(8) if split == "final" else range(7, -1, -1)
        sequences = []
        for i in range(40):
            value = (149 * (origin + (i + draw) % 40) + 31) % 256
            bits = format(value, "08b")
            pairs = "".join(str(x) + bits[7 - x] for x in order)
            sequences.append(("io:" + pairs + ";lut=8'b" + bits).encode("ascii"))
        matrix = np.frombuffer(b"".join(sequences), dtype=np.uint8).reshape(40, -1)
        return matrix[:, :-1], matrix[:, -8:]
    # Use only the original CPU generator to reproduce the exact sampled window
    # numbers. Slice the *source blob* independently of the training split files.
    import torch

    first, last, context = (900000, 1000000, 32) if split == "final" else (1000000, 1115394, 64)
    rng = torch.Generator(device="cpu").manual_seed(draw)
    starts = torch.randint(last - first - context, (2048 // context,), generator=rng).tolist()
    windows = np.stack(
        [np.frombuffer(text, dtype=np.uint8, count=context + 1, offset=first + i) for i in starts]
    )
    return windows[:, :-1], windows[:, 1:]


def normalize(x):
    import numpy as np

    return x / np.sqrt(np.mean(x * x, axis=-1, keepdims=True) + 1.0e-5)


def logits(weights, inputs, activation, depth):
    """Float64 matrix operations with explicit causal attention and complex rotations."""
    import numpy as np

    if activation not in ("silu", "relu2"):
        raise ValueError("unknown activation")
    x = normalize(weights["embedding.weight"][inputs])
    batch, length, width = x.shape
    heads = width // 16
    theta = np.arange(length)[:, None] * np.exp(-math.log(10000.0) * np.arange(8) / 8.0)
    rotation = np.exp(1j * theta)
    future = np.triu(np.ones((length, length), dtype=bool), k=1)

    def rotate(a):
        parts = normalize(a)
        complex_values = (parts[..., :8] + 1j * parts[..., 8:]) * rotation
        return np.concatenate((complex_values.real, complex_values.imag), axis=-1)

    for layer in range(depth):
        path = f"layers.{layer}."
        packed = normalize(x) @ weights[path + "qkv.weight"].T
        q, k, v = packed.reshape(batch, length, 3, heads, 16).transpose(2, 0, 3, 1, 4)
        similarity = (rotate(q) @ rotate(k).swapaxes(-1, -2)) / 4.0
        similarity[..., future] = -np.inf
        probs = np.exp(similarity - np.max(similarity, axis=-1, keepdims=True))
        probs /= np.sum(probs, axis=-1, keepdims=True)
        values = (probs @ v).transpose(0, 2, 1, 3).reshape(batch, length, width)
        x += values @ weights[path + "projection.weight"].T
        up = normalize(x) @ weights[path + "up.weight"].T
        hidden = np.maximum(0.0, up) ** 2 if activation == "relu2" else up / (1 + np.exp(-up))
        x += hidden @ weights[path + "down.weight"].T
    return normalize(x) @ weights["head.weight"].T


def evaluate(raw, panel, seed, split, activation, text):
    import numpy as np
    from safetensors.numpy import load

    depth = 3 if panel == "novel" else 2
    values = load(raw)
    expected = 512 if panel == "novel" else 144 if panel == "rtl" else 192
    if values["at"].item() != expected:
        raise ValueError("wrong final update")
    matrices = {k[2:]: a.astype(np.float64) for k, a in values.items() if k.startswith("w.")}
    inputs, answers = examples(panel, seed, split, text)
    outputs = logits(matrices, inputs, activation, depth)[:, -answers.shape[1] :]
    centered = outputs - np.max(outputs, axis=-1, keepdims=True)
    target = np.take_along_axis(centered, answers[..., None], axis=-1).squeeze(-1)
    loss = np.log(np.exp(centered).sum(axis=-1)) - target
    score = float(np.mean(loss) / math.log(2))
    if not math.isfinite(score):
        raise ValueError("invalid reduction")
    return {"loss": score, "targets": int(answers.size)}
