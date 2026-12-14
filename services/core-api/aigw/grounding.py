"""Checks run on every AI answer before it reaches the player (spec §5.5: evidence-grounded, never accuse).

- Numbers: every number the answer quotes must appear in the evidence it was given (or be that number as a percentage / rounded).
  Numbers that are not are returned so the UI can ask the player to double-check them; the answer is not hidden for this.
- Accusations: an answer that talks about cheating, hacks or aimbots is a model failure here (the findings are patterns in numbers,
  never proof of intent), so the caller discards it."""
from __future__ import annotations

import re

NUM = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?![\w])")
# "two things to practise" written as "2 drills": a count of the answer's own items, not a claim about the data
COUNT_OF_ITEMS = re.compile(r"\b([12])\s+(?:\w+\s+)?(?:drills?|exercises?|things?|tips?|steps?|ideas?|mashq\w*|narsa\w*|maslahat\w*|qadam\w*)", re.I)
ACCUSATION = re.compile(r"\b(cheat\w*|hack(?:s|er|ers|ing|ed)?|aimbot\w*|wall-?hack\w*|smurf\w*|aldov\w*|aldam\w*|xaker\w*|chit\w*)\b", re.I)


def _val(s: str) -> float:
    return float(s.replace(",", "."))


def numbers(text: str) -> list[str]:
    return NUM.findall(text)


def _known(evidence: str) -> set[float]:
    out: set[float] = set()
    for s in numbers(evidence):
        v = _val(s)
        out.add(v)
        out.add(round(v, 1))
        out.add(round(v))
        out.add(round(v * 100))  # 0.62 quoted as 62%
        if v >= 1:
            out.add(round(v / 100, 2))
    return out


def check(answer: str, evidence: str) -> dict:
    """{"ungrounded": [numbers not in the evidence, in order, unique], "accusation": bool}"""
    known = _known(evidence)
    counted = {m.group(1) for m in COUNT_OF_ITEMS.finditer(answer)}
    bad: list[str] = []
    for s in numbers(answer):
        v = _val(s)
        if v in known or round(v, 1) in known or (s in counted):
            continue
        if s not in bad:
            bad.append(s)
    return {"ungrounded": bad, "accusation": bool(ACCUSATION.search(answer))}
