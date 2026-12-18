"""Timeline and raster artwork for the render agent's montage and broadcast options."""

from __future__ import annotations

from base64 import b64decode
from bisect import bisect_right
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
import re
import sys
from unicodedata import category, normalize

TEMPLATES = ("classic", "pulse", "cinema", "hype", "square")
FAST_TEMPLATES = ("pulse", "hype")
SLOW_SCALE = 0.5
HUD_LABELS = {
    "en": ("TEAM", "ROUND", "KILLS"),
    "uz": ("JAMOA", "RAUND", "KILL"),
    "ru": ("КОМАНДА", "РАУНД", "УБИЙСТВА"),
    "tr": ("TAKIM", "TUR", "ÖLDÜRME"),
    "es": ("EQUIPO", "RONDA", "BAJAS"),
    "pt": ("EQUIPE", "RODADA", "ABATES"),
    "de": ("TEAM", "RUNDE", "ABSCHÜSSE"),
    "fr": ("ÉQUIPE", "MANCHE", "ÉLIMINATIONS"),
}
HUD_PALETTES = {
    "default": ("#ffc667", "#64ddff"),
    "mint": ("#4de3b1", "#f9a8d4"),
    "sunset": ("#7dd3fc", "#ff9966"),
}
HUD_FONTS = ("segoeuib.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf")
LOCALIZED_HUD_FONTS = (*HUD_FONTS, "/System/Library/Fonts/Supplemental/Arial Bold.ttf")


def supports_hud_labels(font) -> bool:
    missing = font.getmask("\U0010ffff")
    characters = set("".join(label for labels in HUD_LABELS.values() for label in labels) + "0123456789–:/")
    for char in characters:
        mask = font.getmask(char)
        if not mask.getbbox() or (mask.size == missing.size and bytes(mask) == bytes(missing)):
            return False
    return True


@lru_cache(maxsize=1)
def localized_hud_font() -> str | None:
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    for name in LOCALIZED_HUD_FONTS:
        try:
            font = ImageFont.truetype(name, 19)
        except OSError:
            continue
        if supports_hud_labels(font):
            return name
    return None


def supports_localized_hud() -> bool:
    return localized_hud_font() is not None


BRANDING_TEXT_FIELDS = ("intro_text", "outro_text", "logo_text")
BRANDING_FIELDS = (*BRANDING_TEXT_FIELDS, "logo_mark")
LOGO_MARK_SIDE = 48
LOGO_MARK_PATTERN = re.compile(r"([0-9A-F]{6}):([A-Za-z0-9+/]{384})")
BRANDING_FONTS = (*LOCALIZED_HUD_FONTS, "seguisym.ttf", "msyh.ttc", "YuGothB.ttc")


def branding_font(text: str, size: int):
    from PIL import ImageFont

    for path in (*BRANDING_FONTS, None):
        try:
            font = ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)
        except OSError:
            continue
        missing = font.getmask("\U0010ffff", mode="L")
        signature = missing.size, bytes(missing)
        for char in set(text):
            if char.isspace():
                continue
            mask = font.getmask(char, mode="L")
            if not mask.getbbox() or (mask.size, bytes(mask)) == signature:
                break
        else:
            return font
    raise ValueError("The render agent has no font covering all branding characters.")


def normalize_branding(options: dict) -> dict[str, str]:
    """Validate optional branding before preparing any capture."""
    result = {}
    for key in BRANDING_TEXT_FIELDS:
        if key not in options:
            continue
        value = options[key]
        if not isinstance(value, str) or len(value) > 128 or any(category(char) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for char in value):
            raise ValueError(f"invalid {key}")
        value = normalize("NFC", value).strip()
        if not value:
            continue
        if key == "logo_text":
            if not re.fullmatch(r"[A-Za-z0-9]{1,4}", value):
                raise ValueError("invalid logo_text")
            value = value.upper()
        elif len(value) > 32:
            raise ValueError(f"invalid {key}")
        result[key] = value
    logo = options.get("logo_mark", "")
    if logo != "":
        decode_logo_mark(logo)
        if "logo_text" in result:
            raise ValueError("logo_text and logo_mark cannot be combined")
        # Confirm that image composition is available before starting capture.
        from PIL import Image
        if not callable(Image.frombytes):
            raise ImportError("Pillow image support is unavailable")
    for value in result.values():
        branding_font(value, 24)
    if logo:
        result["logo_mark"] = logo
    return result


def decode_logo_mark(value: object) -> tuple[str, bytes]:
    """Parse a fixed-size, unpadded 48 × 48 mask in row order, high bit first."""
    if not isinstance(value, str) or len(value) != 391:
        raise ValueError("invalid logo_mark")
    match = LOGO_MARK_PATTERN.fullmatch(value)
    if not match:
        raise ValueError("invalid logo_mark")
    color, encoded = match.groups()
    mask = b64decode(encoded, validate=True)
    if not any(mask):
        raise ValueError("invalid logo_mark")
    return "#" + color, mask


def logo_mark_tile(path: Path, value: str, size: tuple[int, int]) -> tuple[int, int]:
    """Build a small RGBA overlay solely from the validated bits and color."""
    from PIL import Image, ImageDraw

    color, bits = decode_logo_mark(value)
    width, height = size
    unit = min(size) / 720
    icon_side = max(1, round(LOGO_MARK_SIDE * unit))
    padding = max(1, round(7 * unit))
    side = icon_side + 2 * padding
    image = Image.new("RGBA", (side, side))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, side - 1, side - 1), radius=round(11 * unit),
                           fill=(12, 20, 34, 244), outline=(92, 116, 149, 230), width=max(1, round(unit)))
    mask = Image.frombytes("1", (LOGO_MARK_SIDE, LOGO_MARK_SIDE), bits)
    mask = mask.resize((icon_side, icon_side), Image.Resampling.NEAREST)
    image.paste(color, (padding, padding, padding + icon_side, padding + icon_side), mask)
    image.save(path)
    return width - round(width * .11) - side, round(height * .76)


def branding_tile(path: Path, text: str, size: tuple[int, int], *, logo: bool = False) -> tuple[int, int]:
    """Rasterize a small tile in the output canvas and return its position."""
    from PIL import Image, ImageDraw

    width, height = size
    unit = min(size) / 720
    padding = round((14 if logo else 28) * unit)
    max_width = round(width * (.25 if logo else .84))
    font_size = round((21 if logo else 41) * unit)
    font = branding_font(text, font_size)
    while True:
        left, top, right, bottom = font.getbbox(text)
        if right - left + padding * 2 <= max_width or font_size <= 8:
            break
        font_size -= 1
        font = font.font_variant(size=font_size)
    tile_width = min(max_width, max(round((58 if logo else 240) * unit), right - left + 2 * padding))
    tile_height = max(round((42 if logo else 105) * unit), bottom - top + 2 * padding)
    image = Image.new("RGBA", (tile_width, tile_height))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, tile_width - 1, tile_height - 1), radius=round(14 * unit),
                           fill=(12, 20, 34, 244), outline=(92, 116, 149, 230), width=max(1, round(unit)))
    if not logo:
        rule = round(28 * unit)
        mid = tile_width // 2
        draw.line((mid - rule, round(13 * unit), mid + rule, round(13 * unit)),
                  fill="#64ddff", width=max(1, round(2 * unit)))
    draw.text(((tile_width - (right - left)) // 2 - left, (tile_height - (bottom - top)) // 2 - top),
              text, font=font, fill="#f4f6f8")
    image.save(path)
    if logo:
        return round(width * .06), round(height * .74)
    return (width - tile_width) // 2, round(height * .65) - tile_height // 2


def trim_fast_segments(segments: list[list[int]], kills: list[int], rate: int, template: str) -> list[list[int]]:
    lead, trail = (1.07, .78) if template == "hype" else (1.65, 1.1)
    cuts = []
    for start, end in segments:
        windows = [(max(start, k - round(lead * rate)), min(end, k + round(trail * rate)))
                   for k in kills if start <= k < end]
        cuts.extend([list(window) for window in merge_windows(windows)] or [[start, end]])
    return cuts


def merge_windows(windows: list[tuple[float, float]]) -> list[tuple[float, float]]:
    merged = []
    for start, end in sorted(windows):
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            previous, last_end = merged[-1]
            merged[-1] = (previous, max(last_end, end))
        else:
            merged.append((start, end))
    return merged


def slow_time(seconds: float, windows: list[tuple[float, float]]) -> float:
    slowed = sum(max(0, min(end, seconds) - start) for start, end in windows)
    return seconds + slowed * (1 / SLOW_SCALE - 1)


def hud_frames(snapshots: list[dict], start: int, duration: float, rate: int):
    """Yield source time, current stats and elapsed round seconds for HUD changes."""
    ticks = [snapshot["tick"] for snapshot in snapshots]
    end = start + duration * rate
    boundaries = [start, *(tick for tick in sorted(set(ticks)) if start < tick < end), end]
    for first, after in pairwise(boundaries):
        index = bisect_right(ticks, first) - 1
        state = snapshots[index] if index >= 0 else None
        if state is None:
            yield (first - start) / rate, None, None
            continue
        round_start = state["start_tick"]
        elapsed_ticks = max(0, first - round_start)
        yield (first - start) / rate, state, elapsed_ticks // rate
        next_second = round_start + (elapsed_ticks // rate + 1) * rate
        for tick in range(next_second, int(after) + 1, rate):
            if tick >= after:
                break
            yield (tick - start) / rate, state, (tick - round_start) // rate


class BroadcastHud:
    def __init__(self, size: tuple[int, int], vertical: bool, social: bool = False, *,
                 lang: str = "en", palette: str = "default"):
        from PIL import Image, ImageDraw, ImageFont

        self.Image = Image
        self.ImageDraw = ImageDraw
        self.size = size
        self.unit = min(size) / 720
        self.square = size[0] == size[1]
        self.top = int(size[1] * (0.11 if social else 0.075 if vertical else 0.045))
        self.width = int(size[0] * (0.76 if social else 0.72 if self.square else 0.86 if vertical else 0.49))
        self.left = int(size[0] * .05) if social else (size[0] - self.width) / 2
        self.team_label, self.round_label, self.kills_label = HUD_LABELS[lang]
        self.team_colors = HUD_PALETTES[palette]
        self.localized_font = localized_hud_font() if lang != "en" else None
        if lang != "en" and self.localized_font is None:
            raise OSError("No installed font covers the localized broadcast HUD labels")
        self.small = self.font(ImageFont, 14)
        self.bold = self.font(ImageFont, 19)
        self.score = self.font(ImageFont, 26)

    def font(self, fonts, size: int):
        pixels = max(1, round(size * self.unit))
        if self.localized_font:
            return fonts.truetype(self.localized_font, pixels)
        for name in HUD_FONTS:
            try:
                return fonts.truetype(name, pixels)
            except OSError:
                continue
        return fonts.load_default(size=pixels)

    def save(self, path: Path, player: str, state: dict | None, elapsed: int | None, impact: bool) -> None:
        image = self.Image.new("RGBA", self.size)
        draw = self.ImageDraw.Draw(image)
        u = self.unit
        left = self.left
        top = self.top
        width = self.width
        ink, muted = "#f4f6f8", "#a8b7c9"
        team_1, team_2 = self.team_colors
        panel, border = (11, 18, 31, 244), (92, 116, 149, 180)

        def text(x, y, value, font, color=ink, anchor="mm"):
            draw.text((x, top + y * u), value, fill=color, font=font, anchor=anchor)

        draw.rounded_rectangle((left, top, left + width, top + 67 * u), radius=10 * u, fill=panel, outline=border, width=max(1, round(u)))
        draw.line((left + 14 * u, top + 3 * u, left + width * .32, top + 3 * u), fill=team_1, width=max(1, round(3 * u)))
        draw.line((left + width * .68, top + 3 * u, left + width - 14 * u, top + 3 * u), fill=team_2, width=max(1, round(3 * u)))
        score = state["score"] if state else None
        for index, (pos, color) in enumerate(((.21, team_1), (.79, team_2))):
            text(left + width * pos, 21, f"{self.team_label} {index + 1}", self.small, color)
            text(left + width * pos, 47, str(score[index]) if score is not None else "–", self.score)
        round_number = state["round"] if state else "–"
        text(left + width * .5, 22, f"{self.round_label} {round_number}", self.small, muted)
        clock = f"{elapsed // 60}:{elapsed % 60:02d}" if elapsed is not None else "–:––"
        text(left + width * .5, 47, clock, self.score)

        draw.rounded_rectangle((left, top + 76 * u, left + width, top + 113 * u), radius=9 * u, fill=panel, outline=border, width=max(1, round(u)))
        player = "".join(char for char in player[:96] if char.isprintable()).strip() or "–"
        kda = " / ".join(str(state.get(stat, "–")) if state else "–" for stat in ("k", "d", "a"))
        kda_text = f"K/D/A   {kda}"
        limit = min(width * .53, width - 36 * u - draw.textlength(kda_text, font=self.small))
        if draw.textlength(player, font=self.bold) > limit:
            while draw.textlength(player + "…", font=self.bold) > limit and player:
                player = player[:-1]
            player += "…"
        text(left + 13 * u, 94, player, self.bold, anchor="lm")
        text(left + width - 13 * u, 94, kda_text, self.small, anchor="rm")
        if impact and state and "k" in state:
            badge_top = (self.size[1] * .81) if self.square else (top + 122 * u)
            badge_text = f'{self.kills_label}  {state["k"]}'
            badge_width = max(136 * u, draw.textlength(badge_text, font=self.small) + 24 * u)
            draw.rounded_rectangle((left, badge_top, left + badge_width, badge_top + 31 * u), radius=7 * u, fill=team_1)
            draw.text((left + badge_width / 2, badge_top + 15 * u), badge_text, fill="#161b29",
                      font=self.small, anchor="mm")
        image.save(path, compress_level=1)

    def timeline(self, directory: Path, frames, player: str, duration: float, fps: int, impacts: list[float]) -> Path:
        directory.mkdir()
        last = max(1, round(duration * fps))
        changes = {}
        for at, state, elapsed in frames:
            frame = round(at * fps)
            if frame < last:
                changes[frame] = (state, elapsed)
        if not changes:
            changes[0] = None, None
        cues = merge_windows([(round(at * fps), min(last, round((at + .46) * fps))) for at in impacts])
        boundaries = sorted({*changes, last, *(frame for cue in cues for frame in cue)})
        change_frames = list(changes)
        lines = ["ffconcat version 1.0"]
        files = []
        for index, (start, end) in enumerate(pairwise(boundaries)):
            name = f"hud-{index:04d}.png"
            path = directory / name
            state_frame = change_frames[bisect_right(change_frames, start) - 1]
            self.save(path, player, *changes[state_frame], any(a <= start < b for a, b in cues))
            if sys.platform == "win32":
                # FFmpeg can truncate a Windows playlist base path at # when resolving a relative image name.
                escaped_path = path.absolute().as_posix().replace("'", "'\\''")
                name = f"'file:{escaped_path}'"
            files.append(f"file {name}")
            lines += [files[-1], f"option framerate {fps}", f"duration {(end - start) / fps:.9f}"]
        lines += [files[-1], f"option framerate {fps}"]
        result = directory / "hud.ffconcat"
        result.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return result
