"""Exercise the real React workspace with a synthetic V1 index and CLI-backed mock IPC.

No actual Windows folders or devices are touched. The Tauri command itself is
verified by the separate native self-test in CI.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sqlite3
import wave
import sys
import tempfile
from contextlib import contextmanager
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT.parent)]
from preset_library import synthetic_index, add_synthetic_packs
import take5_backup as backup
from take5_synthetic import program,StoredPeer,dump
import take5_restore as restore
import take5_preview as t5
import bank_audition as bank_aud
from sm.patches.drivers import take5

with tempfile.TemporaryDirectory(prefix="studio-presets-browser-") as temp:
    base = Path(temp)
    source = base / "StudioManager" / "patches.db"
    synthetic_index(source, 205)
    add_synthetic_packs(source)
    patches=base/"Studio"/"Patches"
    (patches/"Take 5"/"Sources").mkdir(parents=True)
    (patches/"Take 5"/"Backups").mkdir()
    recordings=patches/"recordings"
    recordings.mkdir()
    preview=recordings/"synthetic.wav"
    with wave.open(str(preview),"wb") as w:
        w.setparams((1,2,8000,0,"NONE","not compressed"))
        w.writeframes(b"\0\0"*8000)
    with sqlite3.connect(source) as con:
        con.execute("INSERT INTO setting VALUES('library_root',?)",(str(patches),))
        con.execute("INSERT INTO preview VALUES('demo-0000',?,'pack demo')",(str(preview),))
    con.close()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    env = dict(os.environ, LOCALAPPDATA=temp)
    calls = []
    midi = {"settings":None,"recoveryPending":False}
    fail_next = [False]
    midi_calls = []
    backup_dest=base/"com.nigeltx.studiomanagerv2preview"/"presets"/"snapshot.db"
    fail_capture=[False]
    detected_ports={"inputs":["Synthetic Take 5 In"],"outputs":["Synthetic Take 5 Out"]}
    stored_peer=StoredPeer(dump("Original"))

    @contextmanager
    def restore_device(cfg,selected):
        driver=take5.Take5(restore.WriteGate(stored_peer,selected))
        pre=driver.preflight()
        assert pre.ok
        yield driver,pre


    @contextmanager
    def read_device(i,o,selected):
        assert (i,o)==("Synthetic Take 5 In","Synthetic Take 5 Out")
        driver=take5.Take5(backup.ReadOnlyDevice(stored_peer,selected))
        pre=driver.preflight()
        assert pre.ok
        yield driver,pre

    def synthetic_check(dest,body):
        assert body["closed"] is True
        assert body["input"]=="Synthetic Take 5 In" and body["output"]=="Synthetic Take 5 Out"
        midi["settings"]={"input":body["input"],"output":body["output"],"channel":16,"osVersion":"2.1.0","checkedAt":1234567890,"currentSound":"Synthetic original","messages":[]}
        t5.atomic_json(t5.location(dest)/"take5.json",midi["settings"])
        return midi

    def mock_invoke(cmd, args):
        if cmd == "update_check":
            return {"ok":True,"value":{"available":False,"current":"0.6.3"}}
        if cmd == "fixture_snapshot":
            return json.loads((ROOT/"src"/"fixtures.json").read_text())
        if cmd in ("open_take5_backup_folder","open_take5_drive_folder"):
            return {"ok":True,"value":None}
        assert cmd == "presets_request"
        op = args["operation"]
        calls.append(op)
        # Browser tests use a synthetic MIDI IPC peer, never rtmidi/hardware.
        if op.startswith("midi_"):
            body=args.get("request")
            midi_calls.append((op,body))
            if op=="midi_status":
                state=t5.status(backup_dest)
                midi["slotRecoveryPending"]=state["slotRecoveryPending"]
                midi["slotResult"]=state["slotResult"];midi["slotFailure"]=state["slotFailure"]
                return {"ok":True,"value":midi}
            if op=="midi_slot_audition":
                assert body["closed"] is True
                @contextmanager
                def audition_device(i,o,selected):
                    gate=bank_aud.SlotAuditionDevice(stored_peer,selected)
                    drv=take5.Take5(gate)
                    pre=drv.preflight();assert pre.ok
                    gate.channel=drv.channel-1
                    yield drv,pre
                with patch.object(t5,"guard"),patch.object(bank_aud,"device_for",audition_device):
                    return {"ok":True,"value":t5.audition_slot(backup_dest,body)}
            if op=="midi_slot_restore_status":
                assert body is None
                return {"ok":True,"value":restore.status(backup_dest)}
            if op in ("midi_slot_restore_preview","midi_slot_arrange_preview","midi_slot_recovery_preview","midi_slot_restore_apply"):
                assert body["closed"] is True
                with patch.object(t5,"guard"),patch.object(restore,"device_for",restore_device),patch.object(t5,"list_take5",return_value=detected_ports),patch.object(t5,"check",synthetic_check):
                    try:
                        return {"ok":True,"value":restore.handle(backup_dest,"presets_"+op,body)}
                    except backup.lib.LibraryError as e:
                        return {"ok":False,"error":str(e)}
            if op=="midi_catalog":
                return {"ok":True,"value":backup.catalog(backup_dest)}
            if op=="midi_backup_sync":
                assert body is None
                return {"ok":True,"value":backup.sync_saved(backup_dest)}
            if op=="midi_backup_detail":
                return {"ok":True,"value":backup.handle(backup_dest,"presets_midi_backup_detail",body)}
            assert body["closed"] is True
            if op=="midi_capture":
                if fail_capture[0]:
                    fail_capture[0]=False
                    stored_peer.missing=(1,1)
                with patch.object(t5,"guard"),patch.object(backup,"read_device",read_device),patch.object(t5,"list_take5",return_value=detected_ports),patch.object(t5,"check",synthetic_check):
                    try:
                        return {"ok":True,"value":backup.capture(backup_dest,body)}
                    except backup.lib.LibraryError as e:
                        return {"ok":False,"error":str(e)}
                    finally:
                        stored_peer.missing=None
            if op=="midi_ports":
                return {"ok":True,"value":detected_ports}
            if op=="midi_check":
                return {"ok":True,"value":synthetic_check(backup_dest,body)}
            if op=="midi_audition":
                assert body["key"]=="demo-0000" and body["phrase"]=="single" and body["velocity"]==70
                if fail_next[0]:
                    midi["recoveryPending"]=True
                    return {"ok":False,"error":"Synthetic failed restore; recover original sound"}
                return {"ok":True,"value":{"restored":True,"message":"Preview played; original edit buffer restored and verified."}}
            if op=="midi_restore":
                assert body["confirm"] is True
                midi["recoveryPending"]=False
                return {"ok":True,"value":{"restored":True,"message":"Original edit buffer restored and verified."}}
            raise AssertionError("Unexpected MIDI command")
        result = subprocess.run(
            [sys.executable, str(ROOT/"engine"/"fixture_engine.py"), "presets_"+op],
            input=json.dumps(args.get("request")) if args.get("request") is not None else "",
            text=True, capture_output=True, check=True, env=env, timeout=10)
        result = json.loads(result.stdout)
        return result

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),
                                      args=["--no-sandbox","--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width":1440,"height":900},device_scale_factor=1)
        errors = []
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.expose_function("mockInvoke",mock_invoke)
        page.add_init_script("""window.__TAURI_INTERNALS__={invoke:async (cmd,args={})=>{
          const r=await window.mockInvoke(cmd,args); if(cmd==="fixture_snapshot")return r;
          if(!r.ok)throw new Error(r.error); return r.value;
        }}""")
        page.goto((ROOT/"dist/index.html").as_uri())
        expect(page.get_by_text("Native studio engine online")).to_be_visible(timeout=10000)
        page.get_by_role("button",name="Presets —").click()
        expect(page.get_by_role("button",name="Load V1 presets")).to_be_enabled()
        assert "import" not in calls
        page.get_by_role("button",name="Load V1 presets").click()
        # The bank map is now the default. It does not open MIDI on mount.
        grid=page.get_by_role("table",name="Sequential Take 5 user bank map")
        expect(grid).to_be_visible(timeout=15000)
        expect(grid.locator("tbody tr")).to_have_count(16)
        expect(grid.locator("tbody button")).to_have_count(256)
        expect(grid.get_by_role("button",name="U1-01 · Test bass 0000")).to_be_visible()
        expect(grid.get_by_role("button",name="U1-02 · Not read")).to_be_visible()
        grid.get_by_role("button",name="U1-01 · Test bass 0000").click()
        page.get_by_role("button",name="Library preset",exact=True).click()
        expect(page.get_by_text("1–1 of 1 matching presets")).to_be_visible(timeout=15000)
        page.get_by_role("button",name="Clear filters").click()
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible(timeout=15000)
        expect(page.get_by_role("heading",name="Test bass 0000")).to_be_visible()
        expect(page.get_by_text("Synthetic self-test metadata")).to_be_visible()
        expect(page.locator(".metadata-list").get_by_text("Demo crate",exact=True)).to_be_visible()
        assert all(op=="midi_status" for op,_ in midi_calls)
        page.get_by_role("button",name="Instrument connection").click()
        dlg=page.get_by_role("dialog",name="Take 5 instrument connection")
        expect(dlg).to_be_visible()
        expect(dlg.get_by_role("button",name="Find MIDI ports")).to_be_enabled()
        dlg.get_by_role("button",name="Find MIDI ports").click()
        expect(dlg.get_by_role("alert")).to_contain_text("Confirm V1")
        assert all(op=="midi_status" for op,_ in midi_calls)
        expect(dlg.get_by_role("button",name="Audition on Take 5")).to_be_disabled()
        dlg.get_by_role("checkbox",name="V1 and other MIDI applications are closed; the Take 5 is idle.").check()
        dlg.get_by_role("button",name="Find MIDI ports").click()
        expect(dlg.get_by_role("combobox",name="Take 5 MIDI input")).to_have_value("Synthetic Take 5 In")
        dlg.get_by_role("button",name="Check connection & save ports").click()
        expect(dlg.get_by_text("Take 5 verified",exact=True)).to_be_visible()
        dlg.get_by_role("button",name="Audition on Take 5").click()
        expect(dlg.get_by_text("Preview played; original edit buffer restored and verified.")).to_be_visible()
        fail_next[0]=True
        dlg.get_by_role("button",name="Audition on Take 5").click()
        expect(dlg.get_by_text("Original sound saved for recovery")).to_be_visible()
        expect(dlg.get_by_role("button",name="Audition on Take 5")).to_be_disabled()
        expect(dlg.get_by_role("button",name="Recover original sound")).to_be_disabled()
        dlg.get_by_role("checkbox",name="Restore the saved original edit buffer").check()
        dlg.get_by_role("button",name="Recover original sound").click()
        expect(dlg.get_by_text("Original edit buffer restored and verified.",exact=True)).to_be_visible()
        dlg.get_by_role("button",name="Close Take 5").click()
        page.get_by_role("button",name="Take 5 audition").click()
        expect(dlg.get_by_role("combobox",name="Take 5 MIDI input")).to_have_value("Synthetic Take 5 In")
        expect(dlg.get_by_role("button",name="Audition on Take 5")).to_be_disabled()
        dlg.get_by_role("button",name="Close Take 5").click()

        # Read-only capture UI: no automatic device reads, never sends into a
        # slot, allows factory-bank reads, and enumerates saved local archives.
        # Read directly even in a fresh session without saved ports. The
        # first click checks setup; nothing touches MIDI on mount.
        midi["settings"]=None
        (t5.location(backup_dest)/"take5.json").unlink()
        prior_reads=len([op for op,_ in midi_calls if op=="midi_capture"])
        page.get_by_role("button",name="Read & backup",exact=True).click()
        expect(dlg.get_by_role("heading",name="Read from Take 5")).to_be_visible()
        expect(dlg.get_by_role("button",name="Read slot")).to_be_enabled()
        expect(dlg.get_by_role("button",name="Read bank")).to_be_enabled()
        expect(dlg.get_by_role("button",name="Back up all user banks")).to_be_enabled()
        expect(dlg.get_by_role("checkbox",name="V1 and other MIDI applications are closed; the Take 5 is idle.")).to_have_count(0)
        assert len([op for op,_ in midi_calls if op=="midi_capture"])==prior_reads
        detected_ports["inputs"].append("Second Take 5")
        dlg.get_by_role("button",name="Read slot").click()
        expect(dlg.get_by_role("alert")).to_contain_text("multiple ports")
        expect(dlg.get_by_role("button",name="Open MIDI setup")).to_be_visible()
        assert not backup.catalog(backup_dest)["captures"]
        detected_ports["inputs"].pop()
        dlg.get_by_role("combobox",name="Take 5 read bank").select_option("17")
        dlg.get_by_role("combobox",name="Take 5 read slot").select_option("2")
        dlg.get_by_role("button",name="Read slot").click()
        expect(dlg.get_by_text("Backup verified and saved",exact=True)).to_be_visible()
        expect(dlg.get_by_role("cell",name="F1-02",exact=True)).to_be_visible()
        expect(dlg.get_by_text("Drive-folder copy verified.",exact=False)).to_be_visible()
        dlg.get_by_role("button",name="Read bank").click()
        expect(dlg.get_by_role("cell",name="F1-16",exact=True)).to_be_visible()
        expect(dlg.get_by_role("table").locator("tbody tr")).to_have_count(16)
        dlg.get_by_role("button",name="Back up all user banks").click()
        expect(dlg.get_by_text("256 slots",exact=False).first).to_be_visible(timeout=15000)
        expect(dlg.get_by_role("combobox",name="Captured bank filter").locator("option")).to_have_count(16,timeout=15000)
        dlg.get_by_role("combobox",name="Captured bank filter").select_option("16")
        expect(dlg.get_by_role("cell",name="U16-16",exact=True)).to_be_visible()
        if os.environ.get("TAKE5_BACKUP_SCREENSHOT"):
            page.screenshot(path=os.environ["TAKE5_BACKUP_SCREENSHOT"])
        fail_capture[0]=True
        dlg.get_by_role("combobox",name="Take 5 read bank").select_option("1")
        dlg.get_by_role("button",name="Read bank").click()
        expect(dlg.get_by_role("alert")).to_contain_text("no backup published")
        expect(dlg.get_by_text("Backup verified and saved",exact=True)).to_have_count(0)
        dlg.get_by_role("button",name="Close Take 5").click()
        page.get_by_role("button",name="Read & backup",exact=True).click()
        expect(dlg.get_by_role("combobox",name="Saved Take 5 backup").locator("option")).to_have_count(4)
        # Simulate a 0.5.0 local-only archive and verify retry without hardware.
        old,_=backup.save_archive(backup_dest,"slot",1,1,[(1,1,program(1,1))],"2.1.0")
        dlg.get_by_role("button",name="Refresh saved backups").click()
        expect(dlg.get_by_role("combobox",name="Saved Take 5 backup").locator("option")).to_have_count(5)
        dlg.get_by_role("button",name="Sync local backups").click()
        expect(dlg.get_by_text("1 copied · 3 already verified · 0 failed",exact=True)).to_be_visible()
        assert (backup.drive.target(backup_dest)/old.name).read_bytes()==old.read_bytes()
        dlg.get_by_role("button",name="Sync local backups").click()
        expect(dlg.get_by_text("0 copied · 4 already verified · 0 failed",exact=True)).to_be_visible()
        expect(dlg.get_by_role("button",name="Read slot")).to_be_enabled()
        # Restore is a separate explicit path. No auto write, no factory
        # options, U16-16 is a regular user slot in V2.
        dlg.get_by_role("combobox",name="Saved Take 5 backup").select_option(old.name)
        # Restore works directly without the separate manual-read checkbox.
        expect(dlg.get_by_role("checkbox",name="V1 and other MIDI applications are closed; the Take 5 is idle.")).to_have_count(0)
        expect(dlg.get_by_role("button",name="Restore",exact=True)).to_be_enabled()
        dlg.get_by_role("combobox",name="Take 5 restore destination bank").select_option("16")
        dlg.get_by_role("combobox",name="Take 5 restore destination slot").select_option("16")
        expect(dlg.get_by_role("combobox",name="Take 5 restore destination bank").locator("option")).to_have_count(16)
        # Simulate a Drive disconnect after the saved catalog was read.
        drive_parent=patches/"Take 5"/"Backups"
        offline=drive_parent.with_name("Backups-offline")
        drive_parent.rename(offline)
        dlg.get_by_role("button",name="Restore",exact=True).click()
        expect(dlg.locator(".restore-card").get_by_role("alert")).to_contain_text("Google Drive")
        assert stored_peer.writes==[]
        expect(dlg.get_by_role("button",name="Restore",exact=True)).to_be_enabled()
        drive_parent=offline.rename(drive_parent)
        # No saved ports: ambiguity gives a local setup action, never guesses.
        midi["settings"]=None
        (t5.location(backup_dest)/"take5.json").unlink()
        detected_ports["inputs"].append("Second Take 5")
        dlg.get_by_role("button",name="Restore",exact=True).click()
        expect(dlg.locator(".restore-card").get_by_role("alert")).to_contain_text("multiple ports")
        expect(dlg.get_by_role("button",name="Open MIDI setup")).to_be_visible()
        assert stored_peer.writes==[]
        detected_ports["inputs"].pop()
        # Retrying on the same screen detects the unique pair, saves settings,
        # and verifies the rollback without a separate scan/check interaction.
        dlg.get_by_role("button",name="Restore",exact=True).click()
        expect(dlg.get_by_role("heading",name="Review restore")).to_be_visible()
        expect(dlg.get_by_text("Rollback verified locally and in the Drive folder.")).to_be_visible()
        expect(dlg.locator(".restore-review").get_by_role("cell",name="U16-16",exact=True)).to_be_visible()
        expect(dlg.get_by_role("button",name="Confirm restore")).to_be_enabled()
        assert stored_peer.writes==[]
        # Cancel is harmless and removes the approval button; preview again.
        dlg.locator(".restore-review").get_by_role("button",name="Cancel").click()
        expect(dlg.get_by_role("button",name="Confirm restore")).to_have_count(0)
        assert stored_peer.writes==[]
        dlg.get_by_role("button",name="Restore",exact=True).click()
        expect(dlg.get_by_role("button",name="Confirm restore")).to_be_enabled()
        dlg.get_by_role("button",name="Confirm restore").click()
        expect(dlg.get_by_text("Restore verified. 1 written; 0 already identical.",exact=True)).to_be_visible(timeout=15000)
        assert stored_peer.writes==[(16,16)]
        assert stored_peer.stored[16,16]==take5.program_to(program(1,1),16,16)
        # The bank map must reflect the verified readback without a second hardware read.
        dlg.get_by_role("button",name="Close Take 5").click()
        page.get_by_role("button",name="Banks & Programs").click()
        grid=page.get_by_role("table",name="Sequential Take 5 user bank map")
        restored=grid.get_by_role("button",name="U16-16 · Synthetic 1-1")
        expect(restored).to_be_visible(timeout=15000)
        restored.click()
        expect(page.locator(".bank-selected-info")).to_contain_text("Verified restore readback")
        if os.environ.get("BANK_MAP_SCREENSHOT"):
            page.screenshot(path=os.environ["BANK_MAP_SCREENSHOT"])
        page.get_by_role("button",name="Factory banks").click()
        expect(page.get_by_role("table",name="Sequential Take 5 factory bank map").locator("tbody button")).to_have_count(256)
        expect(page.get_by_role("button",name="Restore here")).to_have_count(0)
        page.get_by_role("button",name="User banks").click()
        restored.click()
        page.get_by_role("button",name="Restore here").click()
        expect(dlg.get_by_role("combobox",name="Take 5 restore destination bank")).to_have_value("16")
        expect(dlg.get_by_role("combobox",name="Take 5 restore destination slot")).to_have_value("16")
        dlg.get_by_role("button",name="Close Take 5").click()
        page.get_by_role("button",name="Read / backup",exact=True).click()
        expect(dlg.get_by_role("combobox",name="Take 5 read bank")).to_have_value("16")
        expect(dlg.get_by_role("combobox",name="Take 5 read slot")).to_have_value("16")
        expect(dlg.get_by_role("button",name="Read slot")).to_be_enabled()
        dlg.get_by_role("button",name="Read slot").click()
        expect(dlg.get_by_text("U16-16 · Synthetic 1-1",exact=True)).to_be_visible()
        expect(dlg.get_by_text("Backup verified and saved",exact=True)).to_be_visible()
        filename=dlg.get_by_role("combobox",name="Saved Take 5 backup").input_value()
        verified=backup.verify_archive(backup.archive_path(backup_dest,filename))
        assert verified["rows"][0]["sha256"]==hashlib.sha256(stored_peer.stored[16,16]).hexdigest()
        assert stored_peer.writes==[(16,16)]
        # Full bank restore with a simulated disconnect, then a separately
        # previewed recovery on the same synthetic stored slots.
        full=next(c["name"] for c in backup.catalog(backup_dest)["captures"] if c["scope"]=="user")
        dlg.get_by_role("combobox",name="Saved Take 5 backup").select_option(full)
        dlg.get_by_role("combobox",name="Take 5 restore scope").select_option("bank")
        dlg.get_by_role("combobox",name="Take 5 restore source bank").select_option("1")
        dlg.get_by_role("combobox",name="Take 5 restore destination bank").select_option("2")
        dlg.get_by_role("button",name="Restore",exact=True).click()
        expect(dlg.locator(".restore-review table tbody tr")).to_have_count(16)
        stored_peer.fail_at=(2,2)
        dlg.get_by_role("button",name="Confirm restore").click()
        expect(dlg.get_by_role("alert")).to_contain_text("Restore stopped after 1 of 16",timeout=15000)
        expect(dlg.get_by_role("heading",name="Recover interrupted restore")).to_be_visible()
        stored_peer.fail_at=None
        dlg.get_by_role("button",name="Preview recovery").click()
        expect(dlg.locator(".restore-review table tbody tr")).to_have_count(2)
        expect(dlg.get_by_role("button",name="Confirm recovery")).to_be_enabled()
        dlg.get_by_role("button",name="Confirm recovery").click()
        expect(dlg.get_by_text("Recovery verified. 1 written; 1 already identical.",exact=True)).to_be_visible(timeout=15000)
        assert stored_peer.writes==[(16,16),(2,1),(2,2),(2,1)]
        assert stored_peer.stored[2,1]==program(2,1)
        assert not restore.status(backup_dest)["pending"]
        expect(dlg.get_by_text("Recovery completed and verified",exact=True)).to_be_visible()
        dlg.get_by_role("button",name="Close Take 5").click()
        expect(page.get_by_text("Recovery completed and verified",exact=True)).to_be_visible()
        page.get_by_role("button",name="Read & backup",exact=True).click()
        expect(dlg.get_by_text("Recovery completed and verified",exact=True)).to_be_visible()
        expect(dlg.get_by_role("heading",name="Recover interrupted restore")).to_have_count(0)
        dlg.get_by_role("button",name="Close Take 5").click()

        # Click-to-audition and right-click operations on real grid addresses.
        page.get_by_role("button",name="Banks & Programs").click()
        grid=page.get_by_role("table",name="Sequential Take 5 user bank map")
        expect(grid).to_be_visible()
        page.get_by_role("checkbox",name="Enable MIDI:",exact=False).check()
        prior=list(stored_peer.writes)
        src=grid.get_by_role("button",name="U16-16 · Synthetic 1-1")
        before=len(stored_peer.sent)
        src.click()
        expect(page.get_by_text("Sound played; selected program remains active.",exact=False)).to_be_visible(timeout=15000)
        assert stored_peer.writes==prior and stored_peer.current==take5.edit_from(stored_peer.stored[16,16])
        assert stored_peer.program_selected==(16,16)
        assert not any(x[:4] in (b"\xf0\x01\x35\x02",b"\xf0\x01\x35\x03") for x in stored_peer.sent[before:])
        modes=page.get_by_role("group",name="Audition mode")
        expect(modes.get_by_role("button",name="Sound")).to_have_attribute("aria-pressed","true")
        modes.get_by_role("button",name="Sequence").click()
        prior_auditions=sum(x[0]=="midi_slot_audition" for x in midi_calls)
        src.click()
        assert sum(x[0]=="midi_slot_audition" for x in midi_calls)==prior_auditions
        page.get_by_role("checkbox",name="Take 5 clock is IN via USB",exact=False).check()
        src.click()
        expect(page.get_by_text("Sequence audition sent for 3 seconds",exact=False)).to_be_visible(timeout=15000)
        assert stored_peer.transport_ticks==144 and not stored_peer.transport_running and stored_peer.writes==prior
        assert stored_peer.current==take5.edit_from(stored_peer.stored[16,16])
        modes.get_by_role("button",name="Sound").click()
        original_before_swap=stored_peer.current
        src.click(button="right")
        page.locator(".bank-context").get_by_role("button",name="Swap with…").click()
        grid.get_by_role("button",name="U2-01 · Synthetic 2-1").click()
        review=page.get_by_role("dialog",name="Swap presets")
        expect(review).to_be_visible(timeout=15000)
        assert stored_peer.writes==prior
        stored_peer.reload_edit_at=(2,1)
        stored_peer.delayed_at=(2,1);stored_peer.delay_reads=1
        review.get_by_role("button",name="Confirm swap").click()
        expect(page.get_by_text("Swap completed and verified",exact=True)).to_be_visible(timeout=15000)
        assert stored_peer.writes[-2:]==[(2,1),(16,16)] and stored_peer.current==original_before_swap
        stored_peer.reload_edit_at=None;stored_peer.delayed_at=None
        expect(grid.get_by_role("button",name="U16-16 · Synthetic 2-1")).to_be_visible(timeout=15000)
        grid.get_by_role("button",name="U16-16 · Synthetic 2-1").click(button="right")
        page.locator(".bank-context").get_by_role("button",name="Move to…").click()
        grid.get_by_role("button",name="U2-01 · Synthetic 1-1").click()
        review=page.get_by_role("dialog",name="Move presets")
        expect(review.get_by_text("Basic Program",exact=True)).to_be_visible()
        review.get_by_role("button",name="Confirm move").click()
        expect(grid.get_by_role("button",name="U16-16 · Basic Program")).to_be_visible(timeout=15000)
        grid.get_by_role("button",name="U2-01 · Synthetic 2-1").click(button="right")
        page.locator(".bank-context").get_by_role("button",name="Delete (Basic Program)").click()
        review=page.get_by_role("dialog",name="Delete presets")
        expect(review).to_be_visible()
        review.get_by_role("button",name="Confirm delete").click()
        expect(grid.get_by_role("button",name="U2-01 · Basic Program")).to_be_visible(timeout=15000)
        page.get_by_role("button",name="Factory banks").click()
        expect(page.get_by_role("button",name="Delete",exact=True)).to_have_count(0)
        page.get_by_role("table",name="Sequential Take 5 factory bank map").locator("tbody button").first.click()
        expect(page.get_by_text("Sound played; selected program remains active.",exact=False)).to_be_visible(timeout=15000)
        assert stored_peer.stored[2,1]==restore.basic_program(2,1)

        page.get_by_role("button",name="Preset Library").click()
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible()
        if os.environ.get("PRESET_SCREENSHOT"):
            page.screenshot(path=os.environ["PRESET_SCREENSHOT"])
        page.get_by_role("button",name="Next page").click()
        expect(page.get_by_text("101–103 of 103 matching presets")).to_be_visible()
        expect(page.get_by_role("button",name="Next page")).to_be_disabled()
        pack = page.get_by_role("combobox",name="Pack filter")
        expect(pack).to_be_in_viewport()
        expect(pack.locator("option")).to_have_text(["All packs", "100%_ Space's Pack", "Example Pack", "Example Pack Deluxe"])
        pack.select_option("Example Pack Deluxe")
        expect(page.get_by_text("1–1 of 1 matching presets")).to_be_visible()
        expect(page.get_by_role("heading",name="Test bass 0000")).to_be_visible()
        expect(page.get_by_text("Page 1 of 1")).to_be_visible()
        page.get_by_role("combobox",name="Source filter").select_option("factory")
        expect(page.get_by_text("No matching presets")).to_be_visible()
        page.get_by_role("button",name="Clear filters").first.click()
        expect(pack).to_have_value("")
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible()
        pack.select_option("Example Pack")
        expect(page.get_by_text("Matching pack",exact=True)).to_be_visible()
        expect(page.locator(".preset-table tbody tr").first.locator("td").nth(2)).to_contain_text("Example Pack")
        if os.environ.get("PRESET_PACK_SCREENSHOT"):
            page.screenshot(path=os.environ["PRESET_PACK_SCREENSHOT"])
        pack.select_option("100%_ Space's Pack")
        expect(page.get_by_text("1–1 of 1 matching presets")).to_be_visible()
        page.get_by_role("button",name="Clear filters").first.click()
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible()
        page.get_by_role("textbox",name="Search presets").fill("type:bass rating:>=4")
        expect(page.get_by_text("1–1 of 1 matching presets")).to_be_visible()
        expect(page.get_by_role("heading",name="Test bass 0000")).to_be_visible()
        page.get_by_role("combobox",name="Instrument filter").select_option("sub37")
        moog=page.get_by_role("table",name="Moog Subsequent 37 user bank map")
        expect(moog.locator("tbody tr")).to_have_count(7)
        expect(moog.locator("tbody button")).to_have_count(112)
        expect(moog.get_by_role("button",name="10-01 · Not read")).to_be_visible()
        page.get_by_role("button",name="Factory banks").click()
        expect(page.get_by_role("table",name="Moog Subsequent 37 factory bank map").locator("tbody button")).to_have_count(144)
        expect(page.get_by_role("button",name="Instrument connection")).to_have_count(0)
        expect(page.get_by_role("button",name="Restore here")).to_have_count(0)
        page.get_by_role("button",name="Preset Library").click()
        expect(page.get_by_text("1–100 of 102 matching presets")).to_be_visible()
        expect(page.get_by_role("heading",name="Test bass 0001")).to_be_visible()
        page.get_by_role("combobox",name="Instrument filter").select_option("take5")
        page.get_by_role("button",name="Preset Library").click()
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible()
        page.get_by_role("button",name="Card view").click()
        expect(page.locator(".preset-cards .entry-card")).to_have_count(100)
        page.get_by_role("button",name="Table view").click()
        page.get_by_role("textbox",name="Search presets").fill("rating:bad")
        expect(page.get_by_role("alert")).to_contain_text("rating needs a number")
        page.get_by_role("button",name="Clear search").click()
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible()
        page.get_by_role("button",name="Edit metadata").click()
        page.get_by_role("combobox",name="Edit rating").select_option("5")
        page.get_by_role("textbox",name="Edit notes").fill("V2 browser test note")
        page.get_by_role("textbox",name="Add tags").fill("browser-test")
        page.get_by_role("button",name="Save changes").click()
        expect(page.get_by_text("V2 browser test note",exact=True)).to_be_visible()
        page.get_by_role("button",name="Play recording").click()
        expect(page.locator("audio")).to_have_attribute("src",__import__("re").compile("^blob:"))
        page.get_by_role("button",name="Stop",exact=True).click()
        expect(page.locator("audio")).to_have_count(0)
        page.get_by_role("button",name="+ New crate").click()
        page.get_by_role("textbox",name="Crate name").fill("Browser crate")
        page.get_by_role("button",name="Save changes").click()
        expect(page.get_by_role("combobox",name="Crate filter").locator("option",has_text="Browser crate")).to_have_count(1)
        page.get_by_role("checkbox",name="Select Test bass 0000").check()
        page.get_by_role("checkbox",name="Select Test bass 0002").check()
        page.get_by_role("button",name="Manage crates").click()
        page.get_by_role("combobox",name="Membership crate").select_option("Browser crate")
        page.get_by_role("button",name="Save changes").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        page.get_by_role("combobox",name="Crate filter").select_option("Browser crate")
        expect(page.get_by_text("1–2 of 2 matching presets")).to_be_visible()
        page.get_by_role("checkbox",name="Select page").check()
        page.get_by_role("button",name="Edit selected").click()
        page.get_by_role("combobox",name="Edit rating").select_option("3")
        page.get_by_role("button",name="Save changes").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        page.get_by_role("combobox",name="Rating filter").select_option("3")
        expect(page.get_by_text("1–2 of 2 matching presets")).to_be_visible()
        page.get_by_role("button",name="Refresh from V1").click()
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible(timeout=15000)
        expect(page.get_by_text("V2 browser test note",exact=True)).to_be_visible()
        page.get_by_role("combobox",name="Crate filter").select_option("Browser crate")
        expect(page.get_by_text("1–2 of 2 matching presets")).to_be_visible()
        page.get_by_role("button",name="Clear filters").first.click()
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible()
        # Preserve old copy if the V1 source is not available during refresh.
        source.rename(source.with_suffix(".hold"))
        page.get_by_role("button",name="Refresh from V1").click()
        expect(page.get_by_role("alert")).to_contain_text("previous snapshot is still available")
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible()
        source.with_suffix(".hold").rename(source)
        page.get_by_role("button",name="View demo data").click()
        expect(page.get_by_text("DEMO DATA",exact=True)).to_be_visible()
        expect(page.get_by_text("Velvet Circuit",exact=True).first).to_be_visible()
        page.get_by_role("button",name="Open V1 library").click()
        expect(page.get_by_text("1–100 of 103 matching presets")).to_be_visible()
        expect(page.get_by_role("button",name="Refresh from V1")).to_be_enabled()
        assert hashlib.sha256(source.read_bytes()).hexdigest()==digest
        assert not errors, errors
        print("Native workspace browser smoke passed: Presets, synthetic Take 5 setup/audition/recovery, demo isolation")
        browser.close()
