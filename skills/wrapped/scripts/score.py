"""The video's music: an original loop synthesised in Python. Stdlib only (wave, math, random).

A four-bar chord loop on a soft pad, a bass line, an eighth-note arpeggio and a soft kick on every beat.
The seed picks the key, the chord loop, the arpeggio pattern and small differences in how hard each note
is played, so the same seed always gives the same bytes. The length is exact to the sample.
"""
from __future__ import annotations

import array
import io
import math
import random
import sys
import wave

MAJOR = [0, 2, 4, 5, 7, 9, 11]
# chord loops as scale degrees (0 = the key's own chord), one chord per bar
LOOPS = [[0, 5, 3, 4], [0, 4, 5, 3], [5, 3, 0, 4], [0, 3, 5, 4], [3, 0, 4, 5], [0, 2, 3, 4]]
# arpeggio orders over four chord tones (0-2 = the triad, 3 = the root an octave up), eight per bar
ARPS = [[0, 1, 2, 3, 2, 1, 0, 1], [0, 2, 1, 3, 0, 2, 1, 2], [0, 1, 2, 1, 3, 2, 1, 2], [2, 1, 0, 1, 3, 1, 2, 0]]
TAU = 2 * math.pi


def _semitone(degree: int) -> int:
    return 12 * (degree // 7) + MAJOR[degree % 7]


def _chord(degree: int) -> list[int]:
    """The triad on a scale degree, as semitones above the key note."""
    return [_semitone(degree), _semitone(degree + 2), _semitone(degree + 4)]


def _hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _add_tone(buf, rate: int, start: float, length: float, hz: float, amp: float, decay: float | None,
              attack: float, release: float, partials=((1, 1.0),)) -> None:
    """Mix one note into buf. decay=None holds the note at full level; otherwise it fades with that time constant."""
    n0 = int(round(start * rate))
    n = min(int(round(length * rate)), len(buf) - n0)
    if n <= 0:
        return
    att, rel = max(1, int(attack * rate)), max(1, int(release * rate))
    step = TAU * hz / rate
    sin, exp = math.sin, math.exp
    k = -1.0 / (decay * rate) if decay else 0.0
    for i in range(n):
        env = amp * (exp(k * i) if decay else 1.0)
        if i < att:
            env *= i / att
        if i > n - rel:
            env *= (n - i) / rel
        ph = step * i
        s = 0.0
        for mult, weight in partials:
            s += weight * sin(ph * mult)
        buf[n0 + i] += env * s


def _add_kick(buf, rate: int, start: float, amp: float) -> None:
    n0 = int(round(start * rate))
    n = min(int(0.16 * rate), len(buf) - n0)
    ph = 0.0
    for i in range(max(0, n)):
        t = i / rate
        ph += TAU * (48 + 70 * math.exp(-t / 0.025)) / rate
        buf[n0 + i] += amp * math.exp(-t / 0.055) * math.sin(ph)


def _wav(pcm: array.array, rate: int) -> bytes:
    if sys.byteorder == "big":
        pcm.byteswap()
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return out.getvalue()


def silence(seconds: float, rate: int = 32000) -> bytes:
    """A silent WAV of exactly this length, for a video with music switched off."""
    return _wav(array.array("h", bytes(2 * round(seconds * rate))), rate)


def render(seconds: float, bpm: float, seed: int, rate: int = 32000) -> bytes:
    """A mono 16-bit WAV of exactly round(seconds * rate) samples, with a beat every 60/bpm seconds from 0."""
    rng = random.Random(seed)
    total = round(seconds * rate)
    buf = array.array("d", bytes(8 * total))
    key = 48 + rng.randrange(12)                # the key note, between C3 and B3
    loop = rng.choice(LOOPS)
    arp = rng.choice(ARPS)
    walk = rng.random() < 0.5                   # bass: root only, or root and fifth
    beat = 60.0 / bpm
    bar = 4 * beat
    soft = ((1, 1.0), (2, 0.18))
    pluck = ((1, 1.0), (2, 0.3), (3, 0.08))

    n_bars = math.ceil(seconds / bar) if seconds > 0 else 0
    for b in range(n_bars):
        chord = _chord(loop[b % len(loop)])
        t0 = b * bar
        for semis in chord:                    # pad: held for the bar, soft in and out
            _add_tone(buf, rate, t0, bar + 0.05, _hz(key + 12 + semis), 0.045, None, 0.12, 0.2, soft)
        root = key - 12 + chord[0]
        for q in range(4):                     # bass: one note a beat
            semis = 7 if walk and q % 2 else 0
            _add_tone(buf, rate, t0 + q * beat, beat * 0.92, _hz(root + semis), 0.2 * rng.uniform(0.85, 1.0),
                      beat * 0.8, 0.008, 0.04, ((1, 1.0), (3, 0.12)))
        tones = chord + [chord[0] + 12]
        for e in range(8):                     # arpeggio: eighth notes, an octave above the pad
            _add_tone(buf, rate, t0 + e * beat / 2, min(0.45, beat), _hz(key + 24 + tones[arp[e]]),
                      0.07 * rng.uniform(0.7, 1.0), 0.16, 0.004, 0.03, pluck)
        for q in range(4):                     # kick: soft, on every beat
            _add_kick(buf, rate, t0 + q * beat, 0.32 if q % 2 == 0 else 0.24)

    fade_in = min(total, int(0.01 * rate))
    fade_out = min(total, int(min(1.5, seconds / 4) * rate))
    for i in range(fade_in):
        buf[i] *= i / fade_in
    for i in range(fade_out):
        buf[total - 1 - i] *= i / fade_out
    peak = max((abs(x) for x in buf), default=0.0)
    gain = 0.85 * 32767 / peak if peak else 0.0
    return _wav(array.array("h", (int(round(x * gain)) for x in buf)), rate)
