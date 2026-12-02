"""Request a patch (1.10, spec 20.4; the Take 5 from 1.18): the form's answers written out as one message to
paste into the Music Studio chat, so requests are consistent and nothing is forgotten. The app sends nothing
anywhere.

The same shape as Request patterns (sm/patterns/request.py) and for the same reason: Claude needs the ID to use,
or it has to guess and the registry ends up with two patches on one number.
"""
from __future__ import annotations

from .formats import SYNTH_LABEL
from .sub37send import slot_label
from .take5 import slot_label as t5_slot_label
from .take5_params import EXCLUDED as T5_EXCLUDED

# The synths the app can build a recipe for and write. Both are mapped byte for byte from a bench sweep:
# the Sub 37 since 1.10 (spec 20.3), the Take 5 since 1.18 (spec 23.3).
SYNTHS = ["sub37", "take5"]

TYPES = ["Bass", "Lead", "Pad", "Keys", "Brass", "String", "Bell", "Pluck", "Drone", "FX", "Percussion",
         "Arp", "Sequence", "Noise", "Other"]

HOW = {"sub37": "Studio Manager builds it and stores it into the preset you have selected on the synth, so all "
                "you do is choose the slot.",
       "take5": "Studio Manager builds it and writes it to the user slot I pick in the app — the Take 5's own "
                "protocol addresses a slot by number, so nothing has to be selected on the synth."}

# Five Take 5 parameters the bench test could not establish. A recipe naming one gets it listed in `left`
# rather than written, so the request says not to use them (spec 23.3).
T5_DONT = ("Take 5: do not set " + ", ".join(sorted(T5_EXCLUDED)) +
           " — the bench test could not establish their bytes, so the app will not write them.")


def build(f: dict) -> str:
    """f: synth, type, character, must_do, playing, song, slot, pid, revise, revise_what, extra."""
    synth = f.get("synth") or "sub37"
    label = SYNTH_LABEL.get(synth, synth)
    lines = []
    if f.get("revise"):
        lines.append(f"Studio Manager — revise the {label} patch {f['revise']}.")
        if f.get("revise_what"):
            lines.append(f"What to change: {f['revise_what'].strip()}")
        lines.append("Keep its ID; the older revision goes to the folder's Archive.")
    else:
        kind = (f.get("type") or "").strip()
        lines.append(f"Studio Manager — a new {label} {kind.lower() or 'patch'}.")
        if f.get("pid"):
            lines.append(f"Use ID {f['pid']}.")
    if f.get("character"):
        lines.append(f"Character: {f['character'].strip()}")
    if f.get("must_do"):
        lines.append(f"It has to: {f['must_do'].strip()}")
    if f.get("playing"):
        lines.append(f"Playing: {f['playing'].strip()}")
    if f.get("song"):
        lines.append(f"For song {f['song']} — so it is that song's own copy, not a library patch.")
    if f.get("extra"):
        lines.append(f["extra"].strip())
    lines.append("")
    lines.append(where(f))
    if synth == "sub37" and f.get("slot") is not None:
        lines.append(f"I will have preset {slot_label(int(f['slot']))} selected on the synth.")
    if synth == "take5" and f.get("bank") and f.get("t5slot"):
        lines.append(f"I will write it to {t5_slot_label(int(f['bank']), int(f['t5slot']))}.")
    lines.append(HOW.get(synth, ""))
    if synth == "take5":
        lines.append(T5_DONT)
    return "\n".join(x for x in lines if x is not None).strip() + "\n"


def where(f: dict) -> str:
    """Where the recipe goes. An AI's own material is a source like any other (spec 19.1)."""
    synth = f.get("synth") or "sub37"
    label = SYNTH_LABEL.get(synth, synth)
    if f.get("song"):
        return (f"Write it as a patch.json in Studio\\Patches\\{label}\\Songs\\{f['song']} …, named with the "
                "song's ID.")
    built = {"sub37": ".syx", "take5": ".take5_prog"}.get(synth, "preset file")
    return (f"Write it as a patch.json in Studio\\Patches\\{label}\\Sources\\AI\\Claude, named with its ID and "
            f"name — the app builds the {built} beside it.")


__all__ = ["HOW", "SYNTHS", "T5_DONT", "TYPES", "build", "where"]
