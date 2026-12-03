"""Settings kept in a settings.json, once (1.19.1).

Studio Manager and two of its sections each keep their own settings.json in their own data folder, and each
had its own Settings class to read and write it. The three were identical apart from two lines — which key
holds the folder to fall back on, and what that fallback is — so the loading, the defaults, the quiet
recovery from a damaged file and the saving are here, and each one now says only what differs.

Reading is deliberately forgiving: a settings.json that is missing or unreadable leaves the defaults in
place rather than stopping the app, which is how it has always behaved and is the right trade for a file
that only holds preferences.
"""
from __future__ import annotations

import json
import os


class JsonSettings(dict):
    """A dict of settings backed by a JSON file. Subclasses set DEFAULTS, folder() and, if they want one, a
    key that is filled with a default folder when it is empty."""

    path = None
    DEFAULTS: dict = {}
    ROOT_KEY: str = ""

    @staticmethod
    def folder() -> str:
        """Where settings.json lives."""
        raise NotImplementedError

    @staticmethod
    def default_root() -> str:
        """What ROOT_KEY falls back to when nothing is set."""
        return ""

    @classmethod
    def load(cls):
        s = cls(cls.DEFAULTS)
        s.path = os.path.join(cls.folder(), "settings.json")
        try:
            with open(s.path, encoding="utf-8") as f:
                s.update(json.load(f))
        except (OSError, ValueError):       # not there yet, or damaged: the defaults stand
            pass
        if cls.ROOT_KEY and not s.get(cls.ROOT_KEY):
            s[cls.ROOT_KEY] = cls.default_root()
        return s

    def save(self) -> None:
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=2)
        except OSError:
            pass
