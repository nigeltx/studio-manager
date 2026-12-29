import base64
import hashlib
import sqlite3
import tempfile
import unittest
import sys
import wave
from pathlib import Path
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import preset_library as lib
from preset_edits import edit

class TestEdits(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root/"v1"/"patches.db"
        self.dest = self.root/"v2"/"snapshot.db"
        lib.synthetic_index(self.source,3)
        self.original = self.source.read_bytes()
        lib.import_index(self.source,self.dest)

    def tearDown(self):
        self.tmp.cleanup()

    def metadata(self, changes, keys=("demo-0000",)):
        return edit(self.dest, {"op":"metadata","keys":list(keys),"changes":changes})

    def test_edits_are_atomic_and_keep_original_ids_and_source(self):
        self.metadata({"rating":5,"notes":"V2 note","types":["Pad","Lead"],"addTags":["Dark","warm"],"removeTags":["warm"]})
        d = lib.details(self.dest,"demo-0000")
        self.assertEqual(d["row"]["rating"],5)
        self.assertEqual(d["notes"],"V2 note")
        self.assertEqual(d["row"]["types"],["Pad","Lead"])
        self.assertEqual(d["row"]["id"],"BA001")
        self.assertEqual([t["name"] for t in d["tags"]],["dark"])
        self.assertEqual(lib.query(self.dest,{"text":"tag:dark type:pad rating:5"})["total"],1)
        before = self.dest.read_bytes()
        with self.assertRaises(lib.LibraryError):
            self.metadata({"rating":1,"types":["fake"]})
        self.assertEqual(self.dest.read_bytes(),before)
        self.metadata({"rating":3},("demo-0001","demo-0002"))
        self.assertEqual(lib.query(self.dest,{"text":"rating:3"})["total"],2)
        self.metadata({"types":[]})
        self.assertEqual(lib.details(self.dest,"demo-0000")["row"]["types"],["Lead"])
        self.assertEqual(self.source.read_bytes(),self.original)
        self.assertEqual(lib.status(self.dest)["edits"],3)

    def test_crates_smart_bulk_and_refresh(self):
        edit(self.dest,{"op":"crate_create","name":"Set A","query":""})
        edit(self.dest,{"op":"crate_members","name":"Set A","keys":["demo-0000","demo-0001"],"add":True})
        edit(self.dest,{"op":"crate_rename","name":"Set A","newName":"Live"})
        self.assertEqual(lib.query(self.dest,{"crate":"Live","synth":"sub37"})["total"],1)
        edit(self.dest,{"op":"crate_members","name":"Live","keys":["demo-0001"],"add":False})
        edit(self.dest,{"op":"crate_create","name":"Favorites","query":"rating:>=4"})
        self.metadata({"rating":5,"notes":"local","addTags":["my tag"]})
        self.assertEqual(lib.query(self.dest,{"crate":"Favorites"})["total"],1)
        edit(self.dest,{"op":"crate_delete","name":"Demo crate"})
        with closing(sqlite3.connect(self.source)) as con:
            con.execute("UPDATE meta SET notes='from V1' WHERE hash='demo-0001'")
            con.commit()
        source_new = self.source.read_bytes()
        lib.import_index(self.source,self.dest)
        self.assertEqual(lib.details(self.dest,"demo-0000")["notes"],"local")
        self.assertEqual(lib.details(self.dest,"demo-0001")["notes"],"from V1")
        self.assertEqual(lib.query(self.dest,{"crate":"Live"})["total"],1)
        self.assertEqual(lib.details(self.dest,"demo-0000")["crates"],["Live"])
        self.assertEqual(lib.status(self.dest)["edits"],7)
        self.assertTrue(self.dest.with_name("previous-snapshot.db").is_file())
        self.assertEqual(self.source.read_bytes(),source_new)

    def test_conflict_and_invalid_edits_preserve_snapshot(self):
        edit(self.dest,{"op":"crate_create","name":"Local","query":""})
        before=self.dest.read_bytes()
        with closing(sqlite3.connect(self.source)) as con:
            con.execute("INSERT INTO crate(name) VALUES('Local')")
            con.commit()
        with self.assertRaisesRegex(lib.LibraryError,"conflicts"):
            lib.import_index(self.source,self.dest)
        self.assertEqual(self.dest.read_bytes(),before)
        with self.assertRaises(lib.LibraryError):
            edit(self.dest,{"op":"crate_members","name":"Local","keys":["missing"],"add":True})
        self.assertEqual(lib.status(self.dest)["edits"],1)

    def test_recorded_preview_only_under_root(self):
        root=self.root/"library";root.mkdir()
        wav=root/"test.wav"
        with wave.open(str(wav),"wb") as w:
            w.setparams((1,2,8000,0,"NONE","not compressed"))
            w.writeframes(b"\0\0"*100)
        other=self.root/"outside.wav";other.write_bytes(wav.read_bytes())
        with closing(sqlite3.connect(self.source)) as con:
            con.execute("INSERT INTO setting VALUES('library_root',?)",(str(root),))
            con.execute("INSERT INTO preview VALUES('demo-0000',?,'a')",(str(wav),))
            con.execute("INSERT INTO preview VALUES('demo-0000',?,'b')",(str(other),))
            con.commit()
        lib.import_index(self.source,self.dest)
        result=lib.preview_audio(self.dest,{"key":"demo-0000","index":0})
        self.assertEqual(result["mime"],"audio/wav")
        self.assertEqual(base64.b64decode(result["data"]),wav.read_bytes())
        with self.assertRaises(lib.LibraryError):
            lib.preview_audio(self.dest,{"key":"demo-0000","index":1})
        with self.assertRaises(lib.LibraryError):
            lib.preview_audio(self.dest,{"key":"demo-0000","index":0,"path":str(other)})
        wav.unlink()
        with self.assertRaises(lib.LibraryError):
            lib.preview_audio(self.dest,{"key":"demo-0000","index":0})
