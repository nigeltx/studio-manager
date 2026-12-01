"""What the installer ships (1.11).

1.10 shipped without sm/data/sub37_init.bin: the PyInstaller spec lists its top-level data files by name, and
nobody added it. Nothing failed until Randomize was pressed on the installed app. This catches it in CI instead.
"""
from __future__ import annotations

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "packaging", "sm.spec")
DATA = os.path.join(ROOT, "sm", "data")


def spec_text() -> str:
    with open(SPEC, encoding="utf-8") as fh:
        return fh.read()


def test_every_data_file_the_app_ships_is_in_the_spec():
    """A file dropped into sm/data has to be named in the spec or it never reaches the installer."""
    loose = sorted(n for n in os.listdir(DATA) if os.path.isfile(os.path.join(DATA, n)))
    text = spec_text()
    missing = [n for n in loose if n not in text]
    assert missing == [], f"not in packaging/sm.spec, so the installer won't have them: {missing}"


def test_every_folder_of_data_is_collected():
    folders = sorted(n for n in os.listdir(DATA) if os.path.isdir(os.path.join(DATA, n)))
    text = spec_text()
    missing = [n for n in folders if f'"{n}"' not in text]
    assert missing == [], f"not collected by packaging/sm.spec: {missing}"


def test_the_sub37_init_preset_is_there_and_is_a_preset():
    from sm.patches.library import sub37 as S
    data = S.init_data()
    assert len(data) == S.DATA_LEN
    assert S.name_get(data).lower() == "init preset"
    msg = S.message(data)
    assert len(msg) == 756 and S.checksum_ok(msg)
