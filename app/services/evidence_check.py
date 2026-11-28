from __future__ import annotations

import re
from difflib import SequenceMatcher

NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_PUNCT_RE = re.compile(r"[\s，。；：、,.!?！？；:\"'“”‘’（）()\[\]【】<>《》]")
THRESHOLD = 0.30


def _numbers(text: str) -> set[str]:
    return set(NUMBER_RE.findall(text))


def _number_supported(num: str, source_numbers: set[str]) -> bool:
    if num in source_numbers:
        return True
    return any(num in candidate or candidate in num for candidate in source_numbers)


def _normalize(text: str) -> str:
    return _PUNCT_RE.sub("", text).lower()


def _ngrams(text: str, n: int = 2) -> set[str]:
    normalized = _normalize(text)
    if not normalized:
        return set()
    if len(normalized) <= n:
        return {normalized}
    return {normalized[i : i + n] for i in range(len(normalized) - n + 1)}


def similarity(text: str, source: str) -> float:
    a, b = _ngrams(text), _ngrams(source)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def check_bullet(text: str, source_block: str, threshold: float = THRESHOLD) -> tuple[bool, float, list[str]]:
    lines = [line.strip() for line in source_block.split("\n") if line.strip()]
    if not lines:
        return False, 0.0, sorted(_numbers(text))

    best_sim = 0.0
    best_invented: list[str] | None = None
    for line in lines:
        sim = similarity(text, line)
        invented = [n for n in _numbers(text) if not _number_supported(n, _numbers(line))]
        if best_invented is None:
            best_sim, best_invented = sim, invented
            continue
        if (not invented and best_invented) or (bool(invented) == bool(best_invented) and sim > best_sim):
            best_sim, best_invented = sim, invented

    invented_list = sorted(best_invented or [])
    ok = not invented_list and best_sim >= threshold
    return ok, round(best_sim, 3), invented_list


def closest_line(text: str, source_block: str) -> str:
    lines = [line.strip() for line in source_block.split("\n") if line.strip()]
    if not lines:
        return ""
    return max(lines, key=lambda line: SequenceMatcher(None, text, line).ratio())