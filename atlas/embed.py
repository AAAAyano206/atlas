"""轻量向量：把词哈希到固定维度，做 TF-IDF 风格的余弦检索。

这不是神经网络嵌入，是「哈希词袋 + 子线性词频 + IDF」；好处是零模型、可复现，
中文用字符二元组，英文用词。
"""

from __future__ import annotations

import array
import math
import re
from collections import Counter
from typing import Dict, Iterable, List

DIM = 256
_WORD = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]")


def tokens(text: str) -> List[str]:
    pieces = _WORD.findall(text.lower())
    words: List[str] = []
    cjk_run: List[str] = []
    for piece in pieces:
        if len(piece) == 1 and "\u4e00" <= piece <= "\u9fff":
            cjk_run.append(piece)
            continue
        if cjk_run:
            words.extend(cjk_run)
            words.extend(left + right for left, right in zip(cjk_run, cjk_run[1:]))
            cjk_run = []
        words.append(piece)
    if cjk_run:
        words.extend(cjk_run)
        words.extend(left + right for left, right in zip(cjk_run, cjk_run[1:]))
    return words


def _bucket(token: str) -> int:
    import hashlib

    return int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=4).digest(), "big") % DIM


def _sign(token: str) -> float:
    import hashlib

    return 1.0 if hashlib.blake2b(token.encode("utf-8"), digest_size=1).digest()[0] & 1 else -1.0


def vector(text: str, idf: Dict[str, float] = None) -> array.array:
    counts = Counter(tokens(text))
    values = array.array("f", [0.0] * DIM)
    for token, count in counts.items():
        weight = (1.0 + math.log(count)) * ((idf or {}).get(token, 1.0))
        values[_bucket(token)] += _sign(token) * weight
    norm = math.sqrt(sum(value * value for value in values)) or 1.0
    for index in range(DIM):
        values[index] /= norm
    return values


def to_bytes(values: array.array) -> bytes:
    return values.tobytes()


def from_bytes(blob: bytes) -> array.array:
    values = array.array("f")
    values.frombytes(blob)
    return values


def cosine(left: Iterable[float], right: Iterable[float]) -> float:
    return float(sum(a * b for a, b in zip(left, right)))


def idf_table(documents: List[str]) -> Dict[str, float]:
    total = len(documents) or 1
    df: Counter = Counter()
    for document in documents:
        df.update(set(tokens(document)))
    return {token: math.log((1 + total) / (1 + count)) + 1.0 for token, count in df.items()}
