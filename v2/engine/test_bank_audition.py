"""No real device: assert exact allowed wire messages, cleanup, recovery gates."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import bank_audition as aud
import take5_preview as t5
from take5_synthetic import StoredPeer,program,dump
from sm.patches.drivers import take5

class BankAuditionTest(unittest.TestCase):
    def setup_peer(self, bank=1, slot=1):
        peer=StoredPeer(dump("Original"))
        gate=aud.SlotAuditionDevice(peer,(bank,slot))
        drv=take5.Take5(gate)
        pre=drv.preflight()
        self.assertTrue(pre.ok)
        return peer,drv,pre

    def test_sound_selection_leaves_panel_and_no_settings_writes(self):
        for b,s in ((1,1),(8,16),(9,1),(16,16),(17,1),(32,16)):
            with self.subTest(bank=b,slot=s):
                peer,drv,pre=self.setup_peer(b,s)
                start=len(peer.sent)
                result=aud.audition_with_driver(drv,pre,b,s,"sound",wait=lambda _:None)
                wire=peer.sent[start:]
                self.assertEqual(wire,[bytes(take5.req_program(b,s)),bytes([0xbf,32,b-1]),bytes([0xcf,s-1]),bytes(take5.REQ_EDIT),bytes([0x9f,60,70]),bytes([0x8f,60,0])])
                self.assertEqual(peer.current,take5.edit_from(program(b,s)))
                self.assertEqual(peer.program_selected,(b,s))
                self.assertEqual(peer.writes,[])
                self.assertEqual(result["mode"],"sound")

    def test_sequence_exact_transport_and_duration(self):
        peer,drv,pre=self.setup_peer(32,16)
        start=len(peer.sent)
        now=[0.0]
        def wait(seconds): now[0]+=seconds
        aud.audition_with_driver(drv,pre,32,16,"sequence",wait=wait,clock=lambda:now[0])
        wire=peer.sent[start:]
        self.assertEqual(wire[:4],[bytes(take5.req_program(32,16)),bytes([0xbf,32,31]),bytes([0xcf,15]),bytes(take5.REQ_EDIT)])
        self.assertEqual(wire[4:],[b"\xfa"]+[b"\xf8"]*144+[b"\xfc"])
        self.assertAlmostEqual(now[0],aud.SELECT_SETTLE+3)
        self.assertFalse(peer.transport_running)
        self.assertEqual(peer.writes,[])

    def test_ignored_selection_never_plays(self):
        peer,drv,pre=self.setup_peer(2,1)
        peer.ignore_program_change=True
        with self.assertRaisesRegex(t5.lib.LibraryError,"No audition was played"):
            aud.audition_with_driver(drv,pre,2,1,"sequence",wait=lambda _:None)
        self.assertNotIn(b"\xfa",peer.sent)
        self.assertEqual(peer.current,peer.original)
        self.assertFalse(peer.writes)

    def test_cleanup_when_timing_interrupted(self):
        for mode,end in (("sound",bytes([0x8f,60,0])),("sequence",b"\xfc")):
            peer,drv,pre=self.setup_peer()
            calls=[0]
            def wait(_):
                calls[0]+=1
                if calls[0]>1:raise OSError("interrupted")
            with self.assertRaises(OSError):
                aud.audition_with_driver(drv,pre,1,1,mode,wait=wait)
            self.assertEqual(peer.sent[-1],end)
            self.assertFalse(peer.transport_running)

    def test_gate_never_accepts_edit_store_other_program_or_global_control(self):
        peer,drv,pre=self.setup_peer(1,1)
        drv.dev.arm(15,0,0,"sound")
        for msg in (program(1,1),dump("Edit"),bytes([0xbf,64,0]),bytes([0xbf,123,0]),bytes([0xbf,32,1]),bytes([0xcf,1]),b"\xfa",b"\xf8",b"\xfc",bytes([0x90,60,70])):
            with self.subTest(msg=msg[:5]),self.assertRaises(t5.lib.LibraryError):
                drv.dev.send(msg)
        self.assertFalse(peer.writes)
        self.assertEqual(peer.current,peer.original)

    def test_pending_recovery_and_sequence_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"v2/presets/snapshot.db"
            body={"closed":True,"bank":1,"slot":1,"mode":"sequence","sequenceReady":False}
            with patch.object(t5,"guard"),patch.object(t5,"configured_ports",side_effect=AssertionError("No MIDI before guard")):
                with self.assertRaisesRegex(t5.lib.LibraryError,"Confirm"):
                    aud.audition(dest,body)
                body["sequenceReady"]=True
                for journal in ("take5-recovery.json","take5-slot-recovery.json"):
                    p=t5.location(dest)/journal
                    p.parent.mkdir(parents=True,exist_ok=True)
                    p.write_text("preserve")
                    with self.assertRaisesRegex(t5.lib.LibraryError,"Resolve pending"):
                        aud.audition(dest,body)
                    self.assertEqual(p.read_text(),"preserve")
                    p.unlink()

    def test_old_firmware_addresses(self):
        self.assertEqual(aud.take5_selection(17,16,"1.1.0"),(8,15))
        with self.assertRaises(t5.lib.LibraryError):
            aud.take5_selection(9,1,"1.1.0")
