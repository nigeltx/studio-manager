"""CI only: copy the exact Windows package and bind it to release metadata."""
import json
import os
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"engine"))
import studio_update as u

installer_dir=Path(sys.argv[1])
out=Path(sys.argv[2])
v=json.loads((ROOT/"package.json").read_text())["version"]
u.version_tuple(v)
expected=f"Studio Manager 2 Preview_{v}_x64-setup.exe"
exe=list(installer_dir.glob("*.exe"))
if len(exe)!=1 or exe[0].name!=expected:
    raise SystemExit("Expected exactly the versioned Windows installer")
out.mkdir(parents=True,exist_ok=True)
installer=out/u.installer_name(v)
shutil.copyfile(exe[0],installer)
sha,size=u.sha_size(installer)
m={"schema":1,"app":u.APP,"channel":u.REF,"platform":"windows-x64",
   "version":v,"commit":os.environ["GITHUB_SHA"],"filename":installer.name,
   "size":size,"sha256":sha,"notes":(ROOT/"update-notes.txt").read_text().strip()}
raw=json.dumps(m,ensure_ascii=False,separators=(",",":")).encode("utf-8")
u.parse_manifest(raw);u.verify_installer(installer,m)
(out/u.MANIFEST).write_bytes(raw)
print(json.dumps({"version":v,"sha256":sha,"size":size}))
