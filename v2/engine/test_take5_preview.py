import json
import sqlite3
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from contextlib import closing

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import preset_library as lib
import take5_preview as t5
from take5_synthetic import dump,FakeTake5,driver,selftest
from sm.patches.drivers import take5

class TestTake5(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.recovery=self.root/"recovery.json"
        self.original=dump("Original")
        self.p=t5.parse_dump(dump("Preview",True))

    def tearDown(self):
        self.tmp.cleanup()

    def run_preview(self,peer):
        drv,pre=driver(peer)
        self.assertTrue(pre.ok)
        return t5.audition_with_driver(drv,pre,self.p,t5.PHRASES["single"],70,self.recovery,"Take 5 in","Take 5 out",wait=lambda _:None)

    def test_packaged_synthetic(self):
        self.assertTrue(selftest()["passed"])

    def test_no_program_store_or_other_midi_messages(self):
        peer=FakeTake5(self.original)
        drv,pre=driver(peer)
        for msg in [self.p.data,b"\xf0\x01\x35\x05\x00\x00\xf7",bytes([0xcF,0]),bytes([0xbF,0,0]),bytes([0x90,60,70]),b"\xfa"]:
            with self.assertRaises(lib.LibraryError):
                drv.dev.send(msg)
        with self.assertRaises(lib.LibraryError):
            drv.dev.request(take5.req_program(1,1),lambda _:True)
        self.assertFalse(any(x.startswith(b"\xf0\x01\x35\x02") for x in peer.sent))

    def test_validates_dump_and_snapshot_hash(self):
        for bad in [b"bad",self.p.data[:-1],self.p.data+b"\xf7",self.p.data[:8]+b"\xf0"+self.p.data[9:],self.p.data[:4]+b"\x20"+self.p.data[5:]]:
            with self.assertRaises(lib.LibraryError):
                t5.parse_dump(bad)
        source=self.root/"v1"/"patches.db"
        dest=self.root/"v2"/"snapshot.db"
        lib.synthetic_index(source,1)
        with closing(sqlite3.connect(source)) as con:
            con.execute("UPDATE patch SET hash=?,data=? WHERE id=1",(self.p.sound_hash,self.p.data));con.commit()
        lib.import_index(source,dest)
        self.assertEqual(t5.get_sound(dest,self.p.sound_hash).data,self.p.data)
        with closing(sqlite3.connect(dest)) as con:
            con.execute("UPDATE patch SET data=?",(dump("Different"),));con.commit()
        with self.assertRaisesRegex(lib.LibraryError,"indexed identity"):
            t5.get_sound(dest,self.p.sound_hash)

    def test_readback_mismatch_never_plays_and_restores(self):
        peer=FakeTake5(self.original,mismatch=True)
        with self.assertRaisesRegex(lib.LibraryError,"no phrase was played"):
            self.run_preview(peer)
        self.assertFalse(any(m[0]&0xf0==0x90 for m in peer.sent))
        self.assertEqual(peer.current,self.original)
        self.assertFalse(self.recovery.exists())

    def test_recovery_retained_if_restore_fails(self):
        peer=FakeTake5(self.original,restore_fail=True)
        with self.assertRaisesRegex(lib.LibraryError,"Recover original sound"):
            self.run_preview(peer)
        self.assertTrue(self.recovery.exists())
        record=json.loads(self.recovery.read_text())
        self.assertEqual(record["channel"],16)
        with self.assertRaisesRegex(lib.LibraryError,"unfinished audition"):
            self.run_preview(peer)
        self.assertEqual(json.loads(self.recovery.read_text()),record)

    def test_explicit_recovery_same_device_and_channel(self):
        dest=self.root/"v2"/"presets"/"snapshot.db"
        p=t5.location(dest)/"take5-recovery.json"
        peer=FakeTake5(self.original,restore_fail=True)
        drv,pre=driver(peer)
        with self.assertRaises(lib.LibraryError):
            t5.audition_with_driver(drv,pre,self.p,t5.PHRASES["single"],70,p,"Take 5 in","Take 5 out",wait=lambda _:None)
        peer.restore_fail=False
        from contextlib import contextmanager
        @contextmanager
        def fake_device(i,o):
            self.assertEqual((i,o),("Take 5 in","Take 5 out"))
            yield driver(peer)
        with patch.object(t5,"guard"),patch.object(t5,"device_for",fake_device),patch.object(t5.time,"sleep"):
            self.assertTrue(t5.restore(dest,{"confirm":True,"closed":True})["restored"])
        self.assertEqual(peer.current,self.original)
        self.assertFalse(p.exists())

    def test_guard_and_no_auto_hardware_from_status(self):
        dest=self.root/"v2"/"presets"/"snapshot.db"
        with patch.object(t5.hub,"list_ports",side_effect=AssertionError("no enumeration")):
            self.assertFalse(t5.status(dest)["recoveryPending"])
            with self.assertRaises(lib.LibraryError):
                t5.handle(dest,"presets_midi_ports",{"closed":False})
        with patch.object(t5,"list_take5",return_value={"inputs":["Take 5 1","Take 5 1"],"outputs":["Take 5 2"]}):
            with self.assertRaises(lib.LibraryError):
                t5.port_pair("Take 5 1","Take 5 2")
