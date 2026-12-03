"""settings.json, for the app and for the two sections that keep their own (1.19.1).

Studio Manager, Patterns and Samples each had their own Settings class, identical but for two lines. They now
share sm/jsonsettings.JsonSettings. This is Nigel's saved preferences, so it is worth proving that each still
reads its own file, keeps its own defaults, fills its own folder key, survives a damaged file and saves.
"""
from __future__ import annotations

import json
import os

import pytest

from sm import settings as app_settings
from sm.jsonsettings import JsonSettings
from sm.patterns import settings as pattern_settings
from sm.samples import settings as sample_settings

TRIO = [(app_settings, "studio_root"), (pattern_settings, "library_root"), (sample_settings, "library_root")]


@pytest.mark.parametrize("mod,key", TRIO, ids=["app", "patterns", "samples"])
def test_each_one_reads_and_writes_its_own_file(mod, key, tmp_path, monkeypatch):
    folder = tmp_path / mod.__name__.replace(".", "_")
    folder.mkdir()
    monkeypatch.setattr(mod, "app_dir", lambda: str(folder))
    monkeypatch.setattr(mod.Settings, "folder", staticmethod(lambda: str(folder)))

    s = mod.Settings.load()
    assert s.path == os.path.join(str(folder), "settings.json")
    assert s.get(key), "the folder key must be filled in when nothing is set"
    for k, v in mod.DEFAULTS.items():
        if k != key:
            assert k in s, f"{k} is missing from the defaults"

    s["a test value"] = 42
    s.save()
    with open(s.path, encoding="utf-8") as f:
        assert json.load(f)["a test value"] == 42
    assert mod.Settings.load()["a test value"] == 42, "and it must come back"


@pytest.mark.parametrize("mod,key", TRIO, ids=["app", "patterns", "samples"])
def test_a_damaged_file_leaves_the_defaults_alone(mod, key, tmp_path, monkeypatch):
    """A preferences file is not worth stopping the app over, which is how it has always behaved."""
    folder = tmp_path / "x"
    folder.mkdir()
    monkeypatch.setattr(mod.Settings, "folder", staticmethod(lambda: str(folder)))
    with open(folder / "settings.json", "w", encoding="utf-8") as f:
        f.write("{not json at all")
    s = mod.Settings.load()
    assert s.get(key), "the defaults should still be there"


def test_a_setting_that_is_saved_wins_over_the_default(tmp_path, monkeypatch):
    folder = tmp_path / "y"
    folder.mkdir()
    monkeypatch.setattr(app_settings.Settings, "folder", staticmethod(lambda: str(folder)))
    with open(folder / "settings.json", "w", encoding="utf-8") as f:
        json.dump({"studio_root": "G:\\somewhere else"}, f)
    assert app_settings.Settings.load()["studio_root"] == "G:\\somewhere else"


def test_the_defaults_are_copied_not_shared(tmp_path, monkeypatch):
    """Two loads must not be able to scribble on each other, or on DEFAULTS itself."""
    folder = tmp_path / "z"
    folder.mkdir()
    monkeypatch.setattr(app_settings.Settings, "folder", staticmethod(lambda: str(folder)))
    a, b = app_settings.Settings.load(), app_settings.Settings.load()
    a["studio_root"] = "changed"
    assert b["studio_root"] != "changed"
    assert "changed" not in app_settings.DEFAULTS.values()


def test_the_shared_base_refuses_to_guess_where_its_file_goes():
    """A subclass that forgets folder() should say so loudly, not write settings.json somewhere surprising."""
    class Half(JsonSettings):
        DEFAULTS = {"x": 1}

    with pytest.raises(NotImplementedError):
        Half.load()
