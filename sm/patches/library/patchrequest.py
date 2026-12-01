"""Request a patch (1.10, spec 20.4): the form's answers written out as one message to paste into the Music
Studio chat, so requests are consistent and nothing is forgotten. The app sends nothing anywhere.

The same shape as Request patterns (sm/patterns/request.py) and for the same reason: Claude needs the ID to use,
or it has to guess and the registry ends up with two patches on one number.
"""
from __future__ import annotations

from .formats import SYNTH_LABEL
from .sub37send import slot_label

# The synths a recipe can be written for. The Sub 37 is the one the app can build and write (spec 20.6); the
# others are here so a request can still be made, and Claude says what to do with what it writes.
SYNTHS = ["sub37"]

TYPES = ["Bass", "Lead", "Pad", "Keys", "Brass", "String", "Bell", "Pluck", "Drone", "FX", "Percussion",
         "Arp", "Sequence", "Noise", "Other"]

HOW = {"sub37": "Studio Manager builds it and stores it into the preset you have selected on the synth, so all "
                "you do is choose the slot."}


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
    if f.get("slot") is not None:
        lines.append(f"I will have preset {slot_label(int(f['slot']))} selected on the synth.")
    lines.append(HOW.get(synth, ""))
    return "\n".join(x for x in lines if x is not None).strip() + "\n"


def where(f: dict) -> str:
    """Where the recipe goes. An AI's own material is a source like any other (spec 19.1)."""
    synth = f.get("synth") or "sub37"
    label = SYNTH_LABEL.get(synth, synth)
    if f.get("song"):
        return (f"Write it as a patch.json in Studio\\Patches\\{label}\\Songs\\{f['song']} …, named with the "
                "song's ID.")
    return (f"Write it as a patch.json in Studio\\Patches\\{label}\\Sources\\AI\\Claude, named with its ID and "
            "name — the app builds the .syx beside it.")


__all__ = ["HOW", "SYNTHS", "TYPES", "build", "where"]
