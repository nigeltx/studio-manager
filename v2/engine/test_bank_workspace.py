import tempfile
import unittest
from pathlib import Path
import sqlite3
from contextlib import closing
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))

import bank_workspace as bank
import preset_library as lib
import take5_backup as backup
from take5_synthetic import program

class BankTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dest = Path(self.temp.name) / "v2" / "presets" / "snapshot.db"
        lib.synthetic_index(self.dest, 6)

    def test_layout_and_device_isolation(self):
        t = bank.inventory(self.dest, {"synth":"take5"})
        self.assertEqual(len(t["banks"]), 32)
        self.assertEqual(sum(b["writeProtected"] for b in t["banks"]),16)
        m = bank.inventory(self.dest, {"synth":"sub37"})
        self.assertEqual(len(m["banks"]),16)
        self.assertEqual([b["number"] for b in m["banks"] if b["group"]=="factory"], list(range(1,10)))
        self.assertEqual([b["number"] for b in m["banks"] if b["group"]=="user"],list(range(10,17)))
        self.assertFalse(m["canRead"])
        self.assertFalse(m["canRestore"])
        self.assertFalse(any(b["writeProtected"] for b in m["banks"]))
        self.assertEqual(m["rows"],[])
        self.assertEqual(t["rows"][0]["key"],"demo-0000")
        with self.assertRaises(lib.LibraryError):
            bank.inventory(self.dest, {"synth":"unknown"})
        with closing(sqlite3.connect(self.dest)) as con, con:
            con.execute("INSERT INTO setting VALUES('factory_banks_sub37','1-7')")
        self.assertEqual(sum(b["group"]=="factory" for b in bank.inventory(self.dest,{"synth":"sub37"})["banks"]),7)

    def test_history_and_exact_slot(self):
        backup.save_archive(self.dest,"slot",1,1,[(1,1,program(1,1))],"2.1.0")
        latest=bank.inventory(self.dest,{"synth":"take5"})
        self.assertEqual(latest["rows"][0]["source"],"Verified backup")
        self.assertEqual(latest["rows"][0]["name"],"Synthetic 1-1")
        self.assertIsNone(latest["rows"][0]["key"])
        from sm.patches.drivers import take5
        bank.record_restore(self.dest,{(1,1):take5.program_to(program(2,2),1,1)})
        row=bank.inventory(self.dest,{"synth":"take5"})["rows"][0]
        self.assertEqual(row["source"],"Verified restore readback")
        self.assertEqual(row["name"],"Synthetic 2-2")
        # A later verified capture overrides the restore record at the same address.
        backup.save_archive(self.dest,"slot",1,1,[(1,1,program(1,1))],"2.1.0")
        self.assertEqual(bank.inventory(self.dest,{"synth":"take5"})["rows"][0]["source"],"Verified backup")

    def test_same_sound_keeps_multiple_addresses_and_init(self):
        with closing(sqlite3.connect(self.dest)) as con, con:
            con.execute("UPDATE slot_state SET name='Basic Program' WHERE synth='take5'")
            con.execute("INSERT INTO slot_state(synth,bank,slot,hash,read_at,name) VALUES('take5',1,2,'demo-0000',123,'Basic Program')")
        rows=bank.inventory(self.dest,{"synth":"take5"})["rows"]
        self.assertEqual([(r["bank"],r["slot"]) for r in rows],[(1,1),(1,2)])
        self.assertTrue(all(r["init"] for r in rows))
        self.assertEqual(len(bank.inventory(self.dest,{"synth":"take5"})["banks"]),32)

    def test_library_scoping_and_exact_link(self):
        status=lib.status(self.dest)
        self.assertEqual(status["byInstrument"]["take5"]["count"],3)
        self.assertEqual(lib.query(self.dest,{"synth":"take5","key":"demo-0000"})["total"],1)
        self.assertEqual(lib.query(self.dest,{"synth":"sub37","key":"demo-0000"})["total"],0)
        with self.assertRaises(lib.LibraryError):
            lib.query(self.dest,{"key":"demo-0000"})
