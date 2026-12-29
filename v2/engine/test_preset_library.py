import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from preset_library import (LibraryError, copy_quiescent_index, details, import_index,
                            query, read_snapshot, selftest, status, synthetic_index, add_synthetic_packs)

def hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}

class TestPresetLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.source = root / "v1" / "patches.db"
        self.dest = root / "v2" / "snapshot.db"
        synthetic_index(self.source, 205)
        self.original = hashes(self.source.parent)

    def tearDown(self):
        self.tmp.cleanup()

    def assertUnchanged(self):
        self.assertEqual(hashes(self.source.parent), self.original)

    def test_import_and_v1_query_with_pagination(self):
        self.assertFalse(status(self.dest)["available"])
        s = import_index(self.source, self.dest)
        self.assertEqual(s["total"], 205)
        self.assertEqual({x["key"] for x in s["instruments"]}, {"take5","sub37"})
        self.assertEqual(query(self.dest, {"sort":"id","page":2})["rows"][0]["id"], "BA201")
        self.assertEqual(query(self.dest, {"sort":"id","page":999})["page"], 2)
        self.assertEqual(query(self.dest, {"text":"type:bass","synth":"take5"})["total"],103)
        self.assertEqual(query(self.dest, {"text":"type:lead"})["total"],0)
        self.assertEqual(query(self.dest, {"text":"tag:warm rating:>=4"})["total"],1)
        self.assertEqual(query(self.dest, {"rating": 4, "source":"factory"})["total"],1)
        self.assertEqual(query(self.dest, {"text":"crate:demo"})["total"],1)
        self.assertUnchanged()

    def test_pack_filter_exact_live_membership_and_combined_scopes(self):
        add_synthetic_packs(self.source)
        self.original = hashes(self.source.parent)
        s = import_index(self.source, self.dest)
        self.assertEqual(s["packs"], ["100%_ Space's Pack", "Example Pack", "Example Pack Deluxe"])
        before = hashes(self.dest.parent)
        original = query(self.dest, {"pack": "Example Pack", "sort": "id"})
        self.assertEqual(original["total"], 205)
        self.assertEqual(original["rows"][0]["matchedPack"], "Example Pack")
        self.assertEqual(original["rows"][0]["pack"], "Example Pack Deluxe")
        deluxe = query(self.dest, {"pack": "Example Pack Deluxe", "page": 2})
        self.assertEqual(deluxe["total"], 1)  # two origins, one unique preset
        self.assertEqual(deluxe["page"], 0)
        self.assertEqual(deluxe["rows"][0]["id"], "BA001")
        self.assertEqual(query(self.dest, {"pack": "Example Pack", "source": "paid"})["total"], 0)
        self.assertEqual(query(self.dest, {"pack": "Example Pack Deluxe", "source": "paid",
                                         "synth": "take5", "ptype": "Bass", "rating": 4,
                                         "text": "tag:warm"})["total"], 1)
        self.assertEqual(query(self.dest, {"pack": "Example Pack Deluxe", "synth": "sub37"})["total"], 0)
        self.assertEqual(query(self.dest, {"pack": "100%_ Space's Pack"})["total"], 1)
        for pack in ["100%", "Example", "Empty Pack", "Hidden Pack", "'; DROP TABLE patch;--"]:
            self.assertEqual(query(self.dest, {"pack": pack})["total"], 0)
        self.assertEqual(query(self.dest, {"pack": ""})["total"], 205)
        self.assertEqual(query(self.dest, {"text": 'pack:"Example Pack"'})["total"], 205)
        self.assertEqual(hashes(self.dest.parent), before)
        self.assertUnchanged()

    def test_details_and_unmodified_snapshot(self):
        import_index(self.source, self.dest)
        before = hashes(self.dest.parent)
        d = details(self.dest,"demo-0000")
        self.assertEqual(d["row"]["id"],"BA001")
        self.assertTrue(d["row"]["typeUser"])
        self.assertEqual(d["row"]["types"], ["Bass"])
        self.assertTrue(d["row"]["factory"])
        self.assertEqual(d["tags"][0]["name"],"warm")
        self.assertEqual(d["slots"][0]["place"],"U1-01")
        self.assertEqual(d["crates"],["Demo crate"])
        self.assertEqual(d["origins"][0]["rel"],"Factory/test.syx")
        self.assertEqual(d["notes"],"Synthetic self-test metadata")
        with read_snapshot(self.dest) as con:
            with self.assertRaises(sqlite3.OperationalError):
                con.execute("UPDATE meta SET rating=5")
        self.assertEqual(hashes(self.dest.parent), before)
        self.assertUnchanged()

    def test_incompatible_index_preserves_previous_snapshot(self):
        import_index(self.source, self.dest)
        before = hashes(self.dest.parent)
        bad = self.source.parent / "invalid.db"
        with closing(sqlite3.connect(bad)) as con:
            con.execute("CREATE TABLE wrong (id INT)")
            con.commit()
        with self.assertRaises(sqlite3.Error):
            import_index(bad,self.dest)
        self.assertEqual(hashes(self.dest.parent),before)
        with self.assertRaises(LibraryError):
            import_index(self.source.parent/"missing.db", self.dest)
        self.assertEqual(hashes(self.dest.parent),before)
        self.assertEqual(status(self.dest)["total"],205)

    def test_journal_copy_includes_committed_wal(self):
        # Freeze a consistent copy of a V1 DB and WAL while a synthetic writer
        # is parked. Then close it and exercise the actual V2 importer.
        frozen = self.source.parent / "frozen" / "patches.db"
        frozen.parent.mkdir()
        with closing(sqlite3.connect(self.source)) as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("UPDATE meta SET notes='committed via WAL' WHERE hash='demo-0000'")
            con.commit()
            shutil.copyfile(self.source, frozen)
            shutil.copyfile(str(self.source)+"-wal",str(frozen)+"-wal")
        before = hashes(frozen.parent)
        import_index(frozen,self.dest)
        self.assertEqual(details(self.dest,"demo-0000")["notes"],"committed via WAL")
        self.assertEqual(hashes(frozen.parent),before)

    def test_bad_requests_do_not_write(self):
        import_index(self.source,self.dest)
        before = hashes(self.dest.parent)
        for x in [{"sort":"name; DROP TABLE meta"}, {"page":-1}, {"path":"anything"}, {"rating":6}, {"pack":4}, {"pack":"a"*1025}]:
            with self.assertRaises(LibraryError):
                query(self.dest,x)
        self.assertEqual(query(self.dest, {"text": "';DROP TABLE patch;--"})["total"],0)
        self.assertEqual(hashes(self.dest.parent),before)
        self.assertUnchanged()

    @unittest.skipUnless(os.name=="nt", "Windows share-mode test")
    def test_active_v1_sqlite_writer_is_refused(self):
        with closing(sqlite3.connect(self.source)) as con:
            con.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(LibraryError,"Close Studio Manager"):
                import_index(self.source,self.dest)
            con.rollback()
        self.assertFalse(self.dest.exists())

    def test_package_selftest(self):
        self.assertEqual(selftest(), {"passed": True})
