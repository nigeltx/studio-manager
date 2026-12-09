"""The version number itself, and the updater's reading of it (1.34.1).

1.34 shipped as a two-part version. `updater.parse_version` demanded three parts and returned (0, 0, 0) for
anything else, so the new release looked OLDER than 1.33.10 to every installed copy: the update check said
"1.33.10 is the latest version" and the release was invisible. Nothing failed — the build was green, the
installer was published, the tests passed. Only Nigel noticed, by the app not updating.

The parser is now tolerant, but that does not rescue a future mistake: **an installed copy carries the parser
it shipped with**, and the only thing a new release can put in front of it is the ASSET NAME, which comes
from `__version__`. So the version must stay three-part whatever the parser accepts.
"""
from __future__ import annotations

import os
import re

import sm
from sm.updater import find_update, parse_version

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_version_is_three_parts():
    """An old copy of the app has the old parser, and only the asset name reaches it."""
    assert re.fullmatch(r"\d+\.\d+\.\d+", sm.__version__), \
        f"__version__ is {sm.__version__!r} — it must be X.Y.Z, or no installed copy can see the release"


def test_the_version_reads_back_as_itself():
    assert parse_version(sm.__version__) == tuple(int(x) for x in sm.__version__.split("."))
    assert parse_version(sm.__version__) > (0, 0, 0)


def test_this_release_is_newer_than_the_last_one_in_the_changelog():
    """What the update check actually asks. A version that does not sort above its predecessor is a release
    nobody can install."""
    text = open(os.path.join(HERE, "CHANGELOG.txt"), encoding="utf-8").read()
    found = re.findall(r"^Studio Manager (\d+(?:\.\d+)+)\s*$", text, re.M)
    assert found, "CHANGELOG.txt should start each release with 'Studio Manager X.Y.Z'"
    assert found[0] == sm.__version__, "the newest changelog entry is this release"
    if len(found) > 1:
        assert parse_version(found[0]) > parse_version(found[1]), \
            f"{found[0]} does not sort above {found[1]}"


def test_an_installed_copy_would_be_offered_this_release():
    """End to end, the way the running app sees it: the asset name is built from `__version__`, and someone
    on the previous release must be offered it."""
    text = open(os.path.join(HERE, "CHANGELOG.txt"), encoding="utf-8").read()
    found = re.findall(r"^Studio Manager (\d+(?:\.\d+)+)\s*$", text, re.M)
    previous = found[1] if len(found) > 1 else "1.0.0"
    release = {"assets": [{"name": f"{sm.SETUP_PREFIX}{sm.__version__}.exe",
                           "browser_download_url": "https://example/x.exe", "size": 1}],
               "body": ""}
    got = find_update(release, sm.SETUP_PREFIX, previous)
    assert got is not None, f"someone on {previous} would not be offered {sm.__version__}"
    assert got.version == sm.__version__


def test_a_two_part_version_is_padded_not_discarded():
    """What went wrong, frozen. (0, 0, 0) sorts below everything, so the release vanished rather than erroring."""
    assert parse_version("1.34") == (1, 34, 0)
    assert parse_version("1.34") > parse_version("1.33.10")
    assert parse_version("") == (0, 0, 0) and parse_version("nonsense") == (0, 0, 0)


def test_the_old_parser_would_have_missed_it():
    """Why `__version__` must stay three-part even now: this is the parser inside every copy already
    installed, and it is not going to change on their disk."""
    def old_parser(v):
        m = re.search(r"(\d+)\.(\d+)\.(\d+)", v or "")
        return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)

    assert old_parser("1.34") == (0, 0, 0)
    assert not old_parser("1.34") > old_parser("1.33.10")
    assert old_parser(sm.__version__) > (0, 0, 0), "this release is readable by an already-installed copy"
