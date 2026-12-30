"""Synthetic-only restore tests. Never open a real MIDI port or Drive path."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import take5_backup as backup
import take5_preview as t5
import take5_restore as restore
import preset_library as lib
from sm.patches.drivers import take5
from take5_synthetic import StoredPeer,dump,program


class RestoreTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.dest=self.root/"v2"/"presets"/"snapshot.db"
        studio=self.root/"Studio"
        (studio/"Patches"/"Take 5"/"Sources").mkdir(parents=True)
        (studio/"Patches"/"Take 5"/"Backups").mkdir()
        t5.atomic_json(self.root/"StudioManager"/"settings.json",{"studio_root":str(studio)})
        t5.atomic_json(t5.location(self.dest)/"take5.json",{"input":"Synthetic in","output":"Synthetic out"})
        self.peer=StoredPeer(dump("Original"))
        self.path,_=backup.save_archive(self.dest,"bank",1,None,[(1,s,program(1,s)) for s in range(1,17)],"2.1.0")
        @contextmanager
        def device(cfg,selected):
            drv=take5.Take5(restore.WriteGate(self.peer,selected))
            pre=drv.preflight()
            assert pre.ok
            yield drv,pre
        for p in [patch.object(t5,"guard"),patch.object(restore,"device_for",device),patch("time.sleep",return_value=None)]:
            p.start();self.addCleanup(p.stop)

    def preview(self,scope="slot",bank=2,slot=1,source_slot=1):
        body={"closed":True,"name":self.path.name,"scope":scope,"sourceBank":1,"sourceSlot":source_slot if scope=="slot" else None,
              "targetBank":bank,"targetSlot":slot if scope=="slot" else None}
        return restore.preview(self.dest,body,lambda *_:None)

    def apply(self,plan,confirm=True):
        return restore.apply(self.dest,{"closed":True,"token":plan["token"],"confirm":confirm},lambda *_:None)

    def recovery(self):
        return restore.recovery_preview(self.dest,{"closed":True},lambda *_:None)

    def test_preview_slot_and_confirmed_restore(self):
        plan=self.preview()
        self.assertEqual(plan["changed"],1)
        self.assertEqual((plan["rows"][0]["current"],plan["rows"][0]["incoming"]),("Synthetic 2-1","Synthetic 1-1"))
        self.assertEqual(self.peer.writes,[])
        rollback=backup.archive_path(self.dest,plan["rollbackName"])
        self.assertEqual(backup.verify_archive(rollback)["count"],1)
        self.assertEqual(rollback.read_bytes(),(backup.drive.target(self.dest)/rollback.name).read_bytes())
        with self.assertRaises(lib.LibraryError):
            self.apply(plan,False)
        self.assertEqual(self.peer.writes,[])
        self.assertEqual(self.apply(plan)["changed"],1)
        self.assertEqual(self.peer.writes,[(2,1)])
        self.assertEqual(self.peer.stored[2,1],take5.program_to(program(1,1),2,1))
        self.assertEqual(self.peer.current,self.peer.original)
        self.assertFalse(restore.status(self.dest)["pending"])
        with self.assertRaises(lib.LibraryError):
            self.apply(plan)

    def test_complete_bank_u16_and_factory_block(self):
        with self.assertRaises(lib.LibraryError):
            self.preview("bank",17,None)
        self.assertEqual(self.peer.writes,[])
        plan=self.preview("bank",16,None)
        self.assertEqual(plan["changed"],16)
        self.assertEqual(self.apply(plan)["changed"],16)
        self.assertEqual(self.peer.writes,[(16,s) for s in range(1,17)])
        self.assertEqual(self.peer.stored[16,16],take5.program_to(program(1,16),16,16))

    def test_identical_and_stale_preview(self):
        self.assertEqual(self.apply(self.preview(bank=1))["changed"],0)
        self.assertEqual(self.peer.writes,[])
        plan=self.preview("bank",2,None)
        self.peer.stored[2,9]=take5.program_to(program(3,9),2,9)
        with self.assertRaisesRegex(lib.LibraryError,"changed after preview"):
            self.apply(plan)
        self.assertEqual(self.peer.writes,[])
        self.assertFalse(restore.status(self.dest)["pending"])

    def test_missing_drive_copy_or_source_blocks_writes(self):
        plan=self.preview()
        remote=backup.drive.target(self.dest)/plan["rollbackName"]
        remote.unlink()
        with self.assertRaises((OSError,lib.LibraryError)):
            self.apply(plan)
        self.assertEqual(self.peer.writes,[])
        with patch.object(backup.drive,"copy_verified",side_effect=OSError("offline")):
            with self.assertRaisesRegex(lib.LibraryError,"No presets were written"):
                self.preview()
        self.assertEqual(self.peer.writes,[])
        plan=self.preview()
        self.path.write_bytes(b"invalid")
        with self.assertRaisesRegex(lib.LibraryError,"changed"):
            self.apply(plan)
        self.assertEqual(self.peer.writes,[])

    def test_interruption_and_recovery_only_attempted_slots(self):
        plan=self.preview("bank",2,None)
        self.peer.fail_at=(2,3)
        with self.assertRaisesRegex(lib.LibraryError,"2 of 16"):
            self.apply(plan)
        self.assertEqual(self.peer.writes,[(2,1),(2,2),(2,3)])
        self.assertTrue(restore.status(self.dest)["pending"])
        self.assertEqual(restore.status(self.dest)["attempted"],3)
        self.assertFalse(restore.edit_path(self.dest).exists())
        with self.assertRaises(lib.LibraryError):
            self.preview("slot",3)
        self.peer.fail_at=None
        # Simulate losing the original incoming archive after failure: the
        # separately protected rollback must still be sufficient.
        self.path.unlink()
        self.peer.stored[2,16]=take5.program_to(program(3,16),2,16)
        recovery=self.recovery()
        self.assertEqual(len(recovery["rows"]),3)
        self.assertEqual(recovery["changed"],2)
        self.assertEqual(self.apply(recovery)["changed"],2)
        self.assertEqual(self.peer.writes,[(2,1),(2,2),(2,3),(2,1),(2,2)])
        self.assertEqual(self.peer.stored[2,1],program(2,1))
        self.assertEqual(self.peer.stored[2,16],take5.program_to(program(3,16),2,16))
        self.assertFalse(restore.status(self.dest)["pending"])

    def test_mismatch_and_changed_edit_stop_before_next_write(self):
        plan=self.preview("bank",2,None)
        self.peer.mismatch_at=(2,1)
        with self.assertRaisesRegex(lib.LibraryError,"0 of 16"):
            self.apply(plan)
        self.assertEqual(self.peer.writes,[(2,1)])
        self.peer.mismatch_at=None
        self.assertEqual(self.apply(self.recovery())["changed"],0)
        self.peer.change_edit_at=(2,2)
        plan=self.preview("bank",2,None)
        with self.assertRaisesRegex(lib.LibraryError,"1 of 16"):
            self.apply(plan)
        self.assertTrue(restore.edit_path(self.dest).exists())
        self.assertTrue(restore.status(self.dest)["pending"])
        with self.assertRaisesRegex(lib.LibraryError,"edit buffer"):
            self.recovery()

    def test_gate_refuses_unplanned_midi_and_requires_matching_read(self):
        peer=self.peer;gate=restore.WriteGate(peer,[(2,1)])
        drv=take5.Take5(gate);self.assertTrue(drv.preflight().ok)
        old=program(2,1);new=take5.program_to(program(1,1),2,1)
        with self.assertRaises(lib.LibraryError):gate.send(new)
        gate.arm(2,1,old,new)
        with self.assertRaises(lib.LibraryError):gate.send(new)
        drv.read_program(2,1)
        for message in [program(3,1),take5.edit_from(new),bytes([0x90,60,70]),new[:-1]+b"\x00"]:
            with self.assertRaises(lib.LibraryError):gate.send(message)
        gate.send(new)
        with self.assertRaises(lib.LibraryError):gate.send(new)
        self.assertEqual(peer.writes,[(2,1)])


if __name__=="__main__":
    unittest.main()
