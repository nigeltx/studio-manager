"""Test synthetic updater UI. No network, installer or real MIDI requests."""
from pathlib import Path
import json
import os
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
fixture=json.loads((root/"src/fixtures.json").read_text())
calls=[]
def invoke(cmd,args):
    calls.append((cmd,args))
    if cmd=="fixture_snapshot": return fixture
    if cmd=="update_check":
        return {"available":True,"current":"0.6.3","version":"0.6.4","size":12340000,"notes":"Synthetic changes"}
    if cmd=="update_install":
        assert args=={"version":"0.6.4"}
        raise RuntimeError("Finish the active MIDI operation before updating.")
    raise AssertionError(cmd)

with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    page=browser.new_page(viewport={"width":1440,"height":900})
    page.expose_function("mockInvoke",invoke)
    page.add_init_script("window.__TAURI_INTERNALS__={invoke:(cmd,args={})=>window.mockInvoke(cmd,args)}")
    page.goto((root/"dist/index.html").as_uri())
    dialog=page.get_by_role("dialog",name="Studio Manager updates")
    expect(dialog.get_by_text("Version 0.6.4 is available")).to_be_visible(timeout=10000)
    expect(dialog.get_by_text("Synthetic changes")).to_be_visible()
    assert not any(c[0]=="update_install" for c in calls)
    dialog.get_by_role("button",name="Later").click()
    expect(dialog).not_to_be_visible()
    page.get_by_role("button",name="Settings and updates").click()
    expect(dialog).to_be_visible()
    dialog.get_by_role("button",name="Update now").click()
    expect(dialog.get_by_role("alert")).to_contain_text("Finish the active MIDI operation")
    assert sum(c[0]=="update_install" for c in calls)==1
    dialog.get_by_role("button",name="Check again").click()
    expect(dialog.get_by_text("Version 0.6.4 is available")).to_be_visible()
    assert sum(c[0]=="update_check" for c in calls)==2
    browser.close()
    print("Synthetic update startup, Later, Settings, confirmation and blocked-install UI passed")
