"""切块：按标题与段落整理，块之间留一点重叠。"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

TARGET = 900
OVERLAP = 120
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def split_sections(text: str) -> List[Tuple[str, str]]:
    sections: List[Tuple[str, str]] = []
    heading = ""
    buffer: List[str] = []
    for line in text.splitlines():
        match = _HEADING.match(line)
        if match:
            if any(piece.strip() for piece in buffer):
                sections.append((heading, "\n".join(buffer).strip()))
            heading = match.group(2).strip()
            buffer = []
        else:
            buffer.append(line)
    if any(piece.strip() for piece in buffer):
        sections.append((heading, "\n".join(buffer).strip()))
    if not sections:
        sections = [("", text.strip())]
    return [(title, body) for title, body in sections if body]


def _split_long(paragraph: str, target: int, overlap: int) -> List[str]:
    pieces: List[str] = []
    start = 0
    while start < len(paragraph):
        end = min(len(paragraph), start + target)
        if end < len(paragraph):
            window = paragraph[start:end]
            for mark in ("。", "！", "？", ". ", "\n", "，", ","):
                cut = window.rfind(mark)
                if cut > target // 2:
                    end = start + cut + len(mark)
                    break
        pieces.append(paragraph[start:end].strip())
        if end >= len(paragraph):
            break
        start = max(start + 1, end - overlap)
    return [piece for piece in pieces if piece]


def chunk_text(text: str, heading: str = "", target: int = TARGET, overlap: int = OVERLAP) -> List[Dict[str, str]]:
    chunks: List[Dict[str, str]] = []
    for section_heading, body in split_sections(text):
        title = section_heading or heading
        paragraphs = [piece.strip() for piece in re.split(r"\n\s*\n", body) if piece.strip()]
        current: List[str] = []
        size = 0
        for paragraph in paragraphs:
            parts = [paragraph] if len(paragraph) <= target else _split_long(paragraph, target, overlap)
            for part in parts:
                if current and size + len(part) + 2 > target:
                    chunks.append({"heading": title, "text": "\n\n".join(current)})
                    tail = current[-1][-overlap:] if current else ""
                    current = [tail, part] if tail else [part]
                    size = len("\n\n".join(current))
                else:
                    current.append(part)
                    size += len(part) + 2
        if current:
            chunks.append({"heading": title, "text": "\n\n".join(current)})
    return [chunk for chunk in chunks if chunk["text"].strip()]


def title_for(text: str, fallback: str) -> str:
    for line in text.splitlines():
        match = _HEADING.match(line)
        if match:
            return match.group(2).strip()
    return fallback
