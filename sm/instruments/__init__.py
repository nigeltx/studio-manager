"""The registry of instruments (spec section 33, app 1.69).

Every instrument is one package here; this module lists them in toolbar order and answers the questions the rest
of the app used to answer from its own tables. Adding an instrument is a new package added to PACKAGES; removing
one deletes the package and puts its name in RETIRED, which is recognition only - the Syntakt rule of 1.46: an
existing ID is never handed out again and a stray file is listed with a reason, never misread.
"""
from __future__ import annotations


from .base import ROLES, Instrument

# Toolbar order.
PACKAGES = ("take5", "sub37", "deluge", "iridium", "mpc")

# Removed instruments the app must still recognise: label for anything that still names them, and the codes their
# IDs used, so a number is never handed out twice.
RETIRED = {"syntakt": {"label": "Syntakt", "kit_code": "SY"}}

_ALL: list[Instrument] = []


def _load():
    if not _ALL:
        # Imported by name in the source, not through importlib: the Windows build bundles only what it can SEE
        # imported, and 1.69.0's installed app could not find a single instrument (spec 33).
        from . import deluge, iridium, mpc, sub37, take5
        here = {"take5": take5, "sub37": sub37, "deluge": deluge, "iridium": iridium, "mpc": mpc}
        for name in PACKAGES:
            _ALL.append(here[name].INSTRUMENT)
    return _ALL


def all() -> list[Instrument]:                   # noqa: A001 - the registry's own word
    return list(_load())


def keys(role: str | None = None) -> tuple:
    return tuple(i.key for i in _load() if role is None or i.has(role))


def with_role(role: str) -> list[Instrument]:
    if role not in ROLES:
        raise ValueError(f"no role {role!r}")
    return [i for i in _load() if i.has(role)]


def get(key: str) -> Instrument | None:
    return next((i for i in _load() if i.key == key), None)


def label(key: str) -> str:
    i = get(key)
    if i:
        return i.label
    return RETIRED.get(key, {}).get("label", key)


def find(word: str) -> str:
    """'Take 5', 't5', 'moog' -> the key, or ''."""
    w = (word or "").strip().lower()
    for i in _load():
        if w in (i.key, i.label.lower(), i.dir_name.lower()) or w in i.aliases:
            return i.key
    return ""


def kit_codes() -> dict:
    """Every kit code ever given, retired instruments' included."""
    out = {k: v["kit_code"] for k, v in RETIRED.items() if v.get("kit_code")}
    out.update({i.key: i.kit_code for i in _load() if i.kit_code})
    return out
