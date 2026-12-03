"""One name for what the app removes from the Deluge's card (1.23).

Nothing is ever deleted: a file the app replaces or removes is moved into a dated folder on the card instead.
Patterns called that folder `PM_TRASH` and Samples called it `DSM_TRASH`, both named after apps retired in 1.0 —
the same mistake the library marker folders made, and fixed the same way (`sm/marker.py`).

From 1.23 new removals go to `SM_TRASH`. **Nothing already on the card is moved**: a card can hold all three, and
`OLD` stays in every skip list for ever, because a trash folder read as a source would put deleted samples back
into the library and deleted patterns back into the grid.
"""
from __future__ import annotations

NAME = "SM_TRASH"
OLD = ("PM_TRASH", "DSM_TRASH")
ALL = (NAME,) + OLD


def is_trash(rel: str) -> bool:
    """True for a card path inside any trash folder, old or new, wherever it sits — the two sections put theirs
    in different places (the card root, and under SAMPLES), so both are matched."""
    parts = [p for p in (rel or "").replace("\\", "/").upper().split("/") if p]
    return any(p in ALL for p in parts[:2])
