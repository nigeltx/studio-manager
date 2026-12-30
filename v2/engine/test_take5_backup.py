"""Synthetic-only tests: no real filesystem paths, no MIDI hardware."""
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import contextmanager,closing
from pathlib import Path
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import preset_library as lib
import take5_preview as t5
import take5_backup as backup
from take5_synthetic import FakeTake5,dump,program
from sm.patches.drivers import take5

class TestBackup(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.dest=self.root/"v2"/"presets"/"snapshot.db"
        self.original=dump("Original")
        t5.atomic_json(t5.location(self.dest)/"take5.json",{"input":"Take 5 MIDI 3","output":"Take 5 MIDI 4"})

    def tearDown(self):
        self.tmp.cleanup()

    def run_capture(self,scope,bank=None,slot=None,peer=None,progress=lambda *a:None):
        peer=peer or FakeTake5(self.original)
        @contextmanager
        def device(i,o,selected):
            self.assertEqual((i,o),("Take 5 MIDI 3","Take 5 MIDI 4"))
            drv=take5.Take5(backup.ReadOnlyDevice(peer,selected))
            pre=drv.preflight()
            if not pre.ok:
                t5.fail("Preflight rejected")
            yield drv,pre
        with patch.object(t5,"guard"),patch.object(backup,"read_device",device):
            return backup.capture(self.dest,{"closed":True,"scope":scope,"bank":bank,"slot":slot},progress)

    def test_individual_bank_and_complete_user_backup(self):
        for scope,b,s,count in [("slot",1,16,1),("bank",32,None,16),("user",None,None,256)]:
            progress=[];peer=FakeTake5(self.original)
            res=self.run_capture(scope,b,s,peer,lambda *p:progress.append(p))
            self.assertEqual(res["capture"]["count"],count)
            path=Path(res["path"])
            self.assertEqual(backup.verify_archive(path)["count"],count)
            self.assertEqual(progress[-1][:2],(count,count))
            self.assertEqual(peer.current,self.original)
            allowed={bytes(take5.INQUIRY),bytes(take5.REQ_EDIT)}|{bytes(take5.req_program(bank,slot)) for bank,slot in backup.addresses(scope,b,s)}
            self.assertTrue(set(peer.sent)<=allowed)
            self.assertEqual(len([m for m in peer.sent if m.startswith(b"\xf0\x01\x35\x05")]),count)
            self.assertIsNone(res["rows"][0]["inLibrary"])
            if scope=="user":
                self.assertEqual(res["rows"][-1]["place"],"U16-16")
                with zipfile.ZipFile(path) as z:
                    self.assertEqual(len(z.namelist()),17)
                    self.assertEqual(z.read("U01.syx"),b"".join(program(1,slot) for slot in range(1,17)))
        self.assertEqual(len(backup.catalog(self.dest)["captures"]),3)

    def test_read_auto_preflight_unique_pair_and_saved_ports(self):
        cfg=t5.location(self.dest)/"take5.json"
        cfg.unlink()
        peer=FakeTake5(self.original)
        # No MIDI check or partial archive when a pair is missing/ambiguous.
        for ports in ({"inputs":[],"outputs":[]},{"inputs":["Take 5 1","Take 5 2"],"outputs":["Take 5 out"]}):
            with patch.object(t5,"list_take5",return_value=ports),patch.object(t5,"check") as check:
                with self.assertRaisesRegex(lib.LibraryError,"USB MIDI"):
                    self.run_capture("slot",1,15,peer)
                check.assert_not_called()
        self.assertEqual(peer.sent,[])
        self.assertFalse(cfg.exists())
        self.assertEqual(backup.catalog(self.dest)["captures"],[])
        @contextmanager
        def check_device(i,o):
            self.assertEqual((i,o),("Take 5 MIDI 3","Take 5 MIDI 4"))
            driver=take5.Take5(t5.EditOnlyDevice(peer))
            pre=driver.preflight()
            self.assertTrue(pre.ok)
            yield driver,pre
        with patch.object(t5,"list_take5",return_value={"inputs":["Take 5 MIDI 3"],"outputs":["Take 5 MIDI 4"]}),patch.object(t5,"device_for",check_device):
            result=self.run_capture("slot",1,15,peer)
        self.assertEqual(result["rows"][0]["place"],"U1-15")
        self.assertEqual(t5.read_json(cfg)["input"],"Take 5 MIDI 3")
        self.assertTrue(set(peer.sent)<={bytes(take5.INQUIRY),bytes(take5.REQ_EDIT),bytes(take5.req_program(1,15))})
        with patch.object(t5,"list_take5") as scan:
            self.run_capture("slot",1,15)
            scan.assert_not_called() # The actual saved-port check is in read_device.

    def test_capture_recovery_blocks_even_first_time_discovery(self):
        (t5.location(self.dest)/"take5.json").unlink()
        t5.atomic_json(t5.location(self.dest)/"take5-recovery.json",{"schema":1})
        with patch.object(t5,"list_take5") as scan:
            with self.assertRaisesRegex(lib.LibraryError,"Recover the original edit buffer"):
                self.run_capture("slot",1,15)
            scan.assert_not_called()
        self.assertEqual(backup.catalog(self.dest)["captures"],[])

    def test_missing_or_wrong_slot_never_publishes_partial(self):
        for peer in [FakeTake5(self.original,missing=(1,2)),FakeTake5(self.original,wrong_slot=(1,2))]:
            with self.assertRaisesRegex(lib.LibraryError,"U1-02"):
                self.run_capture("bank",1,None,peer)
            self.assertEqual(backup.catalog(self.dest)["captures"],[])
            self.assertEqual(peer.current,self.original)

    def test_gate_requests_only_selected_slot_and_identity(self):
        peer=FakeTake5(self.original,no_identity=True)
        device=backup.ReadOnlyDevice(peer,[(1,1)])
        with self.assertRaises(lib.LibraryError):
            device.request(take5.req_program(1,1),lambda _:True)
        self.assertIsNone(device.request(take5.INQUIRY,lambda _:True))
        with self.assertRaises(lib.LibraryError):
            device.request(take5.REQ_EDIT,lambda _:True)
        peer.no_identity=False
        self.assertIsNotNone(device.request(take5.INQUIRY,lambda _:True))
        for msg in [take5.req_program(1,2),take5.req_program(17,1),program(1,1),[0x90,60,70]]:
            with self.assertRaises(lib.LibraryError):
                device.request(msg,lambda _:True)
        for msg in [program(1,1),self.original,[0x90,60,70],take5.req_program(1,1)]:
            with self.assertRaises(lib.LibraryError):
                device.send(msg)
        self.assertIsNotNone(device.request(take5.req_program(1,1),lambda _:True))

    def test_corrupt_archive_and_path_are_rejected(self):
        res=self.run_capture("slot",1,1)
        path=Path(res["path"])
        with zipfile.ZipFile(path) as z:
            manifest=z.read("manifest.json")
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("manifest.json",manifest)
            z.writestr("U01.syx",program(1,2))
        with self.assertRaises(lib.LibraryError):
            backup.handle(self.dest,"presets_midi_backup_detail",{"name":path.name})
        with self.assertRaises(lib.LibraryError):
            backup.handle(self.dest,"presets_midi_backup_detail",{"name":"../other.zip"})

    def test_exact_library_match_does_not_change_snapshot_or_source(self):
        source=self.root/"v1"/"patches.db"
        lib.synthetic_index(source,1)
        p=backup.parse_program(program(1,1),1,1)
        with closing(sqlite3.connect(source)) as con:
            con.execute("UPDATE patch SET hash=?,data=? WHERE id=1",(p.sound_hash,p.data));con.commit()
        lib.import_index(source,self.dest)
        digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
        before=(digest(source),digest(self.dest))
        result=self.run_capture("bank",1,None)
        self.assertTrue(result["rows"][0]["inLibrary"])
        self.assertFalse(result["rows"][1]["inLibrary"])
        self.assertEqual(before,(digest(source),digest(self.dest)))

    def configure_drive(self):
        studio=self.root/"Studio"
        take5_dir=studio/"Patches"/"Take 5"
        (take5_dir/"Sources").mkdir(parents=True,exist_ok=True)
        (take5_dir/"Backups").mkdir(exist_ok=True)
        t5.atomic_json(self.root/"StudioManager"/"settings.json",{"studio_root":str(studio)})
        return take5_dir/"Backups"/"Studio Manager V2"

    def test_automatic_drive_copy_and_catalog(self):
        target=self.configure_drive()
        result=self.run_capture("bank",1,None)
        path=Path(result["path"]); remote=target/path.name
        self.assertEqual(result["delivery"]["state"],"copied")
        self.assertEqual(path.read_bytes(),remote.read_bytes())
        self.assertEqual(backup.verify_archive(path),backup.verify_archive(remote))
        self.assertEqual(len(backup.catalog(self.dest)["captures"]),1)
        path.unlink() # Synthetic only: verify a remote-only existing backup is visible.
        self.assertEqual(backup.handle(self.dest,"presets_midi_backup_detail",{"name":path.name})["delivery"]["state"],"copied")
        self.assertEqual(backup.catalog(self.dest)["localCount"],0)

    def test_migrate_old_backups_idempotently_and_conflict(self):
        result=self.run_capture("slot",1,1)
        path=Path(result["path"]); original=path.read_bytes()
        self.assertEqual(result["delivery"]["state"],"local")
        target=self.configure_drive()
        with patch.object(t5.hub,"Device",side_effect=AssertionError("No MIDI")):
            self.assertEqual(backup.sync_saved(self.dest),{"copied":1,"already":0,"failed":[]})
            self.assertEqual(backup.sync_saved(self.dest),{"copied":0,"already":1,"failed":[]})
            remote=target/path.name
            self.assertEqual(remote.read_bytes(),original)
            remote.write_bytes(b"conflict")
            result=backup.sync_saved(self.dest)
            self.assertEqual((result["copied"],result["already"],len(result["failed"])),(0,0,1))
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(remote.read_bytes(),b"conflict")
            self.assertEqual(backup.handle(self.dest,"presets_midi_backup_detail",{"name":path.name})["delivery"]["state"],"conflict")

    def test_invalid_archive_is_not_copied_and_offline_keeps_local(self):
        target=self.configure_drive()
        with patch.object(backup.drive,"copy_verified",side_effect=OSError("offline")):
            result=self.run_capture("slot",1,1)
        path=Path(result["path"])
        self.assertIn("offline",result["delivery"]["message"])
        self.assertEqual(backup.verify_archive(path)["count"],1)
        path.write_bytes(b"bad zip")
        self.assertEqual(len(backup.sync_saved(self.dest)["failed"]),1)
        self.assertFalse((target/path.name).exists())

    def test_snapshot_root_fallback(self):
        studio=self.root/"Studio"
        root=studio/"Patches"
        (root/"Take 5"/"Sources").mkdir(parents=True)
        (root/"Take 5"/"Backups").mkdir()
        source=self.root/"v1"/"patches.db"
        lib.synthetic_index(source,1)
        with closing(sqlite3.connect(source)) as con:
            con.execute("INSERT OR REPLACE INTO setting VALUES('library_root',?)",(str(root),));con.commit()
        lib.import_index(source,self.dest)
        before=(source.read_bytes(),self.dest.read_bytes())
        self.assertEqual(self.run_capture("slot",1,1)["delivery"]["state"],"copied")
        self.assertEqual(before,(source.read_bytes(),self.dest.read_bytes()))

    def test_no_auto_hardware_and_invalid_scope(self):
        with patch.object(t5.hub,"Device",side_effect=AssertionError("No MIDI")):
            self.assertEqual(backup.catalog(self.dest)["captures"],[])
            with self.assertRaises(lib.LibraryError):
                backup.capture(self.dest,{"closed":False,"scope":"user","bank":None,"slot":None})
            with self.assertRaises(lib.LibraryError):
                self.run_capture("user",17,1)
        t5.atomic_json(t5.location(self.dest)/"take5-recovery.json",{"schema":1})
        with self.assertRaisesRegex(lib.LibraryError,"Recover"):
            self.run_capture("slot",1,1)
