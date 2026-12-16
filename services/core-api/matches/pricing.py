"""Clip render options and their credit prices. One table, so pricing is easy to change (spec §5.7: tiers TBD)."""

import hashlib
import json

from rest_framework.exceptions import ValidationError

# quality -> (width, height, extra credits)
QUALITY = {"720p": (1280, 720, 0), "1080p": (1920, 1080, 1), "1440p": (2560, 1440, 3)}
FPS = {60: 0, 120: 4}  # fps -> extra credits
FORMATS = ("16:9", "4:3", "9:16")  # 4:3 = played in 4:3, stretched to 16:9; 9:16 = vertical for Reels/TikTok, gameplay over a blurred copy of itself
SLOWMO_COST = 1
VICTIM_POV_COST = 2  # every kill is recorded a second time, from the victim's eyes
PRIORITY = {"fast": (2, 3), "standard": (1, 0), "economy": (0, 0)}  # name -> (queue rank, extra credits)
BASE_COST = {"moment": 2, "round": 3, "montage": 4}
DEFAULTS = {"quality": "1080p", "fps": 60, "format": "16:9", "hud": True, "xray": False, "slowmo": False,
            "priority": "standard", "victim_pov": False}


def normalize(raw) -> dict:
    """Validated options with defaults filled in; unknown keys are rejected."""
    raw = raw or {}
    if not isinstance(raw, dict):
        raise ValidationError({"options": "Must be an object."})
    unknown = set(raw) - set(DEFAULTS)
    if unknown:
        raise ValidationError({"options": f"Unknown option(s): {', '.join(sorted(unknown))}."})
    o = {**DEFAULTS, **raw}
    if o["quality"] not in QUALITY:
        raise ValidationError({"options": f"quality must be one of {', '.join(QUALITY)}."})
    if o["fps"] not in FPS:
        raise ValidationError({"options": f"fps must be one of {', '.join(map(str, FPS))}."})
    if o["format"] not in FORMATS:
        raise ValidationError({"options": f"format must be one of {', '.join(FORMATS)}."})
    if o["priority"] not in PRIORITY:
        raise ValidationError({"options": f"priority must be one of {', '.join(PRIORITY)}."})
    for flag in ("hud", "xray", "slowmo", "victim_pov"):
        if not isinstance(o[flag], bool):
            raise ValidationError({"options": f"{flag} must be true or false."})
    return o


def cost(kind: str, o: dict) -> int:
    return (BASE_COST[kind] + QUALITY[o["quality"]][2] + FPS[o["fps"]] + (SLOWMO_COST if o["slowmo"] else 0)
            + (VICTIM_POV_COST if o["victim_pov"] else 0)
            + PRIORITY[o["priority"]][1])


def rank(o: dict) -> int:
    return PRIORITY[o["priority"]][0]


def key(o: dict) -> str:
    o = {k: v for k, v in o.items() if not (k == "victim_pov" and not v)}  # clips made before the option existed keep their key
    return hashlib.sha1(json.dumps(o, sort_keys=True).encode()).hexdigest()[:16]
