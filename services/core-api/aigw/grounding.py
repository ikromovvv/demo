"""Checks run on every AI answer before it reaches the player (spec §5.5: evidence-grounded, never accuse).

- Numbers: every number the answer quotes must match evidence in the same unit, with rounding of evidence allowed.
  Only explicit percentages and ratios support unit conversion.
  Numbers that are not are returned so the UI can ask the player to double-check them; the answer is not hidden for this.
- Accusations: an answer that talks about cheating, hacks or aimbots is a model failure here (the findings are patterns in numbers,
  never proof of intent), so the caller discards it."""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

PERCENT_WORD = (
    r"(?:percent|foiz(?:ning|dan|lik|ga|ni|da|i)?|процент(?:а|ов|е|ам|ами|ах|ы)?"
    r"|por\s+ciento|por\s+cento|prozent(?:e|en)?|pour\s+cent)\b"
)
PERCENT_MARKS = "%％٪"
PERCENT_MARK = rf"[{PERCENT_MARKS}]"
# Only recognize known attached units and ordinals, leaving names such as CS2 and MP9 alone.
NUMBER_SUFFIX = (
    rf"(?:{PERCENT_WORD}|"
    r"(?:ta(?:sidan|sini|siga|gacha|ning|dan|lab|si|ni|ga|da)?"
    r"|marta(?:gacha|dan|ga)?|inchi|nchi|chi|st|nd|rd|th|er|re|e|[i]?ème|º|ª|ᵉʳ?|ʳᵉ)\b)"
)
# Consume malformed decimals and scientific notation as a whole so a known prefix cannot ground them.
NUM = re.compile(
    rf"(?<![\w.])(?P<number>[+−-]?(?:\d+(?:[.,]+\d+)*|[.,]\d+)(?:[eE][+−-]?\d+)?)"
    rf"(?:(?![\w]|[.,]+\d)|(?={NUMBER_SUFFIX}))", re.I,
)
DECIMAL = re.compile(r"[+−-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)")
PERCENT_SUFFIX = re.compile(rf"\s*(?:{PERCENT_MARK}|{PERCENT_WORD})", re.I)
PERCENT_PREFIX = re.compile(rf"(?:{PERCENT_MARK}\s*|\by[üu]zde\s+)$", re.I)
NUMBER_BEFORE_MARK = re.compile(r"\d\s*$")
ATTACHED_NUMBER = re.compile(r"[+−-]?(?:\d|[.,]\d)")
MEASURE = re.compile(
    r'(?<![\w])(?:[a-z_]+_)?(?P<kind>pct|percent|percentage|kast|foiz|ratio|share|nisbat|ulush)'
    r'(?:"\s*:\s*|\s*[:=]\s*|\s+(?:was\s+)?)$',
    re.I,
)
# The number of suggested drills is independent of demo stats. Exempt only that occurrence.
COUNT_OF_ITEMS = re.compile(
    r"(?<![\w.,+−-])([12])(?:ta)?\s+"
    r"(?:(?:simple|quick|short|oddiy|qisqa|простых|коротких|kısa|basit|breves|curtos|kurze|courts?)\s+)?"
    r"(?:drills?|exercises?|mashq(?:ni|dan|lar(?:ni)?|ning)?|упражнени(?:е|я)|"
    r"antrenman|egzersiz|alıştırma|ejercicios?|exercícios?|übungen?|exercices?)\b"
    r"|(?<![\w])(?:try|practise|practice)\s+([12])\s+(?:things?|tips?|steps?|ideas?)\b",
    re.I,
)
ACCUSATION = re.compile(
    r"\b(?:cheat(?![- ]sheet\b)(?:s|ers?|ing|ed|est|et|en|eurs?|euses?)?|gecheatet|gehackt"
    r"|(?:wall[- ]?)?hack(?:s|ers?|ing|ed)?|aimbot(?:s|ting|ted|ters?)?|smurf(?:s|ing|ed)?"
    r"|aldov\w*|aldam\w*|xaker\w*|chit(?:er|chi)?(?:lar(?:dan|ni|ning)?|dan|ni|ga|ning|siz|san|man|miz)?"
    r"|чит(?:ы|ов|ами|ах|ом|а|е|ер(?:ы|ов|ом|а|е)?|ерил[аи]?|ерит|еришь|ерство)?"
    r"|аимбот(?:ы|ов|ом|а)?|аим-бот(?:ы|ов|ом|а)?|воллхак(?:и|ов|ом|а)?"
    r"|hile(?:ci(?:ler|sin)?|li|leri)?|hile\s+(?:yap\w*|kullan\w*)"
    r"|trampos[oa]s?|(?:hac(?:es|e|en|er|iendo)|hiciste|us(?:as|a|an|ar|aste))\s+trampas?"
    r"|trapaceir[oa]s?|trapace(?:ia|ou|ando|ar|iam)|(?:usa|usou|usando|usar)\s+(?:trapaças?|cheats?)"
    r"|schummel(?:t|st|n|te)?|geschummelt|betrüg(?:er(?:in|innen)?|t|st|en)|betrogen"
    r"|trich(?:e(?:r|s|z|nt|urs?|uses?)?|ais|ait|ant|é|ée)"
    r")\b",
    re.I,
)


def _val(s: str) -> Decimal | None:
    if len(s) > 24 or not DECIMAL.fullmatch(s):
        return None
    return Decimal(s.replace(",", ".").replace("−", "-"))


def numbers(text: str) -> list[str]:
    return [m.group("number") for m in NUM.finditer(text)]


def _unit(text: str, match: re.Match) -> str:
    suffix = PERCENT_SUFFIX.match(text, match.end())
    # A marker separated from this number but attached to the next belongs to the next.
    if suffix and not (
        suffix.group()[0].isspace()
        and suffix.group()[-1] in PERCENT_MARKS
        and ATTACHED_NUMBER.match(text, suffix.end())
    ):
        return "percent"
    before = text[max(0, match.start() - 80):match.start()]
    prefix = PERCENT_PREFIX.search(before)
    if prefix:
        if prefix.group()[0] not in PERCENT_MARKS:
            return "percent"
        left = before[:prefix.start()]
        # An attached suffix always wins. When both sides are spaced, the preceding
        # number owns the marker. Otherwise treat the marker as a Turkish prefix.
        if not (left[-1:].isdigit() or (
            prefix.group()[-1].isspace() and NUMBER_BEFORE_MARK.search(left)
        )):
            return "percent"
    # Labels next to the number can identify the unit even without a % sign, including JSON keys.
    label = MEASURE.search(before)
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
    counted = {match.span(match.lastindex) for match in COUNT_OF_ITEMS.finditer(answer)}
    bad: dict[str, None] = {}
    for match in NUM.finditer(answer):
        s = match["number"]
        unit = _unit(answer, match)
        if (unit == "number" and match.span("number") in counted) or _val(s) in known[unit]:
            continue
        bad[s] = None
    return {"ungrounded": list(bad), "accusation": bool(ACCUSATION.search(unicodedata.normalize("NFC", answer)))}
