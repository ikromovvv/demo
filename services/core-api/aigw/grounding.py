"""Checks run on every AI answer before it reaches the player (spec §5.5: evidence-grounded, never accuse).

- Numbers: every number the answer quotes must match evidence in the same unit, with rounding of evidence allowed.
  Only explicit percentages and ratios support unit conversion.
  Numbers that are not are returned so the UI can ask the player to double-check them; the answer is not hidden for this.
- Accusations: an answer that talks about cheating, hacks or aimbots is a model failure here (the findings are patterns in numbers,
  never proof of intent), so the caller discards it."""
from __future__ import annotations

import re
from decimal import Decimal

PERCENT_WORD = r"(?:percent|foiz(?:ning|dan|lik|ga|ni|da|i)?)\b"
# Only recognize known attached units and ordinals, leaving names such as CS2 and MP9 alone.
NUMBER_SUFFIX = (
    rf"(?:{PERCENT_WORD}|"
    r"(?:ta(?:sidan|sini|siga|gacha|ning|dan|lab|si|ni|ga|da)?"
    r"|marta(?:gacha|dan|ga)?|inchi|nchi|chi|st|nd|rd|th)\b)"
)
# Consume malformed decimals and scientific notation as a whole so a known prefix cannot ground them.
NUM = re.compile(
    rf"(?<![\w.])(?P<number>[+−-]?(?:\d+(?:[.,]+\d+)*|[.,]\d+)(?:[eE][+−-]?\d+)?)"
    rf"(?:(?![\w]|[.,]+\d)|(?={NUMBER_SUFFIX}))", re.I,
)
DECIMAL = re.compile(r"[+−-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)")
PERCENT = re.compile(rf"\s*(?:%|{PERCENT_WORD})", re.I)
MEASURE = re.compile(
    r'(?<![\w])(?:[a-z_]+_)?(?P<kind>pct|percent|percentage|kast|foiz|ratio|share|nisbat|ulush)'
    r'(?:"\s*:\s*|\s*[:=]\s*|\s+(?:was\s+)?)$',
    re.I,
)
# The number of suggested drills is independent of demo stats. Exempt only that occurrence.
COUNT_OF_ITEMS = re.compile(
    r"(?<![\w.,+−-])([12])(?:ta)?\s+(?:(?:simple|quick|short|oddiy|qisqa)\s+)?"
    r"(?:drills?|exercises?|things?|tips?|steps?|ideas?|mashq\w*|narsa\w*|maslahat\w*|qadam\w*)\b",
    re.I,
)
ACCUSATION = re.compile(r"\b(cheat\w*|hack(?:s|er|ers|ing|ed)?|aimbot\w*|wall-?hack\w*|smurf\w*|aldov\w*|aldam\w*|xaker\w*|chit\w*)\b", re.I)


def _val(s: str) -> Decimal | None:
    if len(s) > 24 or not DECIMAL.fullmatch(s):
        return None
    return Decimal(s.replace(",", ".").replace("−", "-"))


def numbers(text: str) -> list[str]:
    return [m.group("number") for m in NUM.finditer(text)]


def _unit(text: str, match: re.Match) -> str:
    if PERCENT.match(text, match.end()):
        return "percent"
    # Labels next to the number can identify the unit even without a % sign, including JSON keys.
    label = MEASURE.search(text[max(0, match.start() - 80):match.start()])
    if label is None:
        return "number"
    if label["kind"].lower() in {"ratio", "share", "nisbat", "ulush"}:
        return "ratio"
    return "percent"


def _known(evidence: str) -> dict[str, set[Decimal]]:
    out: dict[str, set[Decimal]] = {"number": set(), "percent": set(), "ratio": set()}

    def add(unit: str, value: Decimal) -> None:
        places = (1, 2) if unit == "ratio" else (0, 1)
        out[unit].add(value)
        out[unit].update(round(value, n) for n in places)

    for match in NUM.finditer(evidence):
        value = _val(match["number"])
        if value is None:
            continue
        unit = _unit(evidence, match)
        add(unit, value)
        if unit == "ratio" and 0 <= value <= 1:
            add("percent", value * 100)
        elif unit == "percent" and 0 <= value <= 100:
            add("ratio", value / 100)
    return out


def check(answer: str, evidence: str) -> dict:
    """{"ungrounded": [numbers not in the evidence, in order, unique], "accusation": bool}"""
    known = _known(evidence)
    counted = {match.span(1) for match in COUNT_OF_ITEMS.finditer(answer)}
    bad: dict[str, None] = {}
    for match in NUM.finditer(answer):
        s = match["number"]
        if match.span("number") in counted or _val(s) in known[_unit(answer, match)]:
            continue
        bad[s] = None
    return {"ungrounded": list(bad), "accusation": bool(ACCUSATION.search(answer))}
