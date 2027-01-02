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

    def arrange(self,action,source,target=None):
        return restore.arrange_preview(self.dest,{"closed":True,"action":action,"source":list(source),
            "target":list(target) if target else None},lambda *_:None)

    def test_cross_bank_swap_move_delete_and_pair_rollback(self):
        src,dst=(16,16),(2,5)
        a,b=program(*src),program(*dst)
        plan=self.arrange("swap",src,dst)
        self.assertEqual(self.peer.writes,[])
        archive=backup.archive_path(self.dest,plan["rollbackName"])
        self.assertEqual(backup.verify_archive(archive)["count"],2)
        self.assertEqual(archive.read_bytes(),(backup.drive.target(self.dest)/archive.name).read_bytes())
        self.assertEqual(self.apply(plan)["changed"],2)
        self.assertEqual(self.peer.stored[src],take5.program_to(b,*src))
        self.assertEqual(self.peer.stored[dst],take5.program_to(a,*dst))
        move=self.arrange("move",src,dst)
        self.assertEqual(move["rows"][1]["incoming"],"Basic Program")
        self.assertEqual(self.apply(move)["changed"],2)
        self.assertEqual(self.peer.writes[-2:],[dst,src])
        self.assertEqual(self.peer.stored[dst],b)
        self.assertEqual(self.peer.stored[src],restore.basic_program(*src))
        delete=self.arrange("delete",dst)
        self.assertEqual(self.apply(delete)["changed"],1)
        self.assertEqual(self.peer.stored[dst],restore.basic_program(*dst))
        self.assertEqual(self.apply(self.arrange("delete",dst))["changed"],0)
        self.assertEqual(self.peer.current,self.peer.original)

    def test_arrange_factory_same_slot_stale_and_interrupted(self):
        for action,src,dst in (("swap",(1,1),(17,1)),("move",(17,1),(1,1)),("delete",(17,1),None),("swap",(2,1),(2,1))):
            with self.assertRaises(lib.LibraryError):
                self.arrange(action,src,dst)
        self.assertEqual(self.peer.writes,[])
        plan=self.arrange("swap",(2,2),(1,1))
        self.peer.stored[2,2]=restore.basic_program(2,2)
        with self.assertRaisesRegex(lib.LibraryError,"changed after preview"):
            self.apply(plan)
        self.assertEqual(self.peer.writes,[])
        self.peer.stored[2,2]=program(2,2)
        plan=self.arrange("move",(2,2),(1,1))
        self.peer.fail_at=(2,2)
        with self.assertRaisesRegex(lib.LibraryError,"Restore stopped"):
            self.apply(plan)
        self.assertTrue(restore.status(self.dest)["pending"])
        self.peer.fail_at=None
        self.apply(self.recovery())
        self.assertEqual(self.peer.stored[1,1],program(1,1))
        self.assertEqual(self.peer.stored[2,2],program(2,2))
        self.assertFalse(restore.status(self.dest)["pending"])

    def test_swap_delayed_readback_and_known_panel_reload(self):
        source,target=(5,13),(2,13)
        original_a,original_b=program(*source),program(*target)
        self.peer.reload_edit_at=target
        self.peer.delayed_at=target
        self.peer.delay_reads=2
        plan=self.arrange("swap",source,target)
        self.assertEqual(self.apply(plan)["changed"],2)
        self.assertEqual(self.peer.writes,[target,source])
        self.assertEqual(self.peer.current,self.peer.original)
        self.assertEqual(self.peer.stored[target],take5.program_to(original_a,*target))
        self.assertEqual(self.peer.stored[source],take5.program_to(original_b,*source))
        status=t5.status(self.dest)
        self.assertFalse(status["recoveryPending"] or status["slotRecoveryPending"])
        self.assertEqual(status["slotResult"]["operation"],"swap")
        self.assertEqual([r["place"] for r in status["slotResult"]["rows"]],["U2-13","U5-13"])
        self.assertIn(self.peer.original,self.peer.sent)

    def test_padding_only_readback_still_verifies_full_program(self):
        self.peer.padding_at=(2,13)
        plan=self.arrange("swap",(5,13),(2,13))
        self.assertEqual(self.apply(plan)["changed"],2)
        self.assertEqual(self.peer.writes,[(2,13),(5,13)])
        expected=take5.program_to(program(5,13),2,13)
        actual=self.peer.stored[2,13]
        self.assertNotEqual(actual,expected)
        self.assertTrue(restore.program_matches(actual,expected,2,13))
        self.assertFalse(restore.program_matches(actual,expected,5,13))
        # Changing a real parameter, not padding, is not accepted.
        different=bytearray(actual);different[10]^=1
        self.assertFalse(restore.program_matches(bytes(different),expected,2,13))

    def test_failed_swap_and_no_write_recovery_receipt_survives_new_status(self):
        self.peer.mismatch_at=(2,13)
        plan=self.arrange("swap",(5,13),(2,13))
        with self.assertRaisesRegex(lib.LibraryError,"original preset is still stored"):
            self.apply(plan)
        state=t5.status(self.dest)
        self.assertTrue(state["slotRecoveryPending"])
        self.assertIn("U2-13",state["slotFailure"])
        self.assertEqual(self.peer.writes,[(2,13)])
        self.peer.mismatch_at=None
        plan=self.recovery()
        self.assertEqual(self.apply(plan)["changed"],0)
        state=t5.status(self.dest)
        self.assertFalse(state["slotRecoveryPending"])
        self.assertIsNone(state["slotFailure"])
        self.assertEqual(state["slotResult"]["operation"],"recovery")
        self.assertEqual(state["slotResult"]["changed"],0)
        self.assertEqual(state["slotResult"]["unchanged"],1)
        self.assertEqual(state["slotResult"]["rows"],[{"place":"U2-13","name":"Synthetic 2-13"}])
        self.assertEqual(self.peer.writes,[(2,13)])

    def test_failed_original_edit_restoration_keeps_both_journals(self):
        self.peer.reload_edit_at=(2,13)
        self.peer.restore_fail=True
        plan=self.arrange("swap",(5,13),(2,13))
        with self.assertRaises(lib.LibraryError):
            self.apply(plan)
        self.assertEqual(self.peer.writes,[(2,13)])
        self.assertTrue(t5.status(self.dest)["slotRecoveryPending"])
        self.assertTrue(t5.status(self.dest)["recoveryPending"])
        self.assertIsNone(t5.status(self.dest)["slotResult"])
        self.assertTrue(restore.edit_path(self.dest).exists())
        with self.assertRaisesRegex(lib.LibraryError,"edit buffer"):
            self.recovery()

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

    def test_first_restore_discovers_only_unique_verified_midi_pair(self):
        cfg_path=t5.location(self.dest)/"take5.json"
        cfg_path.unlink()
        # Missing/ambiguous ports never reach the read-only identity check.
        for ports in ({"inputs":[],"outputs":[]},
                      {"inputs":["A","B"],"outputs":["C"]}):
            with patch.object(t5,"list_take5",return_value=ports),patch.object(t5,"check") as check:
                with self.assertRaisesRegex(lib.LibraryError,"USB MIDI"):
                    self.preview()
                check.assert_not_called()
        self.assertFalse(cfg_path.exists())
        self.assertFalse(restore.plan_path(self.dest).exists())
        self.assertEqual(self.peer.writes,[])
        @contextmanager
        def check_device(i,o):
            self.assertEqual((i,o),("Synthetic in","Synthetic out"))
            drv=take5.Take5(t5.EditOnlyDevice(self.peer))
            pre=drv.preflight()
            self.assertTrue(pre.ok)
            yield drv,pre
        with patch.object(t5,"list_take5",return_value={"inputs":["Synthetic in"],"outputs":["Synthetic out"]}),patch.object(t5,"device_for",check_device):
            plan=self.preview()
        self.assertEqual(t5.read_json(cfg_path)["input"],"Synthetic in")
        self.assertEqual(self.peer.writes,[])
        # Saved ports are used as-is, never silently replaced, and the
        # actual restore device check still runs for each operation.
        with patch.object(t5,"list_take5") as scan:
            self.assertEqual(restore.configured(self.dest,discover=True)["output"],"Synthetic out")
            scan.assert_not_called()
        self.assertEqual(self.apply(plan)["changed"],1)

    def test_drive_preflight_blocks_before_midi_and_rechecks_on_retry(self):
        with patch.object(backup.drive,"target",side_effect=lib.LibraryError("Studio Drive folder unavailable")),patch.object(restore,"device_for") as device:
            with self.assertRaisesRegex(lib.LibraryError,"Drive folder unavailable"):
                self.preview()
            device.assert_not_called()
        self.assertEqual(self.peer.writes,[])
        self.assertFalse(restore.plan_path(self.dest).exists())
        self.assertEqual(self.preview()["changed"],1)
        self.assertEqual(self.peer.writes,[])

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
