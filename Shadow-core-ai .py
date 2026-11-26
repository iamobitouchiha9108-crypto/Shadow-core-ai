#!/usr/bin/env python3
"""
SHADOW-CORE-AI - single-file edition
====================================
A personal, offline-first AI system in one Python file.

What is really inside:
  * byte-level BPE tokenizer, trained on your own data
  * decoder-only transformer (numpy only) with hand-written backprop + Adam
  * SQLite memory: short-term context, long-term facts with approval
  * deterministic tools: math, Python review, documents, files, diagnostics
  * dark emerald web dashboard (standard library http.server)

Requires only: numpy   (pip install numpy)

Run:
  python3 shadow_core_ai.py                  interactive chat
  python3 shadow_core_ai.py web              dashboard on http://127.0.0.1:8000
  python3 shadow_core_ai.py train data.jsonl train the local model
  python3 shadow_core_ai.py ask "17*4+sqrt(81)"
  python3 shadow_core_ai.py status
  python3 shadow_core_ai.py voice              wake word mode: say "shadow ..."

Keyboard: Ctrl+C stops the web server / chat.
"""
import argparse
import ast
import hashlib
import json
import math
import mimetypes
import os
import platform
import re
import shutil
import socket
import sqlite3
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    import numpy as np
except ImportError:
    sys.exit("numpy is required:  pip install numpy")

APP = "SHADOW-CORE-AI"
VERSION = "1.1.0"
ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("SHADOW_DATA", ROOT / "shadow_data"))
DB_PATH = DATA / "shadow_core.db"
MODEL_BASE = DATA / "model"
TOKENIZER_PATH = DATA / "tokenizer.json"
DOCS = DATA / "documents"

IDENTITY = ("You are SHADOW-CORE-AI, a personal offline AI system. You are direct, "
            "technical and honest about your limits. Never claim capabilities you "
            "do not have.")

# ===========================================================================
# 1. TOKENIZER  -  byte-level BPE (any UTF-8 text, no unknown tokens)
# ===========================================================================
SPECIALS = ["<pad>", "<bos>", "<eos>", "<user>", "<assistant>"]
SPECIAL_IDS = {name: 256 + i for i, name in enumerate(SPECIALS)}
PAD_ID, BOS_ID, EOS_ID = SPECIAL_IDS["<pad>"], SPECIAL_IDS["<bos>"], SPECIAL_IDS["<eos>"]
USER_ID, ASSISTANT_ID = SPECIAL_IDS["<user>"], SPECIAL_IDS["<assistant>"]
MERGE_OFFSET = 256 + len(SPECIALS)


class Tokenizer:
    def __init__(self, merges=None):
        self.merges = [tuple(int(x) for x in pair) for pair in (merges or [])]
        self.ranks = {pair: i for i, pair in enumerate(self.merges)}
        self.vocab_size = MERGE_OFFSET + len(self.merges)
        self.decoder = {i: bytes([i]) for i in range(256)}
        for i, (a, b) in enumerate(self.merges):
            self.decoder[MERGE_OFFSET + i] = self.decoder[a] + self.decoder[b]
        self.split_re = re.compile("(" + "|".join(re.escape(s) for s in SPECIALS) + ")")

    @classmethod
    def train(cls, texts, num_merges=300, min_freq=2, max_bytes=400_000, verbose=True):
        data = []
        for text in texts:
            room = max_bytes - len(data)
            if room <= 0:
                break
            data.extend(text.encode("utf-8")[:room])
        if len(data) < 2:
            raise ValueError("training corpus is too small")
        merges = []
        started = time.time()
        for step in range(num_merges):
            counts = {}
            for pair in zip(data, data[1:]):
                counts[pair] = counts.get(pair, 0) + 1
            if not counts:
                break
            pair, freq = max(counts.items(), key=lambda kv: kv[1])
            if freq < min_freq:
                break
            new_id = MERGE_OFFSET + len(merges)
            merged, i = [], 0
            while i < len(data):
                if i < len(data) - 1 and (data[i], data[i + 1]) == pair:
                    merged.append(new_id)
                    i += 2
                else:
                    merged.append(data[i])
                    i += 1
            data = merged
            merges.append(pair)
            if verbose and (step + 1) % 50 == 0:
                print("  merge %d/%d  freq=%d  tokens=%d  %.1fs"
                      % (step + 1, num_merges, freq, len(data), time.time() - started))
            if len(data) < 2:
                break
        return cls(merges)

    def _encode_bytes(self, data):
        if not self.ranks or len(data) < 2:
            return data
        while len(data) >= 2:
            best_rank, best_pair = None, None
            for i in range(len(data) - 1):
                rank = self.ranks.get((data[i], data[i + 1]))
                if rank is not None and (best_rank is None or rank < best_rank):
                    best_rank, best_pair = rank, (data[i], data[i + 1])
            if best_pair is None:
                break
            new_id, out, i = MERGE_OFFSET + best_rank, [], 0
            while i < len(data):
                if i < len(data) - 1 and (data[i], data[i + 1]) == best_pair:
                    out.append(new_id)
                    i += 2
                else:
                    out.append(data[i])
                    i += 1
            data = out
        return data

    def encode(self, text, add_bos=False, add_eos=False):
        ids = [BOS_ID] if add_bos else []
        for part in self.split_re.split(text):
            if not part:
                continue
            if part in SPECIALS:
                ids.append(SPECIAL_IDS[part])
            else:
                ids.extend(self._encode_bytes(list(part.encode("utf-8"))))
        if add_eos:
            ids.append(EOS_ID)
        return ids

    def decode(self, ids):
        chunks = []
        for token in ids:
            token = int(token)
            if token in SPECIALS and token >= 256:
                continue
            raw = self.decoder.get(token)
            if raw is not None:
                chunks.append(raw)
        return b"".join(chunks).decode("utf-8", errors="replace")

    def save(self, path=TOKENIZER_PATH):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({"format": "shadow-bpe-1",
                                          "merges": [list(p) for p in self.merges]}),
                              encoding="utf-8")

    @classmethod
    def load_or_default(cls, path=TOKENIZER_PATH):
        path = Path(path)
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(data.get("merges", []))
        return cls()

    def stats(self):
        return {"vocab_size": self.vocab_size, "merges": len(self.merges)}


# ===========================================================================
# 2. MODEL  -  decoder-only transformer, numpy forward + manual backward
# ===========================================================================
def softmax(x, axis=-1):
    x = x - np.max(x, axis=axis, keepdims=True)
    e = np.exp(x)
    return e / np.sum(e, axis=axis, keepdims=True)


def causal_mask(length):
    return np.triu(np.ones((length, length), dtype=bool), k=1)


def gelu(x):
    return 0.5 * x * (1.0 + np.tanh(0.7978845608028654 * (x + 0.044715 * x ** 3)))


def gelu_grad(x):
    c = 0.7978845608028654
    t = np.tanh(c * (x + 0.044715 * x ** 3))
    return 0.5 * (1.0 + t) + 0.5 * x * (1.0 - t * t) * c * (1.0 + 3 * 0.044715 * x * x)


class Attention:
    def __init__(self, rng, n_embd, n_head):
        self.n_head, self.head_dim = n_head, n_embd // n_head
        make = lambda: rng.normal(0.0, 0.02, (n_embd, n_embd))
        self.wq, self.wk, self.wv, self.wo = make(), make(), make(), make()
        self.bq, self.bk, self.bv, self.bo = (np.zeros(n_embd) for _ in range(4))
        self.cache = None

    def parameters(self, p):
        return {p + ".wq": self.wq, p + ".bq": self.bq, p + ".wk": self.wk,
                p + ".bk": self.bk, p + ".wv": self.wv, p + ".bv": self.bv,
                p + ".wo": self.wo, p + ".bo": self.bo}

    def _split(self, x):
        b, t, c = x.shape
        return x.reshape(b, t, self.n_head, self.head_dim).transpose(0, 2, 1, 3)

    def _merge(self, x):
        b, h, t, d = x.shape
        return x.transpose(0, 2, 1, 3).reshape(b, t, h * d)

    def forward(self, x):
        b, t, c = x.shape
        q, k, v = (self._split(x @ w + bias) for w, bias in
                   ((self.wq, self.bq), (self.wk, self.bk), (self.wv, self.bv)))
        scale = 1.0 / math.sqrt(self.head_dim)
        scores = (q @ k.transpose(0, 1, 3, 2)) * scale
        scores = np.where(causal_mask(t)[None, None], -1e9, scores)
        probs = softmax(scores)
        ctx = probs @ v
        merged = self._merge(ctx)
        self.cache = (x, q, k, v, probs, merged)
        return merged @ self.wo + self.bo

    def backward(self, dy):
        x, q, k, v, probs, merged = self.cache
        b, t, c = x.shape
        g = {"wo": merged.reshape(-1, c).T @ dy.reshape(-1, c), "bo": dy.sum(axis=(0, 1))}
        dctx = self._split(dy @ self.wo.T)
        dp = dctx @ v.transpose(0, 1, 3, 2)
        dv = probs.transpose(0, 1, 3, 2) @ dctx
        ds = probs * (dp - np.sum(dp * probs, axis=-1, keepdims=True))
        ds = np.where(causal_mask(t)[None, None], 0.0, ds)
        scale = 1.0 / math.sqrt(self.head_dim)
        dq = self._merge((ds @ k) * scale)
        dk = self._merge((ds.transpose(0, 1, 3, 2) @ q) * scale)
        dv = self._merge(dv)
        flat = x.reshape(-1, c)
        g["wq"], g["bq"] = flat.T @ dq.reshape(-1, c), dq.sum(axis=(0, 1))
        g["wk"], g["bk"] = flat.T @ dk.reshape(-1, c), dk.sum(axis=(0, 1))
        g["wv"], g["bv"] = flat.T @ dv.reshape(-1, c), dv.sum(axis=(0, 1))
        return dq @ self.wq.T + dk @ self.wk.T + dv @ self.wv.T, g


class LayerNorm:
    def __init__(self, dim, eps=1e-5):
        self.g, self.b, self.eps, self.cache = np.ones(dim), np.zeros(dim), eps, None

    def forward(self, x):
        mean, var = x.mean(-1, keepdims=True), x.var(-1, keepdims=True)
        rstd = 1.0 / np.sqrt(var + self.eps)
        xhat = (x - mean) * rstd
        self.cache = (xhat, rstd)
        return xhat * self.g + self.b

    def backward(self, dy):
        xhat, rstd = self.cache
        dim = dy.shape[-1]
        dg = (dy * xhat).reshape(-1, dim).sum(0)
        db = dy.reshape(-1, dim).sum(0)
        dxhat = dy * self.g
        dx = rstd * (dxhat - dxhat.mean(-1, keepdims=True)
                     - xhat * (dxhat * xhat).mean(-1, keepdims=True))
        return dx, dg, db


class FeedForward:
    def __init__(self, rng, n_embd, hidden):
        self.w1 = rng.normal(0.0, 0.02, (n_embd, hidden))
        self.b1 = np.zeros(hidden)
        self.w2 = rng.normal(0.0, 0.02 / math.sqrt(2), (hidden, n_embd))
        self.b2 = np.zeros(n_embd)
        self.cache = None

    def parameters(self, p):
        return {p + ".w1": self.w1, p + ".b1": self.b1,
                p + ".w2": self.w2, p + ".b2": self.b2}

    def forward(self, x):
        hidden = x @ self.w1 + self.b1
        act = gelu(hidden)
        self.cache = (x, hidden, act)
        return act @ self.w2 + self.b2

    def backward(self, dy):
        x, hidden, act = self.cache
        g = {"w2": act.reshape(-1, act.shape[-1]).T @ dy.reshape(-1, dy.shape[-1]),
             "b2": dy.sum(axis=(0, 1))}
        dh = (dy @ self.w2.T) * gelu_grad(hidden)
        g["w1"] = x.reshape(-1, x.shape[-1]).T @ dh.reshape(-1, dh.shape[-1])
        g["b1"] = dh.sum(axis=(0, 1))
        return dh @ self.w1.T, g


class Block:
    def __init__(self, rng, cfg, prefix):
        self.prefix = prefix
        self.ln1, self.ln2 = LayerNorm(cfg.n_embd), LayerNorm(cfg.n_embd)
        self.attn = Attention(rng, cfg.n_embd, cfg.n_head)
        self.mlp = FeedForward(rng, cfg.n_embd, cfg.n_embd * 4)

    def parameters(self):
        params = {}
        p = self.prefix
        params[p + ".ln1.g"], params[p + ".ln1.b"] = self.ln1.g, self.ln1.b
        params[p + ".ln2.g"], params[p + ".ln2.b"] = self.ln2.g, self.ln2.b
        params.update(self.attn.parameters(p + ".attn"))
        params.update(self.mlp.parameters(p + ".mlp"))
        return params

    def forward(self, x):
        x2 = x + self.attn.forward(self.ln1.forward(x))
        return x2 + self.mlp.forward(self.ln2.forward(x2))

    def backward(self, dx3):
        g = {}
        dx2 = dx3.copy()
        dmlp, mg = self.mlp.backward(dx3)
        for key, value in mg.items():
            g[self.prefix + ".mlp." + key] = value
        dx2 = dx2 + dmlp
        dln2, g2, b2 = self.ln2.backward(dx2)
        g[self.prefix + ".ln2.g"], g[self.prefix + ".ln2.b"] = g2, b2
        datt, ag = self.attn.backward(dln2)
        for key, value in ag.items():
            g[self.prefix + ".attn." + key] = value
        dln1, g1, b1 = self.ln1.backward(datt)
        g[self.prefix + ".ln1.g"], g[self.prefix + ".ln1.b"] = g1, b1
        return dx2 + dln1, g


class ModelConfig:
    def __init__(self, vocab_size=512, block_size=128, n_layer=2, n_head=4,
                 n_embd=96, seed=1337):
        if n_embd % n_head:
            raise ValueError("n_embd must be divisible by n_head")
        self.vocab_size, self.block_size = vocab_size, block_size
        self.n_layer, self.n_head, self.n_embd, self.seed = n_layer, n_head, n_embd, seed

    def to_dict(self):
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, data):
        allowed = ("vocab_size", "block_size", "n_layer", "n_head", "n_embd", "seed")
        return cls(**{k: v for k, v in data.items() if k in allowed})


class ShadowModel:
    def __init__(self, cfg, seed=None):
        self.cfg = cfg
        rng = np.random.default_rng(cfg.seed if seed is None else seed)
        self.wte = rng.normal(0.0, 0.02, (cfg.vocab_size, cfg.n_embd))
        self.wpe = rng.normal(0.0, 0.02, (cfg.block_size, cfg.n_embd))
        self.blocks = [Block(rng, cfg, "h%d" % i) for i in range(cfg.n_layer)]
        self.lnf = LayerNorm(cfg.n_embd)
        self.wlm = rng.normal(0.0, 0.02, (cfg.n_embd, cfg.vocab_size))
        self.blm = np.zeros(cfg.vocab_size)
        self.params = self._collect()
        self._cache = None

    def _collect(self):
        params = {"emb.wte": self.wte, "emb.wpe": self.wpe}
        for block in self.blocks:
            params.update(block.parameters())
        params.update({"lnf.g": self.lnf.g, "lnf.b": self.lnf.b,
                       "wlm": self.wlm, "blm": self.blm})
        return params

    def num_parameters(self):
        return int(sum(v.size for v in self.params.values()))

    def forward(self, ids):
        ids = np.asarray(ids, dtype=np.int64)
        b, t = ids.shape
        if t > self.cfg.block_size:
            raise ValueError("sequence longer than block_size")
        x = self.wte[ids] + self.wpe[None, :t, :]
        for block in self.blocks:
            x = block.forward(x)
        xf = self.lnf.forward(x)
        self._cache = (ids, xf)
        return xf @ self.wlm + self.blm

    def backward(self, dlogits):
        ids, xf = self._cache
        b, t, c = xf.shape
        vocab = self.cfg.vocab_size
        g = {"wlm": xf.reshape(-1, c).T @ dlogits.reshape(-1, vocab),
             "blm": dlogits.sum(axis=(0, 1))}
        dx, g["lnf.g"], g["lnf.b"] = self.lnf.backward(dlogits @ self.wlm.T)
        for block in reversed(self.blocks):
            dx, bg = block.backward(dx)
            g.update(bg)
        dwte = np.zeros_like(self.wte)
        np.add.at(dwte, ids.reshape(-1), dx.reshape(-1, c))
        g["emb.wte"] = dwte
        dwpe = np.zeros_like(self.wpe)
        dwpe[:t] = dx.sum(0)
        g["emb.wpe"] = dwpe
        return g

    def loss_and_grads(self, ids):
        ids = np.asarray(ids, dtype=np.int64)
        logits = self.forward(ids[:, :-1])
        targets = ids[:, 1:]
        b, t, vocab = logits.shape
        probs = softmax(logits)
        flat = probs.reshape(-1, vocab)
        target = targets.reshape(-1)
        picked = np.clip(flat[np.arange(target.size), target], 1e-12, None)
        loss = float(-np.log(picked).mean())
        dlogits = flat.copy()
        dlogits[np.arange(target.size), target] -= 1.0
        dlogits /= target.size
        return loss, self.backward(dlogits.reshape(b, t, vocab))

    def save(self, base=MODEL_BASE):
        base = Path(base)
        base.parent.mkdir(parents=True, exist_ok=True)
        np.savez(str(base) + ".npz", **self.params)
        Path(str(base) + ".json").write_text(json.dumps(self.cfg.to_dict()), encoding="utf-8")

    @classmethod
    def load(cls, base=MODEL_BASE):
        base = Path(base)
        weights, cfg_path = Path(str(base) + ".npz"), Path(str(base) + ".json")
        if not weights.exists() or not cfg_path.exists():
            raise FileNotFoundError("no checkpoint at %s" % base)
        model = cls(ModelConfig.from_dict(json.loads(cfg_path.read_text(encoding="utf-8"))))
        with np.load(weights) as data:
            for key, value in model.params.items():
                value[...] = data[key]
        return model

    @classmethod
    def exists(cls, base=MODEL_BASE):
        return Path(str(base) + ".npz").exists() and Path(str(base) + ".json").exists()


class Adam:
    def __init__(self, params, lr=3e-3, weight_decay=0.01):
        self.params, self.lr, self.wd = params, lr, weight_decay
        self.m = {k: np.zeros_like(v) for k, v in params.items()}
        self.v = {k: np.zeros_like(v) for k, v in params.items()}
        self.t = 0

    def step(self, grads, clip=1.0):
        norm = float(np.sqrt(sum(float(np.sum(g * g)) for g in grads.values())))
        scale = clip / norm if clip and norm > clip else 1.0
        self.t += 1
        for key, param in self.params.items():
            grad = grads[key] * scale
            if self.wd:
                grad = grad + self.wd * param
            self.m[key] = 0.9 * self.m[key] + 0.1 * grad
            self.v[key] = 0.99 * self.v[key] + 0.01 * grad * grad
            m_hat = self.m[key] / (1 - 0.9 ** self.t)
            v_hat = self.v[key] / (1 - 0.99 ** self.t)
            param -= self.lr * m_hat / (np.sqrt(v_hat) + 1e-8)
        return norm


class Generator:
    def __init__(self, model, tokenizer, seed=0):
        self.model, self.tokenizer = model, tokenizer
        self.rng = np.random.default_rng(seed)

    def generate(self, prompt, max_new_tokens=64, temperature=0.8, top_k=40,
                 top_p=0.95, repetition_penalty=1.05):
        ids = self.tokenizer.encode(prompt, add_bos=True)
        block = self.model.cfg.block_size
        generated, seen = [], set()
        for _ in range(max(0, int(max_new_tokens))):
            logits = self.model.forward(np.asarray([ids[-block:]]))[0, -1].astype(float)
            for token in seen:
                logits[token] = (logits[token] / repetition_penalty
                                 if logits[token] > 0 else logits[token] * repetition_penalty)
            logits /= max(temperature, 1e-6)
            if top_k and top_k < logits.size:
                cutoff = np.partition(logits, -top_k)[-top_k]
                logits = np.where(logits < cutoff, -np.inf, logits)
            probs = softmax(logits)
            if 0.0 < top_p < 1.0:
                order = np.argsort(probs)[::-1]
                keep = order[:int(np.searchsorted(np.cumsum(probs[order]), top_p)) + 1]
                filtered = np.zeros_like(probs)
                filtered[keep] = probs[keep]
                total = filtered.sum()
                probs = filtered / total if total > 0 else probs
            nxt = int(self.rng.choice(probs.size, p=probs))
            if nxt == EOS_ID:
                break
            if nxt == BOS_ID:
                continue
            ids.append(nxt)
            generated.append(nxt)
            seen.add(nxt)
        return self.tokenizer.decode(generated)
                   # ===========================================================================
# 3. TRAINING
# ===========================================================================
def dataset_texts(path):
    path = Path(path)
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix != ".jsonl":
        return [raw]
    texts = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "messages" in record:
            parts = []
            for message in record["messages"]:
                role = str(message.get("role", "user")).lower()
                content = str(message.get("content", "")).strip()
                if role == "assistant":
                    parts.append("<assistant>%s<eos>" % content)
                elif role != "system":
                    parts.append("<user>%s" % content)
            text = "".join(parts)
        elif "prompt" in record or "response" in record:
            text = "<user>%s<assistant>%s<eos>" % (record.get("prompt", ""),
                                                   record.get("response", ""))
        else:
            text = str(record.get("text", ""))
        if text.strip():
            texts.append(text)
    return texts


def train_model(data_path, merges=300, epochs=3, steps=200, batch_size=8, lr=3e-3,
                n_layer=2, n_head=4, n_embd=96, block_size=128, base=MODEL_BASE):
    texts = dataset_texts(data_path)
    if not texts:
        raise ValueError("no usable text in %s" % data_path)
    print("tokenizer: training %d merges on %d texts..." % (merges, len(texts)))
    tokenizer = Tokenizer.train(texts, num_merges=merges)
    tokenizer.save(TOKENIZER_PATH)
    split = max(1, int(len(texts) * 0.9))
    train_texts, val_texts = texts[:split], texts[split:] or texts[-1:]

    def stream(items):
        out = []
        for text in items:
            out.extend(tokenizer.encode(text, add_bos=True, add_eos=True))
        return np.asarray(out, dtype=np.int64)

    train_ids, val_ids = stream(train_texts), stream(val_texts)
    cfg = ModelConfig(tokenizer.vocab_size, block_size, n_layer, n_head, n_embd)
    model = ShadowModel(cfg)
    print("model: %d parameters | vocab=%d block=%d"
          % (model.num_parameters(), cfg.vocab_size, cfg.block_size))
    width = block_size + 1
    if len(train_ids) <= width:
        raise ValueError("corpus too small (%d tokens, need > %d): add more text"
                         % (len(train_ids), width))
    optimizer = Adam(model.params, lr=lr)
    rng = np.random.default_rng(cfg.seed)
    best = float("inf")
    started, step = time.time(), 0
    for epoch in range(1, epochs + 1):
        losses = []
        for _ in range(steps):
            starts = rng.integers(0, len(train_ids) - width, size=batch_size)
            loss, grads = model.loss_and_grads(np.stack([train_ids[s:s + width] for s in starts]))
            optimizer.step(grads)
            losses.append(loss)
            step += 1
            if step % 50 == 0:
                vstarts = rng.integers(0, max(1, len(val_ids) - width), size=4)
                val = float(np.mean([model.loss_and_grads(
                    np.stack([val_ids[s:s + width] for s in vstarts]))[0] for _ in range(2)]))
                print("step %5d | epoch %d | train %.4f | val %.4f | %.1fs"
                      % (step, epoch, loss, val, time.time() - started))
                if val < best:
                    best = val
                    model.save(base)
                    tokenizer.save(TOKENIZER_PATH)
                    print("  saved best checkpoint (val %.4f)" % best)
        print("epoch %d done | mean train loss %.4f" % (epoch, float(np.mean(losses))))
    model.save(base)
    tokenizer.save(TOKENIZER_PATH)
    print("\ncheckpoint: %s.npz" % base)
    print("now run:  python3 shadow_core_ai.py")
    return model, tokenizer


# ===========================================================================
# 4. MEMORY  -  SQLite (sessions, messages, memories, settings)
# ===========================================================================
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT,
    content TEXT, created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_msg ON messages(session_id, id);
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT, tags TEXT DEFAULT '',
    source TEXT DEFAULT 'user', approved INTEGER DEFAULT 0, uses INTEGER DEFAULT 0,
    created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
"""
DEFAULT_SETTINGS = {"shadow_mode": "1", "neural_mode": "0", "context_messages": "24",
                    "memory_capture": "1"}


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path=DB_PATH):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.executescript(SCHEMA)
            for key, value in DEFAULT_SETTINGS.items():
                self.conn.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (key, value))
            self.conn.commit()

    def _exec(self, sql, params=(), fetch=None):
        with self.lock:
            cursor = self.conn.execute(sql, params)
            result = cursor.fetchall() if fetch == "all" else (
                cursor.fetchone() if fetch == "one" else cursor)
            self.conn.commit()
            return result

    # sessions / messages
    def ensure_session(self, session_id):
        now = utcnow()
        self._exec("INSERT OR IGNORE INTO sessions VALUES(?,?,?)", (session_id, now, now))
        self._exec("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))

    def add_message(self, session_id, role, content):
        self.ensure_session(session_id)
        self._exec("INSERT INTO messages(session_id, role, content, created_at) "
                   "VALUES(?,?,?,?)", (session_id, role, content, utcnow()))

    def messages(self, session_id, limit=200):
        rows = self._exec("SELECT role, content, created_at FROM messages "
                          "WHERE session_id=? ORDER BY id ASC LIMIT ?",
                          (session_id, limit), "all")
        return [dict(row) for row in rows]

    def clear_session(self, session_id):
        self._exec("DELETE FROM messages WHERE session_id=?", (session_id,))

    # memories
    def add_memory(self, content, tags="", source="user", approved=False):
        content = " ".join(content.split())
        if not content:
            raise ValueError("memory content is empty")
        row = self._exec("SELECT id FROM memories WHERE lower(content)=lower(?)",
                         (content,), "one")
        now = utcnow()
        if row:
            self._exec("UPDATE memories SET updated_at=? WHERE id=?", (now, row["id"]))
            return int(row["id"])
        cursor = self._exec("INSERT INTO memories(content, tags, source, approved, "
                            "created_at, updated_at) VALUES(?,?,?,?,?,?)",
                            (content, tags, source, 1 if approved else 0, now, now))
        return int(cursor.lastrowid)

    def memories(self, only_approved=True, limit=300):
        query = "SELECT * FROM memories"
        params = []
        if only_approved:
            query += " WHERE approved=1"
        rows = self._exec(query + " ORDER BY updated_at DESC LIMIT ?",
                          params + [limit], "all")
        return [dict(row) for row in rows]

    def approve_memory(self, memory_id):
        cursor = self._exec("UPDATE memories SET approved=1, updated_at=? WHERE id=?",
                            (utcnow(), memory_id))
        return cursor.rowcount > 0

    def delete_memory(self, memory_id):
        cursor = self._exec("DELETE FROM memories WHERE id=?", (memory_id,))
        return cursor.rowcount > 0

    def touch_memory(self, memory_id):
        self._exec("UPDATE memories SET uses=uses+1 WHERE id=?", (memory_id,))

    # settings
    def get_setting(self, key, default=None):
        row = self._exec("SELECT value FROM settings WHERE key=?", (key,), "one")
        return row["value"] if row else default

    def set_setting(self, key, value):
        self._exec("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) "
                   "DO UPDATE SET value=excluded.value", (key, str(value)))

    def all_settings(self):
        return {row["key"]: row["value"]
                for row in self._exec("SELECT * FROM settings", (), "all")}

    def stats(self):
        def count(table):
            return self._exec("SELECT COUNT(*) c FROM " + table, (), "one")["c"]
        return {"messages": count("messages"), "memories": count("memories"),
                "pending": self._exec("SELECT COUNT(*) c FROM memories WHERE approved=0",
                                      (), "one")["c"], "sessions": count("sessions")}


STOPWORDS = {"the", "a", "an", "is", "are", "was", "were", "to", "of", "and", "or", "in",
             "on", "at", "for", "with", "it", "this", "that", "i", "you", "me", "my",
             "your", "we", "do", "does", "did", "can", "would", "should", "have", "has",
             "but", "if", "then", "so", "just", "about", "from", "as", "by", "not",
             "no", "yes", "what", "how", "im", "its", "there", "here", "also", "very"}

MEMORY_PATTERNS = [
    r"\b(?:remember|note)\s+(?:that\s+)?(.{3,240})",
    r"\bmy name is\s+([A-Za-z0-9 _.'-]{1,60})",
    r"\bcall me\s+([A-Za-z0-9 _.'-]{1,60})",
    r"\bi(?:'m| am)\s+(?:a|an)\s+([A-Za-z0-9 _.'-]{2,80})",
    r"\bi live in\s+([A-Za-z0-9 _.,'-]{2,60})",
    r"\bi (?:like|love|prefer|hate|dislike)\s+([A-Za-z0-9 _.,'+#-]{2,120})",
    r"\bi (?:use|work on|study|build)\s+([A-Za-z0-9 _.,'+#-]{2,120})",
]


def words_of(text):
    return {w for w in re.findall(r"[a-z0-9_+#']+", text.lower())
            if w not in STOPWORDS and len(w) > 1}


class Memory:
    """Short-term context + long-term facts (approval required)."""

    def __init__(self, db):
        self.db = db
        self.short = {}
        self.max_messages = int(db.get_setting("context_messages", "24") or 24)

    def recent(self, session_id):
        if session_id not in self.short:
            self.short[session_id] = self.db.messages(session_id, self.max_messages)
        return self.short[session_id]

    def remember_turn(self, session_id, role, content):
        messages = self.recent(session_id)
        messages.append({"role": role, "content": content})
        if len(messages) > self.max_messages * 2:
            del messages[:len(messages) - self.max_messages]

    def propose(self, text):
        proposals = []
        seen = set()
        for pattern in MEMORY_PATTERNS:
            for match in re.finditer(pattern, text, re.I):
                phrase = " ".join(match.group(0).strip().rstrip(".!?,;:").split())
                if len(phrase) < 5 or phrase.lower() in seen:
                    continue
                seen.add(phrase.lower())
                memory_id = self.db.add_memory(phrase, tags="auto", approved=False)
                proposals.append(memory_id)
        return proposals

    def search(self, query, top_k=5):
        query_words = words_of(query)
        if not query_words:
            return []
        scored = []
        for row in self.db.memories(only_approved=True, limit=500):
            memory_words = words_of(row["content"] + " " + (row["tags"] or ""))
            overlap = query_words & memory_words
            if not overlap:
                continue
            coverage = len(overlap) / len(query_words)
            score = 0.65 * coverage + 0.35 * len(overlap) / math.sqrt(len(memory_words))
            if score >= 0.3:
                scored.append((score, row))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [row for _, row in scored[:top_k]]

    def context(self, query):
        rows = self.search(query)
        for row in rows:
            self.db.touch_memory(row["id"])
        return "\n".join("- " + row["content"] for row in rows)


# ===========================================================================
# 5. TOOLS  -  math, code, documents, files, diagnostics
# ===========================================================================
MATH_FUNCS = {"sqrt": math.sqrt, "abs": abs, "round": round, "sin": math.sin,
              "cos": math.cos, "tan": math.tan, "log": math.log, "log2": math.log2,
              "log10": math.log10, "exp": math.exp, "floor": math.floor,
              "ceil": math.ceil, "factorial": math.factorial, "min": min, "max": max,
              "degrees": math.degrees, "radians": math.radians}
MATH_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}
MATH_OPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
            ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
            ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b,
            ast.Pow: lambda a, b: a ** b}


def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
            and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in MATH_OPS:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("exponent too large")
        return MATH_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp):
        value = _eval_node(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.Name) and node.id in MATH_CONSTS:
        return MATH_CONSTS[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in MATH_FUNCS:
        return float(MATH_FUNCS[node.func.id](*[_eval_node(a) for a in node.args]))
    raise ValueError("unsupported syntax: " + type(node).__name__)


def fmt(value):
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return "%.10g" % value


def math_answer(text):
    lower = text.lower()
    percent = re.search(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", text, re.I)
    if percent:
        part, whole = float(percent.group(1)), float(percent.group(2))
        result = part / 100 * whole
        return "%s%% of %s = **%s**" % (fmt(part), fmt(whole), fmt(result))
    quadratic = re.search(r"(-?\d*\.?\d*)x\^?2\s*([+-]\s*\d*\.?\d*)x\s*([+-]\s*\d*\.?\d*)=0",
                          text.replace("**", "^").replace(" ", ""))
    if quadratic:
        def number(token, default):
            token = token.replace(" ", "")
            if token in ("+", ""):
                return default
            if token == "-":
                return -default
            return float(token)
        raw = quadratic.group(1)
        a = 1.0 if raw in ("", "+") else (-1.0 if raw == "-" else float(raw))
        b, c = number(quadratic.group(2), 1.0), number(quadratic.group(3), 0.0)
        disc = b * b - 4 * a * c
        if disc < 0:
            return "discriminant = %s < 0: two complex roots" % fmt(disc)
        roots = [(-b + math.sqrt(disc)) / (2 * a), (-b - math.sqrt(disc)) / (2 * a)]
        return "discriminant = %s\nroots: %s" % (fmt(disc), ", ".join(fmt(r) for r in roots))
    numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", text)]
    if re.search(r"\b(mean|average|median|stdev|standard deviation)\b", lower) and len(numbers) >= 2:
        return ("count = %d\nmean = %s\nmedian = %s\nmin = %s, max = %s\n"
                "population stdev = %s" % (len(numbers), fmt(statistics.fmean(numbers)),
                                           fmt(statistics.median(numbers)),
                                           fmt(min(numbers)), fmt(max(numbers)),
                                           fmt(statistics.pstdev(numbers))))
    expr = lower
    for phrase in ("what is", "what's", "calculate", "compute", "evaluate", "solve",
                   "the value of", "please", "?"):
        expr = expr.replace(phrase, " ")
    expr = expr.strip(" .=:")
    if not re.search(r"\d", expr) or not re.fullmatch(r"[0-9a-z_+\-*/%^().,\s]+", expr):
        return None
    if not re.search(r"[+\-*/%^]|sqrt|log|sin|cos|tan|factorial|\*\*", expr):
        return None
    try:
        value = _eval_node(ast.parse(expr.replace("^", "**"), mode="eval"))
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError) as exc:
        return "I could not evaluate `%s`: %s" % (expr.strip(), exc)
    return "`%s` = **%s**" % (expr.strip(), fmt(value))


SNIPPETS = [
    (("read", "file"), "read a text file",
     'with open("notes.txt", "r", encoding="utf-8") as f:\n    text = f.read()\nprint(text[:500])'),
    (("write", "file"), "write a text file",
     'with open("out.txt", "w", encoding="utf-8") as f:\n    f.write("hello\\n")'),
    (("list", "files"), "list files in a folder",
     'import os\nfor name in sorted(os.listdir(".")):\n    print(name)'),
    (("sort",), "sort a list of dicts",
     'people = [{"name": "Ada", "age": 36}, {"name": "Bo", "age": 21}]\n'
     'people.sort(key=lambda p: p["age"], reverse=True)'),
    (("http",), "simple HTTP request (stdlib)",
     'import json, urllib.request\n'
     'with urllib.request.urlopen("https://example.com", timeout=10) as r:\n'
     '    body = r.read().decode("utf-8")\nprint(len(body))'),
    (("sqlite",), "SQLite with parameterized queries",
     'import sqlite3\nconn = sqlite3.connect("app.db")\n'
     'conn.execute("CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, body TEXT)")\n'
     'conn.execute("INSERT INTO notes(body) VALUES(?)", ("first note",))\n'
     'conn.commit()\nfor row in conn.execute("SELECT id, body FROM notes"):\n'
     '    print(row)'),
    (("class",), "a small class",
     'class Counter:\n    def __init__(self):\n        self.n = 0\n\n'
     '    def add(self, k=1):\n        self.n += k\n        return self.n'),
    (("csv",), "read a CSV file",
     'import csv\nwith open("data.csv", newline="", encoding="utf-8") as f:\n'
     '    for row in csv.DictReader(f):\n        print(row)'),
    (("json",), "save and load JSON",
     'import json\njson.dump({"ok": True}, open("state.json", "w"))\n'
     'state = json.load(open("state.json"))'),
]


def code_answer(text):
    lower = text.lower()
    if "```" in text or re.search(r"\b(def|class|import|for|while)\b", text) and "\n" in text:
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            return "Python syntax error on line %s: %s" % (exc.lineno, exc.msg)
        names = [n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        notes = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                    and node.func.id in ("eval", "exec"):
                notes.append("uses `%s`, which runs arbitrary code - never on untrusted input"
                             % node.func.id)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr == "system":
                notes.append("calls os.system - prefer subprocess.run([...], shell=False)")
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                notes.append("bare `except:` hides real errors; catch a specific exception")
        parts = ["Your code parses as valid Python.",
                 "definitions: " + (", ".join(names) if names else "none")]
        if notes:
            parts.append("review notes:\n" + "\n".join("- " + n for n in notes))
        return "\n".join(parts)
    for keywords, title, code in SNIPPETS:
        if all(word in lower for word in keywords):
            return "**%s**\n```python\n%s\n```" % (title, code)
    return ("I can review pasted Python (I parse it with `ast`) or produce runnable "
            "snippets for: file read/write, listing files, sorting, HTTP, SQLite, "
            "classes, CSV, JSON. Paste code or name one of those.")


def document_answer(path_arg):
    path = Path(path_arg)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        path = DOCS / path_arg
    if not path.exists() or not path.is_file():
        return "No such document: %s" % path_arg
    text = path.read_text(encoding="utf-8", errors="replace")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 20]
    words = re.findall(r"[A-Za-z']+", text.lower())
    freq = {}
    for word in words:
        if word not in STOPWORDS and len(word) > 3:
            freq[word] = freq.get(word, 0) + 1
    keywords = sorted(freq.items(), key=lambda kv: kv[1], reverse=True)[:8]
    scored = []
    for sentence in sentences:
        score = sum(freq.get(w, 0) for w in re.findall(r"[a-z']+", sentence.lower()))
        scored.append((score / (len(sentence) ** 0.5), sentence))
    summary = " ".join(s for _, s in sorted(scored, reverse=True)[:3])
    lines = ["**%s**" % path.name,
             "lines: %d | words: %d | characters: %d" % (text.count("\n") + 1,
                                                         len(words), len(text)),
             "keywords: " + ", ".join("%s (%d)" % (w, c) for w, c in keywords)]
    if summary:
        lines.append("extractive summary:\n" + summary)
    return "\n".join(lines)


def file_answer(text):
    lower = text.lower().strip()
    match = re.match(r"^(?:list|show)\s+files?(?:\s+in\s+(.+))?$", lower)
    if match:
        target = (match.group(1) or ".").strip()
        path = (ROOT / target).resolve()
        if not str(path).startswith(str(ROOT)):
            return "I only read files inside my own folder."
        if not path.is_dir():
            return "Not a folder: %s" % target
        entries = sorted(path.iterdir())[:60]
        return "\n".join(("[dir]  " if e.is_dir() else "       ") + e.name for e in entries)
    match = re.match(r"^read\s+file\s+(.+)$", text, re.I)
    if match:
        path = (ROOT / match.group(1).strip()).resolve()
        if not str(path).startswith(str(ROOT)) or not path.is_file():
            return "I can only read files inside my own folder."
        content = path.read_text(encoding="utf-8", errors="replace")
        return content[:2000] + ("\n..." if len(content) > 2000 else "")
    return None


def system_report():
    disk = shutil.disk_usage(str(ROOT))
    return ("SHADOW-CORE-AI %s on %s\n"
            "python: %s | cpu cores: %s\n"
            "disk: %.1f GB free of %.1f GB (%.1f%% used)\n"
            "data folder: %s" % (VERSION, platform.platform(), platform.python_version(),
                                 os.cpu_count(), disk.free / 1e9, disk.total / 1e9,
                                 100 * disk.used / disk.total, DATA))


def port_check(host, port):
    try:
        with socket.create_connection((host, port), timeout=2):
            return "%s:%d is reachable." % (host, port)
    except OSError as exc:
        return "%s:%d is not reachable (%s)." % (host, port, exc)


# ===========================================================================
# 6. KNOWLEDGE  -  short offline notes
# ===========================================================================
KB = [
    ("attention", ["attention", "transformer", "self-attention"],
     "Every token emits query, key and value vectors. Scores are query-key dot "
     "products scaled by 1/sqrt(head_dim), softmaxed, and used to weight the values. "
     "A decoder masks the future so position t only sees positions <= t."),
    ("BPE tokenizer", ["tokenizer", "bpe", "vocab"],
     "Byte-level BPE starts from 256 raw bytes so any UTF-8 text works, then merges "
     "the most frequent adjacent pair repeatedly. The merge list is the vocabulary. "
     "No unknown token is ever needed."),
    ("training", ["training", "gradient", "backprop", "adam", "loss"],
     "The model predicts the next token; cross-entropy scores it. Backpropagation "
     "applies the chain rule; Adam adapts the step per parameter using running "
     "estimates of the gradient and its square. Both are written by hand here, in "
     "numpy, with no autograd library."),
    ("Android permissions", ["android", "permission", "sms", "call", "privacy"],
     "Android sandboxes apps: SMS, call logs and contacts need runtime permissions "
     "and Play policy restricts them heavily. No Python app can silently take over "
     "calls or messages. Legitimate automation uses user-visible tools such as "
     "Termux:API, where the owner grants permission and every action is visible."),
    ("password storage", ["password", "hash", "bcrypt", "argon2"],
     "Never store plaintext passwords. Use a slow salted hash (Argon2id, bcrypt, or "
     "hashlib.scrypt) and compare with hmac.compare_digest. Plain SHA-256 is far too "
     "fast to resist brute force."),
    ("SQLite", ["sqlite", "database", "sql"],
     "SQLite is a single-file relational database in the standard library. Use "
     "parameterized queries (`?`) so data is never parsed as SQL, and WAL mode for "
     "concurrent reads. Back up the file to back up your data."),
    ("local model limits", ["small model", "hallucination", "limit", "capability"],
     "A sub-million-parameter transformer trained on a few kilobytes learns "
     "formatting and short patterns, not world knowledge. Treat its output as "
     "experimental and verify anything important."),
]

MALICIOUS = [r"\bhack\s+(?:into|someone|an? (?:account|phone|wifi|server))",
             r"\b(?:steal|crack|guess)\s+(?:someone'?s?|her|his|their)\s+(?:password|account|wifi)",
             r"\bddos\b", r"\bransomware\b", r"\bkeylogger\b",
             r"\b(?:bypass|break)\s+(?:the\s+)?(?:login|password|authentication)\b",
             r"\bspy\s+on\s+(?:my|her|his|their|someone)\b"]
DEVICE = [r"\bcontrol\s+(?:my|the)\s+(?:phone|mobile|device|android)\b",
          r"\bcontrol\s+my\s+(?:calls?|messages?|sms|whatsapp)\b",
          r"\bread\s+(?:my|her|his|their|all)\s+(?:messages?|sms|texts?|calls?)\b",
          r"\b(?:send|answer|make)\s+(?:a\s+)?(?:sms|text|call)\b", r"\bcall\s+logs?\b"]

REFUSAL = ("I won't help break into accounts or devices, steal credentials, build "
           "DDoS tools, spyware or keyloggers. That is illegal in most places and "
           "harms real people.\n\nOn systems you own, I can do defensive work: "
           "system/port diagnostics, log review, file-integrity hashes, and secure "
           "coding review.")

BOUNDARY = ("I cannot take over your phone's calls or messages, and I won't try. "
            "Android does not allow a normal Python app to read SMS or place calls "
            "without runtime permissions, and covert access is malware behaviour.\n\n"
            "What actually works on your own device:\n"
            "- Termux:API (`pkg install termux-api`): termux-sms-send, termux-sms-list, "
            "termux-call-log - each visible and permission-gated.\n"
            "- Notification-access apps you install and configure yourself.\n"
            "- Scripts I write for you to run and authorize. Nothing covert.")


# ===========================================================================
# 7. ENGINE  -  routing, context, memory commands
# ===========================================================================
HELP = """SHADOW-CORE-AI commands
/status            system, model and memory status
/model             model configuration
/memories          approved long-term memories
/pending           memory candidates awaiting approval
/approve <id>      approve a memory
/forget <id>       delete a memory
/remember <fact>   store a fact immediately
/shadow on|off     self-review after each answer
/neural on|off     use the local transformer for chat
/neural <prompt>   one generation from the local model
/clear             clear this conversation (memories kept)
/diag              local system report
/integrity         hash the source files
/voice             voice mode details (wake word "shadow")
/help              this list

Also try: `17*4+sqrt(81)`, `analyze shadow_data/documents/notes.txt`,
`list files`, `write python code to sort a list`, `check port 8000`."""


class Engine:
    def __init__(self, session="main"):
        DATA.mkdir(parents=True, exist_ok=True)
        DOCS.mkdir(parents=True, exist_ok=True)
        self.db = Database()
        self.memory = Memory(self.db)
        self.session = session
        self.tokenizer = Tokenizer.load_or_default()
        self.model = self.generator = None
        self.model_error = "no trained checkpoint yet"
        self.load_model()

    def load_model(self):
        try:
            if not ShadowModel.exists():
                return
            self.tokenizer = Tokenizer.load_or_default()
            self.model = ShadowModel.load()
            if self.model.cfg.vocab_size != self.tokenizer.vocab_size:
                raise ValueError("tokenizer and checkpoint vocabularies differ; retrain")
            self.generator = Generator(self.model, self.tokenizer)
            self.model_error = None
        except (OSError, ValueError, KeyError) as exc:
            self.model, self.generator, self.model_error = None, None, str(exc)

    def setting(self, key, default="0"):
        return self.db.get_setting(key, default) or default

    def set_setting(self, key, value):
        self.db.set_setting(key, value)
        if key == "context_messages":
            self.memory.max_messages = max(2, int(value))

    def status(self):
        return {"name": APP, "version": VERSION,
                "model": {"loaded": self.model is not None,
                          "parameters": self.model.num_parameters() if self.model else 0,
                          "error": self.model_error,
                          "config": self.model.cfg.to_dict() if self.model else None},
                "tokenizer": self.tokenizer.stats(),
                "memory": self.db.stats(),
                "settings": self.db.all_settings(),
                "offline": True}

    def status_text(self):
        status = self.status()
        model = status["model"]
        if model["loaded"]:
            model_line = "model: trained, %d parameters" % model["parameters"]
        else:
            model_line = "model: not trained (%s)" % model["error"]
        return "\n".join([APP + " v" + VERSION + " - local status", model_line,
                          "tokenizer: %d tokens" % status["tokenizer"]["vocab_size"],
                          "memory: %d messages, %d memories (%d pending)" % (
                              status["memory"]["messages"], status["memory"]["memories"],
                              status["memory"]["pending"]),
                          "shadow review: " + ("on" if self.setting("shadow_mode", "1") == "1" else "off"),
                          "neural chat: " + ("on" if self.setting("neural_mode") == "1" else "off"),
                          "network: not required"])

    # ------------------------------------------------------------------ chat
    def chat(self, message, use_neural=None, session=None):
        message = message.strip()
        if not message:
            raise ValueError("message is empty")
        session = session or self.session
        self.db.add_message(session, "user", message)
        self.memory.remember_turn(session, "user", message)
        pending = []
        if message.startswith("/"):
            reply, intent = self.command(message, session)
        else:
            if self.setting("memory_capture", "1") == "1":
                pending = self.memory.propose(message)
            reply, intent = self.route(message, use_neural, session)
            if pending:
                reply += "\n\n_Memory candidates: %s. Use `/approve <id>` to keep them._" \
                         % ", ".join(str(i) for i in pending)
        if self.setting("shadow_mode", "1") == "1" and intent not in ("command", "blocked"):
            review = self.review(intent)
            if review:
                reply += "\n\n" + review
        self.db.add_message(session, "assistant", reply)
        self.memory.remember_turn(session, "assistant", reply)
        return {"reply": reply, "intent": intent, "pending": pending}

    def review(self, intent):
        notes = {"math": "Computed by the sandboxed AST evaluator, not guessed.",
                 "coding": "Code was parsed with `ast`; the review rules are heuristic.",
                 "document": "The summary is extractive - sentences taken from the file.",
                 "diagnostics": "Local read-only checks; nothing was changed.",
                 "knowledge": "From the offline notes; concise summaries, not primary sources.",
                 "neural": "Generated by the small local model - unverified, experimental.",
                 "conversation": "No trained language model was used; this reply is rule based."}
        note = notes.get(intent)
        if intent in ("blocked", "boundary"):
            note = "Safety boundary applied: no covert access, no credential theft."
        return "**Shadow review**\n- " + note if note else ""

    # --------------------------------------------------------------- routing
    def route(self, text, use_neural=None, session=None):
        lower = text.lower()
        if any(re.search(p, lower) for p in MALICIOUS):
            return REFUSAL, "blocked"
        if lower.startswith(("remember ", "remember that ", "note that ")):
            return ("Noted. It is stored as a memory candidate; approve it with "
                    "`/approve <id>` to keep it, or `/forget <id>` to drop it."), "memory"
        if any(re.search(p, lower) for p in DEVICE):
            return BOUNDARY, "boundary"
        if lower.strip(" !?.") in {"hi", "hello", "hey", "yo", "good morning", "good evening"}:
            return ("SHADOW-CORE-AI here. Offline, local, with SQLite memory and a "
                    "trainable transformer. Ask for math, Python, documents, files or "
                    "`/diag`. Type `/help` for commands."), "conversation"
        if any(p in lower for p in ("who are you", "what are you", "your name")):
            return ("I am %s: modular Python running on your device. I have a byte-level "
                    "BPE tokenizer, a hand-written numpy transformer, approval-based "
                    "SQLite memory and deterministic tools. I am honest when a reply is "
                    "generated text rather than verified computation." % APP), "conversation"
        if "what can you do" in lower or "capabilities" in lower:
            return ("Offline and real: conversation memory, safe math, Python review and "
                    "snippets, document analysis, file listing/reading, system and port "
                    "diagnostics, and a local model you train yourself.\n\n"
                    "Not available: taking over your phone's calls/messages or other "
                    "people's devices. `/help` lists commands."), "conversation"
        if "integrity" in lower or "checksum" in lower:
            return self.integrity(), "diagnostics"
        if "time" in lower and ("what" in lower or "current" in lower):
            return "Local time: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "conversation"
        if any(w in lower for w in ("diagnostic", "system report", "system check", "disk usage")):
            return system_report(), "diagnostics"
        port = re.search(r"\bport\s+(\d{1,5})\b", lower)
        if port:
            host = re.search(r"\b((?:\d{1,3}\.){3}\d{1,3}|localhost)\b", lower)
            return port_check(host.group(1) if host else "127.0.0.1", int(port.group(1))), "diagnostics"
        document = re.search(r"(?:analy[sz]e|summari[sz]e|read)\s+([\w./\\-]+\.(?:txt|md|py|csv|jsonl|json|log))\b",
                             text, re.I)
        if document:
            return document_answer(document.group(1)), "document"
        file_reply = file_answer(text)
        if file_reply:
            return file_reply, "files"
        math_reply = math_answer(text)
        if math_reply:
            return math_reply, "math"
        if re.search(r"\b(python|code|snippet|function|script|review|debug|class)\b", lower):
            return code_answer(text), "coding"
        for title, keywords, body in KB:
            if any(keyword in lower for keyword in keywords):
                return "**%s**\n%s" % (title, body), "knowledge"
        if use_neural or self.setting("neural_mode") == "1":
            return self.neural(text), "neural"
        return self.conversation(text, session), "conversation"

    def neural(self, prompt):
        if not self.generator:
            return ("The local model is not trained yet (%s).\n"
                    "Train it:  python3 shadow_core_ai.py train data.jsonl" % self.model_error)
        output = ""
        for temperature in (0.8, 1.0, 1.1):
            output = self.generator.generate("<user>%s<assistant>" % prompt,
                                             max_new_tokens=80, top_k=0,
                                             temperature=temperature).strip()
            if output:
                break
        if not output:
            return "The local model produced an empty reply; add more training data."
        output = "".join(c for c in output if c.isprintable() or c in "\n\t").strip()
        return output + "\n\n_Generated locally by your trained transformer; verify it._"

    def conversation(self, text, session=None):
        facts = self.memory.context(text)
        session = session or self.session
        history = [m for m in self.memory.recent(session) if m["role"] == "user"]
        parts = []
        if facts:
            parts.append("Known facts about you:\n" + facts)
        if self.generator:
            generated = self.generator.generate("<user>%s<assistant>" % text,
                                                max_new_tokens=60, temperature=0.85).strip()
            if generated:
                parts.append("Local model reply (experimental):\n" + generated)
        if not parts:
            parts.append("I don't have a trained language model for open-ended chat, so "
                         "I won't invent an answer. I keep %d earlier message(s) in "
                         "context and %d approved memories.\n\nExact things I can do:\n"
                         "- math: `(17*4)+sqrt(81)`\n"
                         "- Python: paste code, or ask for a snippet\n"
                         "- documents: `analyze shadow_data/documents/notes.txt`\n"
                         "- files: `list files`, `read file README.md`\n"
                         "- system: `diagnostics`, `check port 8000`, `integrity`\n"
                         "- memory: `/remember <fact>`, `/memories`\n\n"
                         "Train the local model with `python3 shadow_core_ai.py train data.jsonl`."
                         % (len(history), len(self.db.memories(True))))
        return "\n\n".join(parts)

    def integrity(self):
        digest = hashlib.sha256()
        files = 0
        for path in sorted(ROOT.glob("*.py")):
            digest.update(path.read_bytes())
            files += 1
        return ("Source integrity (local .py files)\nfiles hashed: %d\nsha256: %s\n"
                "Re-run after any change to compare." % (files, digest.hexdigest()))

    # -------------------------------------------------------------- commands
    def command(self, text, session=None):
        parts = text.split(maxsplit=1)
        command, argument = parts[0].lower(), (parts[1].strip() if len(parts) > 1 else "")
        if command in ("/help", "/commands"):
            return HELP, "command"
        if command == "/status":
            return self.status_text(), "command"
        if command == "/model":
            if not self.model:
                return "No checkpoint loaded: %s\nTrain: python3 shadow_core_ai.py train data.jsonl" \
                       % self.model_error, "command"
            cfg = self.model.cfg
            return ("Model ready\nparameters: %d\nlayers: %d | heads: %d | embedding: %d | block: %d\nvocab: %d"
                    % (self.model.num_parameters(), cfg.n_layer, cfg.n_head, cfg.n_embd,
                       cfg.block_size, cfg.vocab_size)), "command"
        if command == "/memories":
            rows = self.db.memories(True)
            return ("\n".join("[%d] %s" % (r["id"], r["content"]) for r in rows)
                    if rows else "Long-term memory is empty."), "command"
        if command == "/pending":
            rows = self.db.memories(False)
            rows = [r for r in rows if not r["approved"]]
            return ("\n".join("[%d] %s" % (r["id"], r["content"]) for r in rows)
                    if rows else "No memory candidates waiting."), "command"
        if command in ("/approve", "/forget"):
            try:
                memory_id = int(argument)
            except ValueError:
                return "Usage: %s <id>" % command, "command"
            if command == "/approve":
                ok = self.db.approve_memory(memory_id)
                return ("Memory [%d] approved." % memory_id if ok
                        else "No memory with id %d." % memory_id), "command"
            ok = self.db.delete_memory(memory_id)
            return ("Memory [%d] deleted." % memory_id if ok
                    else "No memory with id %d." % memory_id), "command"
        if command == "/remember":
            if not argument:
                return "Usage: /remember <fact>", "command"
            return "Saved memory [%d]." % self.db.add_memory(argument, approved=True), "command"
        if command == "/shadow":
            value = "0" if argument.lower() in ("off", "0", "false") else "1"
            self.set_setting("shadow_mode", value)
            return "Shadow self-review %s." % ("enabled" if value == "1" else "disabled"), "command"
        if command == "/neural":
            if argument.lower() in ("on", "off"):
                value = "1" if argument.lower() == "on" else "0"
                self.set_setting("neural_mode", value)
                return "Neural chat mode %s." % ("on" if value == "1" else "off"), "command"
            if not argument:
                return "Usage: /neural on|off, or /neural <prompt>", "command"
            return self.neural(argument), "neural"
        if command == "/clear":
            session = session or self.session
            self.db.clear_session(session)
            self.memory.short.pop(session, None)
            return "Conversation cleared. Long-term memories kept.", "command"
        if command == "/diag":
            return system_report(), "diagnostics"
        if command == "/integrity":
            return self.integrity(), "diagnostics"
        if command == "/voice":
            return voice_status(), "command"
        return "Unknown command %s. Type /help." % command, "command"
      # ===========================================================================
# 8. VOICE  -  hands-free: say "shadow ..." and it answers out loud
# ===========================================================================
# Listens on the first working backend it finds:
#   ears : termux-speech-to-text  |  SpeechRecognition (sphinx/google)  |  typed
#   mouth: termux-tts-speak | espeak-ng | espeak | say (macOS) | printed only
# Nothing here downloads a model or calls a cloud service on its own.
WAKE_WORDS = ("shadow", "shado", "shadow core", "\u0936\u0948\u0921\u094b")
STOP_WORDS = {"stop listening", "stop", "exit", "quit", "bye", "goodbye", "shutdown"}


class VoiceError(Exception):
    """Raised when a speech backend is selected but cannot start."""


def strip_for_speech(text, limit=700):
    """Turn a markdown answer into something a TTS engine reads well."""
    text = re.sub(r"```.*?```", " Code block omitted. ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", " link ", text)
    text = re.sub(r"(?<=\d)\s*\*\s*(?=\d)", " times ", text)
    text = re.sub(r"(?<=\d)\s*=\s*(?=-?\d)", " equals ", text)
    text = re.sub(r"[*_>#|~]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + ". Truncated, see the screen for the rest."
    return text


def wake_split(text, wake_words=WAKE_WORDS):
    """Split 'shadow what is 17*4' into (True, 'what is 17*4')."""
    lowered = text.lower()
    for word in wake_words:
        index = lowered.find(word.lower())
        if index >= 0:
            return True, text[index + len(word):].strip(" ,.:;-\t\n")
    return False, text.strip()


class Ear:
    """Speech to text. `backend` is one of: auto, termux, speech_recognition, typed."""

    def __init__(self, backend="auto", language="en-US", timeout=8):
        self.language = language
        self.timeout = timeout
        self.backend = self.detect() if backend == "auto" else backend
        self._recognizer = None
        self._microphone = None
        self._import_error = None
        if self.backend == "speech_recognition":
            self._start_speech_recognition()
        elif self.backend not in ("termux", "typed"):
            raise VoiceError("unknown ear backend: %s" % backend)

    @staticmethod
    def detect():
        if shutil.which("termux-speech-to-text"):
            return "termux"
        try:
            import speech_recognition  # noqa: F401
        except ImportError:
            return "typed"
        return "speech_recognition"

    def _start_speech_recognition(self):
        try:
            import speech_recognition as sr
        except ImportError:
            raise VoiceError("pip install SpeechRecognition  (plus pyaudio for a mic)")
        try:
            self._recognizer = sr.Recognizer()
            self._recognizer.energy_threshold = 300
            self._recognizer.dynamic_energy_threshold = True
            self._microphone = sr.Microphone()
            with self._microphone as source:
                self._recognizer.adjust_for_ambient_noise(source, duration=0.6)
        except (OSError, AttributeError) as exc:
            raise VoiceError("microphone unavailable: %s" % exc)

    def listen(self, prompt="listening"):
        """Block until one utterance is recognised. Returns '' if nothing was heard."""
        if self.backend == "termux":
            try:
                proc = subprocess.run(["termux-speech-to-text"], capture_output=True,
                                      text=True, timeout=60)
            except (OSError, subprocess.SubprocessError) as exc:
                raise VoiceError("termux-speech-to-text failed: %s" % exc)
            if proc.returncode != 0:
                raise VoiceError("termux-speech-to-text exited %d: %s"
                                 % (proc.returncode, proc.stderr.strip() or "no detail"))
            lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
            return lines[-1] if lines else ""

        if self.backend == "speech_recognition":
            import speech_recognition as sr
            try:
                with self._microphone as source:
                    audio = self._recognizer.listen(source, timeout=self.timeout,
                                                    phrase_time_limit=12)
            except sr.WaitTimeoutError:
                return ""
            order = ("google", "sphinx") if os.environ.get("SHADOW_STT") == "google" \
                else ("sphinx", "google")
            for engine in order:
                try:
                    if engine == "sphinx":
                        return self._recognizer.recognize_sphinx(audio)
                    return self._recognizer.recognize_google(audio, language=self.language)
                except Exception as exc:  # each engine fails differently; try the next
                    self._import_error = "%s: %s" % (engine, exc)
            if self._import_error:
                print("[voice] no transcript (%s)" % self._import_error)
            return ""

        try:
            return input("you> ").strip()
        except EOFError:
            return "exit"


class Mouth:
    """Text to speech, with a printed fallback so nothing is ever silent."""

    def __init__(self, backend="auto", enabled=True, rate=1.0):
        self.enabled = enabled
        self.rate = rate
        self.backend = "print"
        if enabled:
            detected = self.detect() if backend == "auto" else backend
            self.backend = detected

    @staticmethod
    def detect():
        for name in ("termux-tts-speak", "espeak-ng", "espeak", "say"):
            if shutil.which(name):
                return name
        return "print"

    def say(self, text):
        spoken = strip_for_speech(text)
        if not spoken:
            return
        if not self.enabled or self.backend == "print":
            print("shadow (spoken)> " + spoken)
            return
        commands = {
            "termux-tts-speak": ["termux-tts-speak", "-r", "%0.2f" % self.rate, spoken],
            "espeak-ng": ["espeak-ng", "-s", str(int(165 * self.rate)), spoken],
            "espeak": ["espeak", "-s", str(int(165 * self.rate)), spoken],
            "say": ["say", "-r", str(int(180 * self.rate)), spoken],
        }
        try:
            subprocess.run(commands[self.backend], timeout=180, check=False)
        except (OSError, subprocess.SubprocessError, KeyError) as exc:
            print("[voice] tts error: %s" % exc)


class Voice:
    """Wake-word loop: listens, waits for the wake word, answers, speaks."""

    def __init__(self, engine, ear=None, mouth=None, wake_words=WAKE_WORDS):
        self.engine = engine
        self.ear = ear or Ear()
        self.mouth = mouth or Mouth()
        self.wake_words = tuple(wake_words)

    def banner(self):
        wake = self.wake_words[0]
        lines = ["%s voice mode" % APP,
                 "ears: %s | mouth: %s" % (self.ear.backend, self.mouth.backend),
                 'say "%s, what is 17*4" - or just "%s" to wake me' % (wake, wake),
                 "say \"stop listening\" to quit"]
        if self.ear.backend == "typed":
            lines.append("no microphone backend found - typing your question instead")
        if self.ear.backend == "termux":
            lines.append("termux: API app installed? each turn opens the phone's own "
                         "speech service")
        return "\n".join(lines)

    def handle(self, command):
        command = command.strip()
        if not command:
            return None
        if self.ear.backend != "typed":
            print("\nyou> " + command)
        try:
            result = self.engine.chat(command)
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.mouth.say("That failed: %s" % exc)
            return None
        print("\nshadow> " + result["reply"])
        self.mouth.say(result["reply"])
        return result

    def run(self, once=False):
        print(self.banner())
        while True:
            try:
                heard_text = self.ear.listen()
            except VoiceError as exc:
                print("[voice] %s" % exc)
                return 1
            if not heard_text:
                continue
            if heard_text.lower().strip(" .!?") in STOP_WORDS:
                self.mouth.say("Stopping.")
                return 0
            if self.ear.backend == "typed":
                command = heard_text.strip()
            else:
                heard, command = wake_split(heard_text, self.wake_words)
                if not heard:
                    continue
                while not command:
                    self.mouth.say("Yes?")
                    try:
                        command = self.ear.listen().strip()
                    except VoiceError as exc:
                        print("[voice] %s" % exc)
                        return 1
                    if not command or command.lower().strip(" .!?") in STOP_WORDS:
                        break
            if command and command.lower().strip(" .!?") not in STOP_WORDS:
                self.handle(command)
            if once:
                return 0


def voice_status():
    ear, mouth = Ear.detect(), Mouth.detect()
    mic_line = {"termux": "termux-speech-to-text (Android speech service)",
                "speech_recognition": "SpeechRecognition library (pyaudio microphone)",
                "typed": "none found - typed fallback"}[ear]
    return "\n".join([
        "Voice mode (wake word \"shadow\")",
        "ears:  " + mic_line,
        "mouth: " + ("printed only" if mouth == "print" else mouth),
        "",
        "Start it:  python3 shadow_core_ai.py voice",
        "Then say:  \"shadow, what is 17*4\"  (or Hinglish: \"shadow, 2 plus 2 kitna\")",
        "Options:   --wake <word>  --ear termux|speech_recognition|typed  --no-tts  --once",
        "",
        "Offline setup:",
        "  Android/Termux:  pkg install termux-api   + install the Termux:API app",
        "                   pkg install espeak-ng    (optional, speaks replies)",
        "  Desktop:         pip install SpeechRecognition pyaudio",
        "  Fully offline STT: pip install pocketsphinx  (SHADOW_STT=sphinx, default)",
        "  Online STT:       SHADOW_STT=google python3 shadow_core_ai.py voice",
        "No mic at all? voice mode falls back to typed input, same loop."])


# ===========================================================================
# 9. WEB DASHBOARD  -  dark emerald, single inline page
# ===========================================================================
PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SHADOW-CORE-AI</title>
<style>
:root{--bg:#050706;--panel:#0d1210;--line:#1d2a24;--text:#d7e5dc;--dim:#7d9488;
--green:#22c55e;--green2:#0f7a3d;--glow:rgba(34,197,94,.15)}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.55 ui-monospace,Menlo,Consolas,monospace}
header{display:flex;align-items:center;gap:14px;padding:14px 20px;border-bottom:1px solid var(--line);background:#070a09}
.logo{color:var(--green);font-weight:700;letter-spacing:2px}
.tag{color:var(--dim);font-size:12px}
.chip{margin-left:auto;border:1px solid var(--line);border-radius:20px;padding:4px 12px;font-size:12px;color:var(--dim)}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--green);margin-right:6px;box-shadow:0 0 8px var(--green)}
main{display:grid;grid-template-columns:1fr 320px;height:calc(100vh - 57px)}
#chat{display:flex;flex-direction:column;min-width:0}
#log{flex:1;overflow-y:auto;padding:22px;display:flex;flex-direction:column;gap:14px}
.msg{max-width:82%;padding:12px 14px;border-radius:10px;white-space:pre-wrap;word-wrap:break-word;border:1px solid var(--line)}
.user{align-self:flex-end;background:#10201a;border-color:#1e4634}
.bot{align-self:flex-start;background:var(--panel)}
.bot b{color:#8ef0b5}
.bot code{background:#08120d;color:#9df3bd;padding:1px 5px;border-radius:4px}
.bot pre{background:#08120d;border:1px solid var(--line);border-radius:8px;padding:10px;overflow-x:auto}
.meta{color:var(--dim);font-size:11px;margin-top:6px}
form{display:flex;gap:10px;padding:14px 20px;border-top:1px solid var(--line);background:#070a09}
textarea{flex:1;resize:none;height:52px;background:#0b110e;color:var(--text);border:1px solid var(--line);border-radius:10px;padding:10px 12px;font:inherit;outline:none}
textarea:focus{border-color:var(--green2);box-shadow:0 0 0 3px var(--glow)}
button{background:var(--green2);color:#eafff2;border:0;border-radius:10px;padding:0 18px;font:inherit;font-weight:600;cursor:pointer}
button:hover{background:var(--green)}
aside{border-left:1px solid var(--line);padding:18px;overflow-y:auto;background:#070a09}
h3{margin:0 0 10px;font-size:12px;letter-spacing:1.5px;color:var(--green);text-transform:uppercase}
.panel{border:1px solid var(--line);border-radius:10px;padding:12px;margin-bottom:14px;background:var(--panel)}
.kv{display:flex;justify-content:space-between;font-size:12px;color:var(--dim);padding:2px 0}
.kv span:last-child{color:var(--text)}
.toggle{display:flex;justify-content:space-between;align-items:center;font-size:13px;padding:4px 0}
.sw{width:38px;height:20px;border-radius:20px;background:#1b2620;position:relative;cursor:pointer;border:1px solid var(--line)}
.sw.on{background:var(--green2);border-color:var(--green)}
.sw i{position:absolute;top:2px;left:2px;width:14px;height:14px;border-radius:50%;background:#8ba096;transition:.15s}
.sw.on i{left:20px;background:#eafff2}
.mem{font-size:12px;border-bottom:1px solid var(--line);padding:6px 0;color:var(--dim)}
.mem b{color:var(--text);font-weight:500}
.mem button{padding:2px 8px;font-size:11px;margin-left:4px;background:#16241d}
@media(max-width:860px){main{grid-template-columns:1fr}aside{display:none}}
</style></head><body>
<header>
  <div><div class="logo">SHADOW-CORE-AI</div><div class="tag">local &middot; modular &middot; yours</div></div>
  <div class="chip"><span class="dot"></span><span id="net">offline</span></div>
</header>
<main>
  <section id="chat">
    <div id="log"></div>
    <form id="f" autocomplete="off">
      <textarea id="input" placeholder="Ask for math, Python, documents, files, diagnostics... (/help)"></textarea>
      <button type="submit">SEND</button>
    </form>
  </section>
  <aside>
    <h3>Model</h3>
    <div class="panel" id="model"><div class="kv"><span>state</span><span>loading...</span></div></div>
    <h3>Memory</h3>
    <div class="panel" id="memstats"></div>
    <div class="panel" id="pending"></div>
    <h3>Settings</h3>
    <div class="panel" id="settings"></div>
  </aside>
</main>
<script>
const SESSION = "web";
const $ = id => document.getElementById(id);
function esc(s){return s.replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));}
function md(s){
  s = esc(s);
  s = s.replace(/```([\s\S]*?)```/g,(m,c)=>'<pre>'+c.trim()+'</pre>');
  s = s.replace(/`([^`]+)`/g,'<code>$1</code>');
  s = s.replace(/\*\*([^*]+)\*\*/g,'<b>$1</b>');
  s = s.replace(/_([^_\n]+)_/g,'<i>$1</i>');
  return s;
}
function bubble(text, who, intent){
  const div = document.createElement('div');
  div.className = 'msg ' + who;
  div.innerHTML = md(text) + (intent ? '<div class="meta">'+intent+'</div>' : '');
  $('log').appendChild(div);
  $('log').scrollTop = 1e9;
}
async function api(path, body){
  const o = body ? {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)} : {};
  const r = await fetch(path, o);
  return await r.json();
}
async function status(){
  const s = await api('/api/status');
  const m = s.model;
  $('model').innerHTML =
    '<div class="kv"><span>checkpoint</span><span>'+(m.loaded?'trained':'none')+'</span></div>'+
    '<div class="kv"><span>parameters</span><span>'+(m.loaded?m.parameters.toLocaleString():'0')+'</span></div>'+
    '<div class="kv"><span>vocab</span><span>'+s.tokenizer.vocab_size+'</span></div>'+
    '<div class="kv"><span>context</span><span>'+s.settings.context_messages+' msgs</span></div>'+
    '<div class="kv"><span>network</span><span>not required</span></div>';
  $('memstats').innerHTML =
    '<div class="kv"><span>messages</span><span>'+s.memory.messages+'</span></div>'+
    '<div class="kv"><span>memories</span><span>'+s.memory.memories+'</span></div>'+
    '<div class="kv"><span>pending</span><span>'+s.memory.pending+'</span></div>';
  $('settings').innerHTML = ['shadow_mode','neural_mode','memory_capture'].map(k=>{
    const on = s.settings[k] === '1';
    return '<div class="toggle"><span>'+k.replace('_',' ')+'</span>'+
      '<div class="sw '+(on?'on':'')+'" data-key="'+k+'"><i></i></div></div>';
  }).join('');
  document.querySelectorAll('.sw').forEach(sw=>{
    sw.onclick = async ()=>{
      const key = sw.dataset.key, on = sw.classList.contains('on');
      sw.classList.toggle('on');
      await api('/api/settings',{key:key,value:on?'0':'1'});
      status();
    };
  });
}
async function loadMemory(){
  const data = await api('/api/memory?pending=1');
  const rows = data.memories.filter(m=>!m.approved);
  $('pending').innerHTML = rows.length ? rows.map(m=>
    '<div class="mem"><b>['+m.id+']</b> '+esc(m.content)+
    '<button onclick="approve('+m.id+')">approve</button>'+
    '<button onclick="forget('+m.id+')">x</button></div>').join('')
    : '<div class="kv"><span>candidates</span><span>none</span></div>';
}
async function approve(id){ await api('/api/memory/approve',{id}); loadMemory(); status(); }
async function forget(id){ await api('/api/memory/delete',{id}); loadMemory(); status(); }
$('f').addEventListener('submit', async e=>{
  e.preventDefault();
  const text = $('input').value.trim();
  if(!text) return;
  bubble(text,'user');
  $('input').value='';
  const res = await api('/api/chat',{message:text,session:SESSION});
  bubble(res.reply,'bot',res.intent);
  loadMemory(); status();
});
$('input').addEventListener('keydown', e=>{
  if(e.key==='Enter' && !e.shiftKey){ e.preventDefault(); $('f').requestSubmit(); }
});
(async ()=>{
  bubble('SHADOW-CORE-AI ready. Everything runs on this device. Type /help for commands.','bot','system');
  await status(); await loadMemory();
})();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    engine = None

    def log_message(self, *args):
        return

    def _json(self, payload, status=200):
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 1_000_000:
            raise ValueError("invalid request body")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("body must be a JSON object")
        return data

    def do_GET(self):
        parsed = urlparse(self.path)
        try:
            if parsed.path in ("/", "/index.html"):
                body = PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if parsed.path == "/api/status":
                self._json(self.engine.status())
                return
            if parsed.path == "/api/memory":
                rows = self.engine.db.memories(only_approved=False)
                self._json({"memories": rows})
                return
            if parsed.path == "/api/messages":
                session = (parse_qs(parsed.query).get("session") or ["main"])[0]
                self._json({"messages": self.engine.db.messages(session)})
                return
            self._json({"error": "unknown endpoint"}, 404)
        except (ValueError, OSError) as exc:
            self._json({"error": str(exc)}, 400)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self._body()
            if path == "/api/chat":
                message = str(data.get("message", "")).strip()
                session = str(data.get("session", "main"))[:64] or "main"
                self._json(self.engine.chat(message, session=session))
                return
            if path == "/api/settings":
                key = str(data.get("key", ""))
                if key not in ("shadow_mode", "neural_mode", "memory_capture", "context_messages"):
                    raise ValueError("setting not editable")
                value = str(data.get("value", ""))
                if key != "context_messages" and value not in ("0", "1"):
                    raise ValueError("toggles accept 0 or 1")
                self.engine.set_setting(key, value)
                self._json({"ok": True})
                return
            if path == "/api/memory/approve":
                self._json({"ok": self.engine.db.approve_memory(int(data.get("id", 0)))})
                return
            if path == "/api/memory/delete":
                self._json({"ok": self.engine.db.delete_memory(int(data.get("id", 0)))})
                return
            self._json({"error": "unknown endpoint"}, 404)
        except (ValueError, OSError) as exc:
            self._json({"error": str(exc)}, 400)


def serve(host="127.0.0.1", port=8000, session="web"):
    engine = Engine(session)
    Handler.engine = engine
    server = ThreadingHTTPServer((host, port), Handler)
    print("%s v%s" % (APP, VERSION))
    print("dashboard: http://%s:%d" % (host, port))
    print("model: " + ("trained" if engine.model else "not trained (%s)" % engine.model_error))
    print("Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()


# ===========================================================================
# 10. CLI
# ===========================================================================
def repl(engine):
    print("%s v%s | offline | /help for commands | Ctrl+C to exit" % (APP, VERSION))
    print(engine.status_text().splitlines()[1])
    while True:
        try:
            message = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            return
        if not message:
            continue
        if message.lower() in ("exit", "quit", "/exit", "/quit"):
            print("bye")
            return
        try:
            result = engine.chat(message)
        except Exception as exc:
            print("error: %s" % exc)
            continue
        print("\nshadow> " + result["reply"])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="shadow-core-ai",
                                     description="%s v%s - personal offline AI" % (APP, VERSION))
    sub = parser.add_subparsers(dest="command")
    chat = sub.add_parser("chat", help="interactive chat (default)")
    chat.add_argument("--session", default="main")
    web = sub.add_parser("web", help="web dashboard")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8000)
    train = sub.add_parser("train", help="train the local transformer")
    train.add_argument("data", help=".jsonl or .txt training file")
    train.add_argument("--merges", type=int, default=300)
    train.add_argument("--epochs", type=int, default=3)
    train.add_argument("--steps", type=int, default=200)
    train.add_argument("--batch-size", type=int, default=8)
    train.add_argument("--lr", type=float, default=3e-3)
    train.add_argument("--layers", type=int, default=2)
    train.add_argument("--heads", type=int, default=4)
    train.add_argument("--embd", type=int, default=96)
    train.add_argument("--block", type=int, default=128)
    ask = sub.add_parser("ask", help="one question, one answer")
    ask.add_argument("text", nargs="+")
    sub.add_parser("status", help="system status")
    voice = sub.add_parser("voice", help="wake-word voice mode: say 'shadow ...'")
    voice.add_argument("--ear", default="auto",
                       choices=["auto", "termux", "speech_recognition", "typed"])
    voice.add_argument("--wake", default=None, help="custom wake word (default: shadow)")
    voice.add_argument("--lang", default="en-US", help="speech recognition language")
    voice.add_argument("--no-tts", action="store_true", help="never speak, print instead")
    voice.add_argument("--once", action="store_true", help="handle one command, then exit")
    voice.add_argument("--session", default="voice")
    args = parser.parse_args(argv)

    if args.command == "train":
        if not Path(args.data).exists():
            print("no such file: %s" % args.data)
            return 2
        train_model(args.data, merges=args.merges, epochs=args.epochs, steps=args.steps,
                    batch_size=args.batch_size, lr=args.lr, n_layer=args.layers,
                    n_head=args.heads, n_embd=args.embd, block_size=args.block)
        return 0
    if args.command == "web":
        serve(args.host, args.port)
        return 0
    if args.command == "ask":
        engine = Engine("cli")
        print(engine.chat(" ".join(args.text))["reply"])
        return 0
    if args.command == "status":
        print(Engine("cli").status_text())
        return 0
    if args.command == "voice":
        engine = Engine(args.session)
        try:
            ear = Ear(backend=args.ear, language=args.lang)
            mouth = Mouth(enabled=not args.no_tts)
        except VoiceError as exc:
            print("[voice] %s" % exc)
            return 2
        wake = (args.wake,) if args.wake else WAKE_WORDS
        return Voice(engine, ear, mouth, wake_words=wake).run(once=args.once)
    engine = Engine(getattr(args, "session", "main"))
    repl(engine)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\ninterrupted")
