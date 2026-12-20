import struct

import pytest

from arx.common import encode
from scripts.checkpoints import tensors


def state(step):
    model = {"embedding.weight": [256, 64], "head.weight": [256, 64]}
    for layer in range(3):
        for name, shape in {
            "qkv": [192, 64],
            "projection": [64, 64],
            "up": [192, 64],
            "down": [64, 192],
        }.items():
            model[f"layers.{layer}.{name}.weight"] = shape
    raw = bytearray()
    header = {}

    def push(name, dtype, shape, data):
        header[name] = {
            "dtype": dtype,
            "shape": shape,
            "data_offsets": [len(raw), len(raw) + len(data)],
        }
        raw.extend(data)

    push("at", "I64", [], struct.pack("<q", step))
    for name, (a, b) in model.items():
        for key in ("w.", "exp_avg.", "exp_avg_sq."):
            push(key + name, "F32", [a, b], bytes(a * b * 4))
        push("step." + name, "F32", [], struct.pack("<f", step))
    h = encode(header).encode()
    h += b" " * (-len(h) % 8)
    return struct.pack("<Q", len(h)) + h + bytes(raw)


def test_only_the_registered_architecture_and_full_horizon_are_accepted():
    payload = state(512)
    tensors(payload, 512, width=64, depth=3)
    with pytest.raises(ValueError):
        tensors(payload, 512)
    with pytest.raises(ValueError, match="unregistered"):
        tensors(payload, 512, width=128, depth=9)
    with pytest.raises(ValueError, match="horizon"):
        tensors(payload, 480, width=64, depth=3)
    with pytest.raises(ValueError, match="unaccounted"):
        tensors(payload + b"trailing", 512, width=64, depth=3)
