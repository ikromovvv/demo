"""Original synthesized percussion for Hype exports."""

from array import array
from math import exp, pi, sin
from random import Random
import sys
import wave

SAMPLE_RATE = 24_000


def write_beat(path, duration: float, impacts: list[float]) -> None:
    count = round(duration * SAMPLE_RATE)
    track = array("f", [0.0]) * count
    rng = Random(293)

    def samples(length, voice):
        return [voice(i / SAMPLE_RATE) for i in range(round(length * SAMPLE_RATE))]

    def noise():
        return rng.uniform(-1, 1)

    kick = samples(.24, lambda t: sin(2 * pi * (52 * t + 2.4 * (1 - exp(-46 * t)))) * exp(-17 * t))
    snare = samples(.14, lambda t: (.68 * noise() + .32 * sin(2 * pi * 180 * t)) * exp(-29 * t))
    hat = samples(.06, lambda t: noise() * sin(2 * pi * 7500 * t) * exp(-79 * t))
    impact = samples(.26, lambda t: (.75 * sin(2 * pi * (48 * t + 1.8 * (1 - exp(-35 * t))))
                                     + .25 * noise()) * exp(-16 * t))

    def place(at, drum, gain):
        start = round(at * SAMPLE_RATE)
        for i, value in enumerate(drum[:max(0, count - start)]):
            track[start + i] += value * gain

    step_seconds = 60 / (152 * 4)
    for step in range(int(duration / step_seconds) + 1):
        at = step * step_seconds
        if step % 16 in (0, 6, 10):
            place(at, kick, .42)
        if step % 16 in (4, 12):
            place(at, snare, .30)
        if step % 2 == 0 or step % 16 in (11, 15):
            place(at, hat, .14 if step % 4 == 0 else .08)
    for at in impacts:
        place(at, impact, .46)

    fade = SAMPLE_RATE // 15
    pcm = array("h", (round(32767 * max(-1, min(1, value * min(1, (count - i) / fade))))
                      for i, value in enumerate(track)))
    if sys.byteorder != "little":
        pcm.byteswap()
    with wave.open(str(path), "wb") as output:
        output.setparams((1, 2, SAMPLE_RATE, count, "NONE", "not compressed"))
        output.writeframes(pcm.tobytes())
