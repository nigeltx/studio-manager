"""Randomize for the Take 5 (1.18) — a program made at random that never comes out silent.

The same idea as sub37random, and for the same reason: a random patch is the quickest way to find a sound you
would not have thought of, and the Take 5 has no such button of its own. It became possible on 1 Dec 2026, when
the bench test mapped the bytes (take5_params.py) — before that the app could only send a program it had read.

Two rules, both of which the Sub 37's randomizer earned the hard way:

  * It goes to the EDIT BUFFER only. Nothing is stored, no user slot is touched, so there is nothing to undo and
    no backup to take. Keep... is a separate, deliberate step.
  * It never returns silence. A randomizer that gives you nothing half the time is of no use, so the amplifier
    envelope and at least one oscillator are always left audible, the filter is never fully shut, and the
    program volume stays up. Nothing else is held back.

The five parameters the bench test could not establish (take5_params.EXCLUDED) are never set, here as
everywhere: a value nobody has proved is not worth a roll of the dice.
"""
from __future__ import annotations

import random

from .take5 import Recipe
from .take5_params import PARAMS

# How far a roll may stray. 1 nudges a playable program; 5 takes anything the synth stores.
WILD_MIN, WILD_MAX, WILD_DEFAULT = 1, 5, 3

# The kinds of sound it knows how to aim at. "any" picks one of the rest.
KINDS = ("any", "bass", "lead", "pad", "pluck", "drone", "fx")

# What may be held still while the rest is rolled, as the dialog offers it.
PARTS = ("oscillators", "filter", "envelopes", "lfos", "effects", "modulation")

_PART_OF = {
    "oscillators": ("Osc1Octave", "Osc1FreqFine", "Osc1Shape", "Osc1Level", "Osc1SubLevel", "Osc2Octave",
                    "Osc2FreqFine", "Osc2Shape", "Osc2Level", "Osc12Sync", "FMOnOff", "NoiseLevel"),
    "filter": ("FilterFreq", "FilterResonance", "FilterDrive", "FilterKeyAmt", "Vintage", "OverdriveAmt"),
    "envelopes": ("Env1Del", "Env1Att", "Env1Dec", "Env1Sus", "Env1Rel", "Env1Amt", "Env1VelocityOnOff",
                  "Env1AuxDest", "Env2Del", "Env2Att", "Env2Dec", "Env2Sus", "Env2Rel", "Env2Amt",
                  "Env2VelocityOnOff", "EnvRouting"),
    "lfos": ("LFO1Freq", "LFO1Amt", "LFO1Shape", "LFO1Sync", "LFO1FreqSync", "LFO1NoteReset", "LFO2Freq",
             "LFO2Amt", "LFO2Shape", "LFO2Sync", "LFO2FreqSync", "LFO2NoteReset"),
    "effects": ("FXOnOff", "FXSelect", "FXMix", "FXTime", "FXMisc", "FXSync", "FXSyncRate", "ReverbOnOff",
                "ReverbMix", "ReverbSize", "ReverbPredelay", "ReverbDecay", "ReverbTone"),
    "modulation": tuple(f"Mod{i}{p}" for i in range(1, 17) for p in ("Source", "Amt", "Dest")),
}


def _rng(seed=None) -> random.Random:
    return random.Random(seed)


def _frac(r: random.Random, name: str, low: float, high: float, wild: int, whole=(0.0, 1.0)) -> int:
    """A value for `name` between `low` and `high` of its own stored range, widened as wild goes up."""
    lo_v, hi_v = PARAMS[name][2], PARAMS[name][3]
    t = (max(WILD_MIN, min(WILD_MAX, wild)) - 1) / (WILD_MAX - 1)      # 0 at wild 1, 1 at wild 5
    lo = low + (whole[0] - low) * t
    hi = high + (whole[1] - high) * t
    f = r.uniform(min(lo, hi), max(lo, hi))
    return int(round(lo_v + f * (hi_v - lo_v)))


def _any(r: random.Random, name: str) -> int:
    lo, hi = PARAMS[name][2], PARAMS[name][3]
    return r.randint(lo, hi)


# Where each kind of sound likes its filter, its envelopes and its oscillators to sit, as fractions of range.
SHAPES = {
    "bass":  {"cutoff": (0.20, 0.55), "dec": (0.15, 0.45), "sus": (0.0, 0.4), "rel": (0.05, 0.3),
              "att": (0.0, 0.05), "octave": (0, 1), "env_amt": (0.3, 0.8)},
    "lead":  {"cutoff": (0.45, 0.85), "dec": (0.3, 0.7), "sus": (0.5, 1.0), "rel": (0.1, 0.4),
              "att": (0.0, 0.15), "octave": (2, 3), "env_amt": (0.2, 0.6)},
    "pad":   {"cutoff": (0.35, 0.75), "dec": (0.5, 0.9), "sus": (0.7, 1.0), "rel": (0.4, 0.9),
              "att": (0.2, 0.6), "octave": (1, 3), "env_amt": (0.1, 0.5)},
    "pluck": {"cutoff": (0.3, 0.7), "dec": (0.1, 0.35), "sus": (0.0, 0.15), "rel": (0.05, 0.25),
              "att": (0.0, 0.03), "octave": (2, 4), "env_amt": (0.4, 0.9)},
    "drone": {"cutoff": (0.25, 0.6), "dec": (0.6, 1.0), "sus": (0.85, 1.0), "rel": (0.5, 1.0),
              "att": (0.3, 0.8), "octave": (0, 2), "env_amt": (0.05, 0.4)},
    "fx":    {"cutoff": (0.15, 0.9), "dec": (0.2, 0.9), "sus": (0.1, 1.0), "rel": (0.2, 0.9),
              "att": (0.0, 0.7), "octave": (0, 4), "env_amt": (0.3, 1.0)},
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
    return f"{r.choice(NAMES.get(kind, TAILS))} {r.choice(TAILS)}"[:20]


def values(kind: str = "any", wild: int = WILD_DEFAULT, seed=None, keep=()) -> tuple[dict, str]:
    """-> (what to set, the kind it aimed at). Only mapped parameters, so it always builds.

    `keep` names parts (PARTS) to leave alone, so a program can be half-rolled."""
    r = _rng(seed)
    if kind == "any" or kind not in SHAPES:
        kind = r.choice([k for k in KINDS if k != "any"])
    s = SHAPES[kind]
    wild = max(WILD_MIN, min(WILD_MAX, int(wild)))
    held = {n for part in keep for n in _PART_OF.get(part, ())}
    v: dict[str, object] = {}

    def set_(name, val):
        if name in PARAMS and name not in held:
            v[name] = val

    # ---- oscillators. At least one level is always up: silence is not a program.
    set_("Osc1Octave", r.randint(*s["octave"]))
    set_("Osc2Octave", max(0, min(4, (v.get("Osc1Octave", 2)) + r.choice([-1, 0, 0, 0, 1]))))
    set_("Osc1Shape", _any(r, "Osc1Shape"))
    set_("Osc2Shape", _any(r, "Osc2Shape"))
    set_("Osc1FreqFine", _frac(r, "Osc1FreqFine", 0.48, 0.52, wild, whole=(0.4, 0.6)))
    set_("Osc2FreqFine", _frac(r, "Osc2FreqFine", 0.46, 0.54, wild, whole=(0.35, 0.65)))
    set_("Osc1Level", _frac(r, "Osc1Level", 0.6, 1.0, wild, whole=(0.45, 1.0)))
    set_("Osc2Level", _frac(r, "Osc2Level", 0.3, 1.0, wild, whole=(0.0, 1.0)))
    set_("Osc1SubLevel", _frac(r, "Osc1SubLevel", 0.0, 0.6 if kind in ("bass", "drone") else 0.3, wild))
    set_("NoiseLevel", _frac(r, "NoiseLevel", 0.0, 0.25 if kind != "fx" else 0.7, wild))
    set_("Osc12Sync", 1 if r.random() < (0.3 if kind in ("lead", "fx") else 0.08) else 0)
    set_("FMOnOff", 1 if r.random() < (0.25 if kind == "fx" else 0.08) else 0)

    # ---- filter. Never fully shut, whatever wild says.
    set_("FilterFreq", max(PARAMS["FilterFreq"][2] + int(0.12 * PARAMS["FilterFreq"][3]),
                           _frac(r, "FilterFreq", *s["cutoff"], wild, whole=(0.12, 1.0))))
    set_("FilterResonance", _frac(r, "FilterResonance", 0.0, 0.55, wild))
    set_("FilterDrive", _frac(r, "FilterDrive", 0.0, 0.4, wild))
    set_("FilterKeyAmt", _frac(r, "FilterKeyAmt", 0.3, 0.8, wild))
    set_("Vintage", _frac(r, "Vintage", 0.0, 0.5, wild))
    set_("OverdriveAmt", _frac(r, "OverdriveAmt", 0.0, 0.35, wild))

    # ---- envelopes. Env 2 is the amplifier: it is what keeps the program audible.
    set_("Env2Att", _frac(r, "Env2Att", *s["att"], wild))
    set_("Env2Dec", _frac(r, "Env2Dec", *s["dec"], wild))
    set_("Env2Sus", _frac(r, "Env2Sus", *s["sus"], wild))
    set_("Env2Rel", _frac(r, "Env2Rel", *s["rel"], wild))
    set_("Env2Del", 0)
    set_("Env2Amt", PARAMS["Env2Amt"][3])          # full, so the amplifier envelope is actually heard
    set_("Env1Att", _frac(r, "Env1Att", *s["att"], wild))
    set_("Env1Dec", _frac(r, "Env1Dec", *s["dec"], wild))
    set_("Env1Sus", _frac(r, "Env1Sus", 0.0, 0.6, wild))
    set_("Env1Rel", _frac(r, "Env1Rel", *s["rel"], wild))
    set_("Env1Amt", _frac(r, "Env1Amt", *s["env_amt"], wild))
    set_("EnvRouting", _any(r, "EnvRouting"))

    # ---- LFOs, effects, unison
    for n in ("LFO1", "LFO2"):
        set_(f"{n}Freq", _frac(r, f"{n}Freq", 0.05, 0.6, wild))
        set_(f"{n}Amt", _frac(r, f"{n}Amt", 0.0, 0.45, wild))
        set_(f"{n}Shape", _any(r, f"{n}Shape"))
        set_(f"{n}Sync", 1 if r.random() < 0.25 else 0)
    set_("FXOnOff", 1 if r.random() < 0.6 else 0)
    set_("FXSelect", _any(r, "FXSelect"))
    set_("FXMix", _frac(r, "FXMix", 0.1, 0.5, wild))
    set_("FXTime", _frac(r, "FXTime", 0.1, 0.7, wild))
    set_("FXMisc", _frac(r, "FXMisc", 0.2, 0.8, wild))
    set_("ReverbOnOff", 1 if r.random() < 0.65 else 0)
    set_("ReverbMix", _frac(r, "ReverbMix", 0.08, 0.45, wild))
    set_("ReverbSize", _frac(r, "ReverbSize", 0.2, 0.8, wild))
    set_("ReverbDecay", _frac(r, "ReverbDecay", 0.2, 0.8, wild))
    set_("ReverbTone", _frac(r, "ReverbTone", 0.3, 0.8, wild))
    set_("UnisonOnOff", 1 if r.random() < (0.5 if kind in ("bass", "lead") else 0.2) else 0)
    set_("UnisonVoiceCount", _any(r, "UnisonVoiceCount"))
    set_("UnisonDetune", _frac(r, "UnisonDetune", 0.1, 0.6, wild))

    # ---- and the one that makes sure you hear any of it
    set_("ProgramVolume", _frac(r, "ProgramVolume", 0.75, 1.0, wild, whole=(0.6, 1.0)))
    return v, kind


def recipe(kind: str = "any", wild: int = WILD_DEFAULT, seed=None, rid: str = "", keep=()) -> Recipe:
    """A whole random program as a recipe, ready to build or to keep."""
    r = _rng(seed)
    v, kind = values(kind, wild, seed, keep)
    return Recipe({"format": "studio-manager-patch", "schema": 1, "id": rid, "name": name_for(kind, r),
                   "synth": "take5", "type": kind if kind != "any" else "", "revision": 1,
                   "for": f"randomized, aiming at a {kind} sound (wild {wild})", "values": v, "left": [],
                   "made": "", "from": None})


__all__ = ["KINDS", "PARTS", "SHAPES", "WILD_DEFAULT", "WILD_MAX", "WILD_MIN", "name_for", "recipe", "values"]
