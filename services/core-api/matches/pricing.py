"""Clip render options and their credit prices. One table, so pricing is easy to change (spec §5.7: tiers TBD)."""

import base64
import hashlib
import json
import re
import unicodedata

from django.conf import settings
from rest_framework.exceptions import ValidationError

from accounts.entitlements import PLANS, plan_of

# quality -> (width, height, extra credits)
QUALITY = {"720p": (1280, 720, 0), "1080p": (1920, 1080, 1), "1440p": (2560, 1440, 3)}
UHD = "2160p"
FPS = {60: 0, 120: 4}  # fps -> extra credits
FORMATS = ("16:9", "4:3", "4:3-stretched", "9:16", "1:1")
HUD_LANGUAGES = ("en", "uz", "ru", "tr", "es", "pt", "de", "fr")
HUD_PALETTES = ("default", "mint", "sunset")
BRANDING_OPTIONS = ("intro_text", "outro_text", "logo_text")
_MAX_RAW_BRANDING_LENGTH = 128
_INVALID_TEXT_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
_MONOGRAM = re.compile(r"[A-Za-z0-9]{1,4}")
_LOGO_MARK = re.compile(r"[0-9A-F]{6}:([A-Za-z0-9+/]{384})")
SLOWMO_COST = 1
VICTIM_POV_COST = 2  # every kill is recorded a second time, from the victim's eyes
PRIORITY = {"fast": (2, 3), "standard": (1, 0), "economy": (0, 0)}  # name -> (queue rank, extra credits)
BASE_COST = {"moment": 2, "round": 3, "montage": 4}
DEFAULTS = {"quality": "1080p", "fps": 60, "format": "16:9", "hud": True, "xray": False, "slowmo": False,
            "priority": "standard", "template": "classic", "broadcast_hud": False, "beat": False, "shake": False, "freeze": False,
            "victim_pov": False}
# Clip.credit_cost is a PositiveSmallIntegerField. Leave room for other options.
MAX_UHD_SURCHARGE = 32767 - max(BASE_COST.values()) - max(FPS.values()) - SLOWMO_COST - VICTIM_POV_COST - max(
    charge for _, charge in PRIORITY.values()
)


def uhd_surcharge(user) -> int | None:
    plans = settings.RENDER_UHD_PLANS
    if not set(plans).issubset(PLANS) or plan_of(user) not in plans:
        return None
    value = settings.RENDER_UHD_SURCHARGE
    if isinstance(value, str) and len(value) <= 5 and value.isascii() and value.isdecimal():
        value = int(value)
    return value if type(value) is int and 0 <= value <= MAX_UHD_SURCHARGE else None


def normalize_logo_mark(value) -> str:
    if value == "":
        return ""
    if not isinstance(value, str) or len(value) != 391:
        raise ValidationError({"options": "logo_mark must contain a color and a 48×48 one-bit mask."})
    match = _LOGO_MARK.fullmatch(value)
    # 384 Base64 symbols represent exactly 288 bytes. There are no pad bits.
    if not match or not any(base64.b64decode(match[1], validate=True)):
        raise ValidationError({"options": "logo_mark must contain a color and a non-empty 48×48 one-bit mask."})
    return value


def normalize_branding(field: str, value) -> str:
    if not isinstance(value, str):
        raise ValidationError({"options": f"{field} must be plain text on one line."})
    if len(value) > _MAX_RAW_BRANDING_LENGTH:
        raise ValidationError({"options": f"{field} must contain at most 128 characters before normalization."})
    if any(unicodedata.category(char) in _INVALID_TEXT_CATEGORIES for char in value):
        raise ValidationError({"options": f"{field} must be plain text on one line."})
    value = unicodedata.normalize("NFC", value).strip()
    if not value:
        return ""
    if field == "logo_text":
        if not _MONOGRAM.fullmatch(value):
            raise ValidationError({"options": "logo_text must contain 1–4 ASCII letters or digits."})
        return value.upper()
    if len(value) > 32:
        raise ValidationError({"options": f"{field} must contain at most 32 characters."})
    return value


def normalize(raw) -> dict:
    """Validated options with defaults filled in; unknown keys are rejected."""
    raw = {} if raw is None else raw
    if not isinstance(raw, dict):
        raise ValidationError({"options": "Must be an object."})
    unknown = set(raw) - set(DEFAULTS) - {"uhd_surcharge", "hud_lang", "hud_palette", "logo_mark", *BRANDING_OPTIONS}
    if unknown:
        raise ValidationError({"options": f"Unknown option(s): {', '.join(sorted(unknown))}."})
    o = {**DEFAULTS, **raw}
    if o["template"] not in ("classic", "pulse", "cinema", "hype", "square"):
        raise ValidationError({"options": "Unknown montage template."})
    if not isinstance(o["quality"], str) or o["quality"] not in (*QUALITY, UHD):
        raise ValidationError({"options": f"quality must be one of {', '.join((*QUALITY, UHD))}."})
    if o["quality"] == UHD:
        surcharge = raw.get("uhd_surcharge")
        if type(surcharge) is not int or not 0 <= surcharge <= MAX_UHD_SURCHARGE:
            raise ValidationError({"code": "uhd_price_changed", "detail": "Confirm the current 4K surcharge."})
    elif "uhd_surcharge" in raw:
        raise ValidationError({"options": "The 4K surcharge only applies to 2160p exports."})
    if type(o["fps"]) is not int or o["fps"] not in FPS:
        raise ValidationError({"options": f"fps must be one of {', '.join(map(str, FPS))}."})
    if o["format"] not in FORMATS:
        raise ValidationError({"options": f"format must be one of {', '.join(FORMATS)}."})
    if not isinstance(o["priority"], str) or o["priority"] not in PRIORITY:
        raise ValidationError({"options": f"priority must be one of {', '.join(PRIORITY)}."})
    for flag in ("hud", "xray", "slowmo", "victim_pov", "broadcast_hud", "beat", "shake", "freeze"):
        if not isinstance(o[flag], bool):
            raise ValidationError({"options": f"{flag} must be true or false."})
    if o["template"] == "hype":
        o["format"] = "9:16"
        if "beat" not in raw:
            o["beat"] = True
    elif o["template"] == "square":
        o["format"] = "1:1"
    if o["broadcast_hud"]:
        o["hud"] = False
        if o.get("hud_lang", "en") not in HUD_LANGUAGES:
            raise ValidationError({"options": f"hud_lang must be one of {', '.join(HUD_LANGUAGES)}."})
        if o.get("hud_palette", "default") not in HUD_PALETTES:
            raise ValidationError({"options": f"hud_palette must be one of {', '.join(HUD_PALETTES)}."})
    # Omit defaults from options, including the signed quote and historical clip key.
    if not o["broadcast_hud"] or o.get("hud_lang") == "en":
        o.pop("hud_lang", None)
    if not o["broadcast_hud"] or o.get("hud_palette") == "default":
        o.pop("hud_palette", None)
    for field in BRANDING_OPTIONS:
        text = normalize_branding(field, o.pop(field, ""))
        if text:
            o[field] = text
    logo = normalize_logo_mark(o.pop("logo_mark", ""))
    if logo:
        if "logo_text" in o:
            raise ValidationError({"options": "Choose either logo_mark or logo_text."})
        o["logo_mark"] = logo
    return o


def cost(kind: str, o: dict) -> int:
    surcharge = o["uhd_surcharge"] if o["quality"] == UHD else QUALITY[o["quality"]][2]
    return (BASE_COST[kind] + surcharge + FPS[o["fps"]] + (SLOWMO_COST if o["slowmo"] else 0)
            + (VICTIM_POV_COST if o["victim_pov"] else 0)
            + PRIORITY[o["priority"]][1])


def rank(o: dict) -> int:
    return PRIORITY[o["priority"]][0]


def key(o: dict) -> str:
    if "uhd_surcharge" in o:
        o = {k: v for k, v in o.items() if k != "uhd_surcharge"}
    # Keep the keys of existing classic exports to avoid charging twice on upgrade.
    if o.get("template", "classic") == "classic" and not any(o.get(k) for k in ("broadcast_hud", "beat", "shake", "freeze")):
        o = {k: v for k, v in o.items() if k not in ("template", "broadcast_hud", "beat", "shake", "freeze")}
    o = {k: v for k, v in o.items() if not (k == "victim_pov" and not v)}  # clips made before the option existed keep their key
    return hashlib.sha1(json.dumps(o, sort_keys=True).encode()).hexdigest()[:16]
