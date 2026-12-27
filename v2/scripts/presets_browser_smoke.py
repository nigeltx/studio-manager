"""Exercise the real React workspace with a synthetic V1 index and CLI-backed mock IPC.

No actual Windows folders or devices are touched. The Tauri command itself is
verified by the separate native self-test in CI.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT.parent)]
from preset_library import synthetic_index

with tempfile.TemporaryDirectory(prefix="studio-presets-browser-") as temp:
    base = Path(temp)
    source = base / "StudioManager" / "patches.db"
    synthetic_index(source, 205)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    env = dict(os.environ, LOCALAPPDATA=temp)
    calls = []

    def mock_invoke(cmd, args):
        if cmd == "fixture_snapshot":
            return json.loads((ROOT/"src"/"fixtures.json").read_text())
        assert cmd == "presets_request"
        op = args["operation"]
        calls.append(op)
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
        expect(page.get_by_text("1–100 of 205 matching presets")).to_be_visible(timeout=15000)
        expect(page.get_by_role("heading",name="Test bass 0000")).to_be_visible()
        expect(page.get_by_text("Synthetic self-test metadata")).to_be_visible()
        expect(page.get_by_text("Demo crate",exact=True)).to_be_visible()
        if os.environ.get("PRESET_SCREENSHOT"):
            page.screenshot(path=os.environ["PRESET_SCREENSHOT"])
        page.get_by_role("button",name="Next page").click()
        expect(page.get_by_text("101–200 of 205 matching presets")).to_be_visible()
        page.get_by_role("button",name="Next page").click()
        expect(page.get_by_text("201–205 of 205 matching presets")).to_be_visible()
        expect(page.get_by_role("button",name="Next page")).to_be_disabled()
        page.get_by_role("textbox",name="Search presets").fill("type:bass rating:>=4")
        expect(page.get_by_text("1–1 of 1 matching presets")).to_be_visible()
        expect(page.get_by_role("heading",name="Test bass 0000")).to_be_visible()
        page.get_by_role("combobox",name="Instrument filter").select_option("sub37")
        expect(page.get_by_text("No matching presets")).to_be_visible()
        page.get_by_role("button",name="Clear filters").first.click()
        expect(page.get_by_text("1–100 of 205 matching presets")).to_be_visible()
        page.get_by_role("button",name="Card view").click()
        expect(page.locator(".preset-cards .entry-card")).to_have_count(100)
        page.get_by_role("button",name="Table view").click()
        page.get_by_role("textbox",name="Search presets").fill("rating:bad")
        expect(page.get_by_role("alert")).to_contain_text("rating needs a number")
        page.get_by_role("button",name="Clear search").click()
        expect(page.get_by_text("1–100 of 205 matching presets")).to_be_visible()
        # Preserve old copy if the V1 source is not available during refresh.
        source.rename(source.with_suffix(".hold"))
        page.get_by_role("button",name="Refresh from V1").click()
        expect(page.get_by_role("alert")).to_contain_text("previous snapshot is still available")
        expect(page.get_by_text("1–100 of 205 matching presets")).to_be_visible()
        source.with_suffix(".hold").rename(source)
        page.get_by_role("button",name="View demo data").click()
        expect(page.get_by_text("DEMO DATA",exact=True)).to_be_visible()
        expect(page.get_by_text("Velvet Circuit",exact=True).first).to_be_visible()
        page.get_by_role("button",name="Open V1 library").click()
        expect(page.get_by_text("1–100 of 205 matching presets")).to_be_visible()
        expect(page.get_by_role("button",name="Refresh from V1")).to_be_enabled()
        assert hashlib.sha256(source.read_bytes()).hexdigest()==digest
        assert not errors, errors
        print("Native workspace browser smoke passed: import, browse, details, paging, advanced filters, error recovery, demo isolation")
        browser.close()
