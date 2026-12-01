"""Randomize (1.11): a Sub 37 patch made on the spot, for the edit buffer.

Nigel, 1 December 2026: "a way to generate random patches on the fly, where I can click Randomize and the sub37
buffer comes up with a random patch". It goes to the edit buffer and nowhere else, so it stores nothing and
costs nothing to press again; Keep this one is what turns a good roll into a patch.

The hard part is not the dice. Most of a subtractive synth's parameter space is silence — the filter shut, no
amp decay, every oscillator at zero — so rolling all 164 parameters uniformly gives a dud nine times out of ten.
So this picks the sound in the order a person would: what kind of sound it is, then its oscillators, then its
filter and envelopes, then modulation. WILD says how far each of those may stray from something playable, and at
every setting the amp envelope and at least one oscillator stay audible. Nothing else is held back.
"""
from __future__ import annotations

import random

from .sub37 import CHOICES, PARAMS, Recipe

# How far a roll may stray. 1 nudges a playable patch; 5 takes anything in range.
WILD_MIN, WILD_MAX, WILD_DEFAULT = 1, 5, 3

# The kinds of sound it knows how to aim at. "any" picks one of the rest.
KINDS = ("any", "bass", "lead", "pad", "pluck", "drone", "fx")

FULL = 16383


def _rng(seed=None) -> random.Random:
    return random.Random(seed)


def _span(r: random.Random, low: float, high: float, wild: int, whole=(0.0, 1.0)) -> int:
    """A value in [low, high] of the full range, widened towards `whole` as wild goes up."""
    t = (max(WILD_MIN, min(WILD_MAX, wild)) - 1) / (WILD_MAX - 1)      # 0 at wild 1, 1 at wild 5
    lo = low + (whole[0] - low) * t
    hi = high + (whole[1] - high) * t
    return int(round(r.uniform(min(lo, hi), max(lo, hi)) * FULL))


def _pick(r: random.Random, name: str, *want: str):
    """One of a stepped parameter's own settings, by name, falling back to anything it has."""
    choices = CHOICES.get(name) or ()
    for w in want:
        for i, c in enumerate(choices):
            if c.strip().lower() == w.strip().lower():
                return i
    top = PARAMS[name][2] if name in PARAMS else 0
    return r.randint(0, top)


# Each kind says where its filter, its envelopes and its oscillators like to sit, as fractions of full range.
SHAPES = {
    "bass":  {"cutoff": (0.20, 0.55), "a_decay": (0.15, 0.45), "a_sustain": (0.0, 0.4), "a_release": (0.05, 0.3),
              "a_attack": (0.0, 0.05), "f_decay": (0.1, 0.5), "f_amt": (0.3, 0.8), "octave": (0, 1), "glide": 0.35},
    "lead":  {"cutoff": (0.45, 0.85), "a_decay": (0.3, 0.7), "a_sustain": (0.5, 1.0), "a_release": (0.1, 0.4),
              "a_attack": (0.0, 0.15), "f_decay": (0.2, 0.6), "f_amt": (0.2, 0.6), "octave": (1, 2), "glide": 0.5},
    "pad":   {"cutoff": (0.35, 0.75), "a_decay": (0.5, 0.9), "a_sustain": (0.7, 1.0), "a_release": (0.4, 0.9),
              "a_attack": (0.2, 0.6), "f_decay": (0.4, 0.9), "f_amt": (0.1, 0.5), "octave": (1, 2), "glide": 0.15},
    "pluck": {"cutoff": (0.3, 0.7), "a_decay": (0.1, 0.35), "a_sustain": (0.0, 0.15), "a_release": (0.05, 0.25),
              "a_attack": (0.0, 0.03), "f_decay": (0.05, 0.3), "f_amt": (0.4, 0.9), "octave": (1, 2), "glide": 0.1},
    "drone": {"cutoff": (0.25, 0.6), "a_decay": (0.6, 1.0), "a_sustain": (0.85, 1.0), "a_release": (0.5, 1.0),
              "a_attack": (0.3, 0.8), "f_decay": (0.5, 1.0), "f_amt": (0.05, 0.4), "octave": (0, 1), "glide": 0.2},
    "fx":    {"cutoff": (0.15, 0.9), "a_decay": (0.2, 0.9), "a_sustain": (0.1, 1.0), "a_release": (0.2, 0.9),
              "a_attack": (0.0, 0.7), "f_decay": (0.1, 0.9), "f_amt": (0.3, 1.0), "octave": (0, 3), "glide": 0.6},
}

NAMES = {
    "bass": ("Tar", "Rubber", "Deep", "Iron", "Low", "Thick", "Sub", "Gravel", "Pitch", "Mud"),
    "lead": ("Bright", "Keen", "Glass", "Blade", "Thin", "Clear", "Sharp", "Neon", "Wire", "Spark"),
    "pad": ("Wide", "Soft", "Slow", "Warm", "Drift", "Haze", "Cloud", "Velvet", "Still", "Far"),
    "pluck": ("Short", "Dry", "Snap", "Click", "Pick", "Tap", "Brittle", "Point", "Chip", "Quick"),
    "drone": ("Long", "Deep", "Heavy", "Hum", "Steady", "Dark", "Endless", "Tide", "Weight", "Low"),
    "fx": ("Odd", "Broken", "Strange", "Wrong", "Loose", "Noise", "Scrape", "Ghost", "Grit", "Static"),
}
TAILS = ("Pit", "Road", "Line", "Coil", "Drift", "Gate", "Field", "Run", "Edge", "Bell", "Shell", "Hollow",
         "Spill", "Fold", "Current", "Wash", "Ridge", "Hook")


def name_for(kind: str, r: random.Random) -> str:
    return f"{r.choice(NAMES.get(kind, TAILS))} {r.choice(TAILS)}"


def values(kind: str = "any", wild: int = WILD_DEFAULT, seed=None) -> tuple[dict, str]:
    """-> (what to set, the kind it aimed at). Only parameters the map knows, so it always builds."""
    r = _rng(seed)
    if kind == "any" or kind not in SHAPES:
        kind = r.choice([k for k in KINDS if k != "any"])
    s = SHAPES[kind]
    wild = max(WILD_MIN, min(WILD_MAX, int(wild)))
    v: dict[str, object] = {}

    # ---- oscillators. At least one is always up: silence is not a patch.
    v["Osc1 Wave"] = _span(r, 0.0, 1.0, wild)
    v["Osc2 Wave"] = _span(r, 0.0, 1.0, wild)
    v["Osc1 Octave"] = r.randint(*s["octave"])
    v["Osc2 Octave"] = max(0, min(3, v["Osc1 Octave"] + r.choice([-1, 0, 0, 0, 1])))
    detune = _span(r, 0.47, 0.53, wild, whole=(0.35, 0.65))             # Osc2 against Osc1
    v["Osc2 Frequency"] = detune
    v["Osc1 Level"] = _span(r, 0.6, 1.0, wild, whole=(0.3, 1.0))
    v["Osc2 Level"] = _span(r, 0.3, 1.0, wild, whole=(0.0, 1.0))
    if max(int(v["Osc1 Level"]), int(v["Osc2 Level"])) < FULL // 3:
        v["Osc1 Level"] = _span(r, 0.6, 1.0, 1)                          # never a silent patch
    v["SubOsc Level"] = _span(r, 0.0, 0.6, wild, whole=(0.0, 1.0)) if kind in ("bass", "drone") else \
        _span(r, 0.0, 0.3, wild, whole=(0.0, 1.0))
    v["Noise Level"] = _span(r, 0.0, 0.12, wild, whole=(0.0, 0.6))
    if r.random() < 0.15 + 0.1 * wild:
        v["Osc2 Hard Sync"] = 1

    # ---- filter
    v["Filter Cutoff"] = _span(r, *s["cutoff"], wild)
    v["Filter Resonance"] = _span(r, 0.05, 0.55, wild, whole=(0.0, 0.92))
    v["Filter Slope"] = _pick(r, "Filter Slope", "24 dB/Oct") if wild < 3 else r.randint(0, 3)
    v["Filter EG Amt"] = _span(r, *s["f_amt"], wild)
    v["Filter KB Amt"] = _span(r, 0.4, 0.7, wild, whole=(0.0, 1.0))
    v["Filter Drive"] = _span(r, 0.0, 0.35, wild, whole=(0.0, 0.9))

    # ---- envelopes. The amp envelope always lets the sound through, whatever the dial says.
    v["A EG Attack"] = _span(r, *s["a_attack"], wild, whole=(0.0, 0.55))
    v["A EG Decay"] = max(_span(r, *s["a_decay"], wild), int(0.08 * FULL))
    v["A EG Sustain"] = _span(r, *s["a_sustain"], wild)
    v["A EG Release"] = max(_span(r, *s["a_release"], wild), int(0.04 * FULL))
    if int(v["A EG Sustain"]) < FULL // 10 and int(v["A EG Decay"]) < FULL // 6:
        v["A EG Decay"] = int(0.25 * FULL)                               # not a click, unless it is a pluck
    v["F EG Attack"] = _span(r, 0.0, 0.15, wild, whole=(0.0, 0.6))
    v["F EG Decay"] = _span(r, *s["f_decay"], wild)
    v["F EG Sustain"] = _span(r, 0.0, 0.6, wild)
    v["F EG Release"] = _span(r, 0.05, 0.5, wild)

    # ---- playing
    v["Glide Time"] = _span(r, 0.0, s["glide"] * 0.5, wild, whole=(0.0, s["glide"]))
    v["Glide On"] = 1 if r.random() < 0.15 * wild else 0
    v["Note Priority"] = _pick(r, "Note Priority", "LAST")
    v["KB Octave"] = _pick(r, "KB Octave", "0", "8'") if wild < 4 else r.randint(0, PARAMS["KB Octave"][2])

    # ---- modulation: one route that does something, more as the dial goes up
    v["LFO1 Rate"] = _span(r, 0.15, 0.6, wild)
    v["Mod1 Source"] = _pick(r, "Mod1 Source", "Triangle") if wild < 3 else r.randint(0, PARAMS["Mod1 Source"][2])
    v["Mod1 MWHL Amt"] = _span(r, 0.3, 0.9, wild)
    v["Mod1 Filter Amt"] = _span(r, 0.0, 0.5, wild, whole=(0.0, 1.0))
    if wild >= 3:
        v["Mod2 Source"] = r.randint(0, PARAMS["Mod2 Source"][2])
        v["Mod2 Pitch Amt"] = _span(r, 0.0, 0.2, wild, whole=(0.0, 0.6))

    return {k: val for k, val in v.items() if k in PARAMS}, kind


def recipe(kind: str = "any", wild: int = WILD_DEFAULT, seed=None, rid: str = "") -> Recipe:
    """A whole patch, ready to build and hear. The seed is kept so a roll can be asked for again."""
    r = _rng(seed)
    use = seed if seed is not None else r.randrange(1 << 30)
    vals, kind = values(kind, wild, use)
    return Recipe({"format": "studio-manager-patch", "schema": 1, "id": rid,
                   "name": name_for(kind, _rng(use)), "synth": "sub37", "type": kind, "revision": 1,
                   "for": f"Randomized — {kind}, wild {wild}. Seed {use}.",
                   "values": vals, "left": [], "made": "", "from": None,
                   "random": {"kind": kind, "wild": int(wild), "seed": int(use)}})


__all__ = ["KINDS", "SHAPES", "WILD_DEFAULT", "WILD_MAX", "WILD_MIN", "name_for", "recipe", "values"]
