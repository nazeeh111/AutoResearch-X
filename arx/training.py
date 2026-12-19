"""Small byte decoder with paired starts, rotary positions and an independent scorer."""

from __future__ import annotations

import math
import random
import time

import torch
from safetensors.torch import load, save
from torch import nn
from torch.nn import functional as F

from .common import check, seed_of
from .tasks import corpus


def norm(tensor):
    return F.rms_norm(tensor, (tensor.size(-1),), eps=1e-5)


class Block(nn.Module):
    def __init__(self, width, activation):
        super().__init__()
        self.qkv = nn.Linear(width, width * 3, bias=False)
        self.projection = nn.Linear(width, width, bias=False)
        self.up = nn.Linear(width, width * 3, bias=False)
        self.down = nn.Linear(width * 3, width, bias=False)
        self.activation = activation

    def forward(self, x, cos, sin):
        b, t, d = x.shape
        q, k, v = self.qkv(norm(x)).view(b, t, 3, d // 16, 16).unbind(2)

        def rotary(y):
            left, right = norm(y).chunk(2, -1)
            return torch.cat([left * cos - right * sin, right * cos + left * sin], -1).transpose(
                1, 2
            )

        y = F.scaled_dot_product_attention(rotary(q), rotary(k), v.transpose(1, 2), is_causal=True)
        x = x + self.projection(y.transpose(1, 2).reshape(b, t, d))
        h = self.up(norm(x))
        h = F.relu(h).square() if self.activation == "relu2" else F.silu(h)
        return x + self.down(h)


class Decoder(nn.Module):
    def __init__(self, recipe, width=48, depth=2):
        super().__init__()
        self.embedding = nn.Embedding(256, width)
        self.layers = nn.ModuleList(Block(width, recipe["activation"]) for _ in range(depth))
        self.head = nn.Linear(width, 256, bias=False)
        theta = torch.outer(torch.arange(128), 10000 ** (-torch.arange(8).float() / 8))
        self.register_buffer("cos", theta.cos()[None, :, None, :], persistent=False)
        self.register_buffer("sin", theta.sin()[None, :, None, :], persistent=False)

    def forward(self, tokens):
        t = tokens.size(1)
        x = norm(self.embedding(tokens))
        for layer in self.layers:
            x = layer(x, self.cos[:, :t], self.sin[:, :t])
        return self.head(norm(x))


def trace_words(split):
    # Disjoint truth functions. A permutation avoids sorting cases by output value.
    ids = [(i * 149 + 31) % 256 for i in range(256)]
    ranges = {
        "train": (0, 144),
        "dev": (144, 176),
        "final": (176, 216),
        "transfer": (216, 256),
        "transfer_train": (0, 144),
    }
    first, last = ranges[split]
    return ids[first:last]


def rtl_sequence(word, order):
    trace = "".join(f"{i}{(word >> i) & 1}" for i in order)
    # The answer is the eight bits of a synthesizable three-input look-up table.
    return ("io:" + trace + ";lut=8'b" + f"{word:08b}").encode()


def rtl_batch(split, seed, size, device):
    rng = random.Random(seed)
    rows = []
    ids = trace_words(split)
    for i in range(size):
        word = rng.choice(ids) if split.endswith("train") else ids[(i + seed) % len(ids)]
        order = list(range(8))
        if split in ("transfer", "transfer_train"):
            order.reverse()
        rows.append(list(rtl_sequence(word, order)))
    matrix = torch.tensor(rows, dtype=torch.long, device=device)
    return matrix[:, :-1], matrix[:, -8:]


def text_batch(raw, seed, size, context, device):
    gen = torch.Generator().manual_seed(seed)
    starts = torch.randint(len(raw) - context, (size, 1), generator=gen)
    block = raw[starts + torch.arange(context + 1)].long().to(device)
    return block[:, :-1], block[:, 1:]


def batches(job, data):
    shifted = job["split"] == "transfer"
    train_split = "transfer_train" if shifted else "train"
    testing = job["split"]
    device = job["device"]
    if job["task"] == "trace-rtl":

        def batch(split, step):
            count = 16 if split.endswith("train") else len(trace_words(split))
            return rtl_batch(split, seed_of(job["seed"], split, step), count, device)
    else:
        raw = {}
        context = 64 if shifted else 32

        def batch(split, step):
            if split not in raw:
                raw[split] = torch.frombuffer(bytearray(corpus(data, split)), dtype=torch.uint8)
            size = (256 if split.endswith("train") else 2048) // context
            return text_batch(raw[split], seed_of(job["seed"], split, step), size, context, device)

    return batch, train_split, testing


@torch.no_grad()
def score(model, x, y):
    logits = model(x)[:, -y.size(1) :].float()
    loss = F.cross_entropy(logits.flatten(0, 1), y.flatten()).item() / math.log(2)
    # Recompute outside the trainer reduction on the CPU in double precision.
    values, targets = logits.cpu().double(), y.cpu()
    chosen = values.gather(-1, targets.unsqueeze(-1)).squeeze(-1)
    independent = (values.logsumexp(-1) - chosen).mean().item() / math.log(2)
    check(abs(loss - independent) < 2e-5, "score disagreement")
    return independent, {"trainer_bpb": loss, "targets": y.numel()}


@torch.no_grad()
def synthesize(model, x, y):
    prefix = x[:, : x.size(1) - 7]
    for _ in range(8):
        bits = model(prefix)[:, -1, 48:50].argmax(-1, keepdim=True) + 48
        prefix = torch.cat([prefix, bits], 1)
    guesses = prefix[:, -8:].cpu().tolist()
    truth = y.cpu().tolist()
    exact, pointwise, first = 0, 0, None
    for row, target in zip(guesses, truth):
        text = bytes(row).decode()
        mask = int(text, 2)
        expected = int(bytes(target), 2)
        hits = sum(((mask >> state) & 1) == ((expected >> state) & 1) for state in range(8))
        exact += hits == 8
        pointwise += hits
        if first is None:
            first = {
                "expected": f"{expected:08b}",
                "generated": text,
                "rtl": "module lut(input [2:0] i, output y); "
                f"localparam [7:0] T=8'b{text}; assign y=T[i]; endmodule",
            }
    return {
        "exact": exact,
        "circuits": len(truth),
        "truth_table_accuracy": pointwise / (8 * len(truth)),
        "example": first,
    }


def snapshot(model, opt, step):
    tensors = {"at": torch.tensor(step)}
    for name, p in model.named_parameters():
        tensors["w." + name] = p.detach().cpu().contiguous()
        for key, v in opt.state[p].items():
            tensors[key + "." + name] = v.detach().cpu().contiguous()
    return save(tensors)


def restore(model, opt, raw):
    values = load(raw)
    model.load_state_dict({k[2:]: v for k, v in values.items() if k.startswith("w.")})
    for name, p in model.named_parameters():
        opt.state[p] = {
            key: values[key + "." + name].to("cpu" if key == "step" else p.device)
            for key in ("exp_avg", "exp_avg_sq", "step")
        }
    return int(values["at"])


def sync(device):
    if device == "cuda":
        torch.cuda.synchronize()
    if device == "mps":
        torch.mps.synchronize()


def train(job, data, checkpoint, callback):
    clock = time.perf_counter
    started = clock()
    recipe, device = job["recipe"], job["device"]
    torch.set_num_threads(job["threads"])
    torch.manual_seed(job["seed"])
    if device == "cuda":
        check(torch.cuda.is_available(), "CUDA unavailable")
        torch.cuda.reset_peak_memory_stats()
    if device == "mps":
        check(torch.backends.mps.is_available(), "Metal unavailable")
    batch, training, test = batches(job, data)
    model = Decoder(recipe).to(device)
    opt = torch.optim.AdamW(
        model.parameters(),
        lr=recipe["lr"],
        betas=(0.9, recipe["beta2"]),
        weight_decay=recipe["decay"],
        foreach=False,
    )
    start = restore(model, opt, checkpoint) if checkpoint is not None else 0
    check(start == job["start"] and start < job["end"], "unexpected checkpoint position")
    losses, eval_s, train_s = [], 0.0, 0.0
    seen = 0
    for step in range(start + 1, job["end"] + 1):
        x, y = batch(training, step)
        warmup = min(1.0, step / max(1, recipe["warmup"]))
        # An absolute horizon, identical across every continuation and restart.
        factor = max(0.15, 1 - recipe["anneal"] * step / job["horizon"])
        opt.param_groups[0]["lr"] = recipe["lr"] * factor * warmup
        opt.zero_grad(set_to_none=True)
        logits = model(x)[:, -y.size(1) :]
        loss = F.cross_entropy(logits.flatten(0, 1), y.flatten())
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
        opt.step()
        seen += x.numel()
        if step % job["quantum"] == 0 or step == job["end"]:
            sync(device)
            train_s += clock() - started
            tic = clock()
            model.eval()
            dev, _ = score(model, *batch("dev", 0))
            losses.append([step, dev])
            sync(device)
            eval_s += clock() - tic
            saved = snapshot(model, opt, step)
            if callback is not None:
                callback(step, saved, losses, train_s, eval_s)
            model.train()
            started = clock()
    tic = clock()
    model.eval()
    x, y = batch(test, 0)
    value, extras = score(model, x, y)
    if job["task"] == "trace-rtl":
        extras.update(synthesize(model, x, y))
    extras.update(tokens=seen, parameters=sum(p.numel() for p in model.parameters()))
    if device == "cuda":
        extras["peak_vram_bytes"] = torch.cuda.max_memory_allocated()
    sync(device)
    eval_s += clock() - tic
    return {
        "score": value,
        "details": extras,
        "training_s": train_s,
        "evaluation_s": eval_s,
        "curve": losses,
    }, saved
