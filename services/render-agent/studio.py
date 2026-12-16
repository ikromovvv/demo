"""Timeline and raster artwork for the render agent's montage and broadcast options."""

from __future__ import annotations

from bisect import bisect_right
from itertools import pairwise
from pathlib import Path

TEMPLATES = ("classic", "pulse", "cinema", "hype", "square")
FAST_TEMPLATES = ("pulse", "hype")
SLOW_SCALE = 0.5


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
    def __init__(self, size: tuple[int, int], vertical: bool, social: bool = False):
        from PIL import Image, ImageDraw, ImageFont

        self.Image = Image
        self.ImageDraw = ImageDraw
        self.size = size
        self.unit = min(size) / 720
        self.square = size[0] == size[1]
        self.top = int(size[1] * (0.11 if social else 0.075 if vertical else 0.045))
        self.width = int(size[0] * (0.76 if social else 0.72 if self.square else 0.86 if vertical else 0.49))
        self.left = int(size[0] * .05) if social else (size[0] - self.width) / 2
        self.small = self.font(ImageFont, 14)
        self.bold = self.font(ImageFont, 19)
        self.score = self.font(ImageFont, 26)

    def font(self, fonts, size: int):
        pixels = max(1, round(size * self.unit))
        for name in ("segoeuib.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"):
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
        team_1, team_2 = "#ffc667", "#64ddff"
        panel, border = (11, 18, 31, 244), (92, 116, 149, 180)

        def text(x, y, value, font, color=ink, anchor="mm"):
            draw.text((x, top + y * u), value, fill=color, font=font, anchor=anchor)

        draw.rounded_rectangle((left, top, left + width, top + 67 * u), radius=10 * u, fill=panel, outline=border, width=max(1, round(u)))
        draw.line((left + 14 * u, top + 3 * u, left + width * .32, top + 3 * u), fill=team_1, width=max(1, round(3 * u)))
        draw.line((left + width * .68, top + 3 * u, left + width - 14 * u, top + 3 * u), fill=team_2, width=max(1, round(3 * u)))
        score = state["score"] if state else None
        for index, (pos, color) in enumerate(((.21, team_1), (.79, team_2))):
            text(left + width * pos, 21, f"TEAM {index + 1}", self.small, color)
            text(left + width * pos, 47, str(score[index]) if score is not None else "–", self.score)
        text(left + width * .5, 22, f'ROUND {state["round"]}' if state else "ROUND –", self.small, muted)
        clock = f"{elapsed // 60}:{elapsed % 60:02d}" if elapsed is not None else "–:––"
        text(left + width * .5, 47, clock, self.score)

        draw.rounded_rectangle((left, top + 76 * u, left + width, top + 113 * u), radius=9 * u, fill=panel, outline=border, width=max(1, round(u)))
        player = "".join(char for char in player[:96] if char.isprintable()).strip() or "–"
        limit = width * .53
        if draw.textlength(player, font=self.bold) > limit:
            while draw.textlength(player + "…", font=self.bold) > limit and player:
                player = player[:-1]
            player += "…"
        text(left + 13 * u, 94, player, self.bold, anchor="lm")
        kda = " / ".join(str(state.get(stat, "–")) if state else "–" for stat in ("k", "d", "a"))
        text(left + width - 13 * u, 94, f"K/D/A   {kda}", self.small, anchor="rm")
        if impact and state and "k" in state:
            badge_top = (self.size[1] * .81) if self.square else (top + 122 * u)
            draw.rounded_rectangle((left, badge_top, left + 136 * u, badge_top + 31 * u), radius=7 * u, fill=team_1)
            draw.text((left + 68 * u, badge_top + 15 * u), f'KILLS  {state["k"]}', fill="#161b29",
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
        names = []
        for index, (start, end) in enumerate(pairwise(boundaries)):
            name = f"hud-{index:04d}.png"
            state_frame = change_frames[bisect_right(change_frames, start) - 1]
            self.save(directory / name, player, *changes[state_frame], any(a <= start < b for a, b in cues))
            names.append(name)
            lines += [f"file {name}", f"option framerate {fps}", f"duration {(end - start) / fps:.9f}"]
        lines += [f"file {names[-1]}", f"option framerate {fps}"]
        result = directory / "hud.ffconcat"
        result.write_text("\n".join(lines) + "\n", encoding="ascii")
        return result
