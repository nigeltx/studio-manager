"""V2-only public GitHub release channel. No credentials, arbitrary URLs, or shell.
Sigstore signs a small release manifest using the exact V2 build workflow identity.
The manifest binds version, source commit, filename, length and SHA-256.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

REPO = "nigeltx/studio-manager"
IDENTITY = "https://github.com/nigeltx/studio-manager/.github/workflows/v2-windows.yml@refs/heads/v2-development"
ISSUER = "https://token.actions.githubusercontent.com"
REF = "refs/heads/v2-development"
APP = "com.nigeltx.studiomanagerv2preview"
TAG = "v2-preview-"
MANIFEST = "studio-manager-v2-update.json"
BUNDLE = MANIFEST + ".sigstore.json"
MAX_METADATA = 8 * 1024 * 1024
MAX_INSTALLER = 200 * 1024 * 1024
HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com",
         "objects.githubusercontent.com", "github-releases.githubusercontent.com"}
USER_AGENT = "StudioManagerV2WindowsUpdater/1"


class UpdateError(ValueError):
    pass


def version_tuple(v):
    if not isinstance(v, str) or not re.fullmatch(r"(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})", v):
        raise UpdateError("Invalid update version.")
    return tuple(map(int, v.split(".")))


def installer_name(v):
    version_tuple(v)
    return f"studio-manager-v2-{v}-windows-x64.exe"


def _hex(v, n):
    return isinstance(v, str) and re.fullmatch(f"[0-9a-f]{{{n}}}", v) is not None


def parse_manifest(raw):
    if len(raw) > 65536:
        raise UpdateError("Update metadata is too large.")
    try:
        m = json.loads(raw)
        if not isinstance(m, dict) or set(m) != {"schema", "app", "channel", "platform", "version", "commit", "filename", "size", "sha256", "notes"}:
            raise ValueError()
        if (m["schema"] != 1 or m["app"] != APP or m["channel"] != REF
                or m["platform"] != "windows-x64" or m["filename"] != installer_name(m["version"])
                or not _hex(m["commit"], 40) or not _hex(m["sha256"], 64)
                or type(m["size"]) is not int or not 1024 < m["size"] <= MAX_INSTALLER
                or not isinstance(m["notes"], str) or len(m["notes"]) > 4000):
            raise ValueError()
        return m
    except (ValueError, KeyError, TypeError):
        raise UpdateError("Invalid Studio Manager V2 update manifest.") from None


def verify_manifest(raw, bundle_bytes):
    m = parse_manifest(raw)
    if not 0 < len(bundle_bytes) <= 2 * 1024 * 1024:
        raise UpdateError("Invalid update signature bundle.")
    # Lazy import: browser/demo and ordinary Presets operations don't touch Sigstore.
    try:
        from sigstore.models import Bundle
        from sigstore.verify import Verifier, policy
        trust = policy.AllOf([
            policy.Identity(identity=IDENTITY, issuer=ISSUER),
            policy.GitHubWorkflowRepository(REPO),
            policy.GitHubWorkflowRef(REF),
            policy.GitHubWorkflowTrigger("push"),
            policy.GitHubWorkflowSHA(m["commit"]),
        ])
        bundle = Bundle.from_json(bundle_bytes)
        Verifier.production().verify_artifact(raw, bundle, trust)
    except Exception as e:
        raise UpdateError("The update signature could not be verified. No installation was started. Check your internet connection and retry.") from e
    return m


def _safe_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in HOSTS or p.username or p.password or p.port not in (None, 443):
        raise UpdateError("An unexpected update download address was blocked.")
    return url


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _safe_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url):
    opener = urllib.request.build_opener(_Redirect())
    return opener.open(urllib.request.Request(_safe_url(url), headers={
        "User-Agent": USER_AGENT, "Accept": "application/vnd.github+json" if "api.github.com" in url else "application/octet-stream"
    }), timeout=15)


def read_remote(url, limit=MAX_METADATA):
    try:
        with _open(url) as r:
            b = r.read(limit + 1)
        if len(b) > limit:
            raise UpdateError("Update metadata exceeds the allowed size.")
        return b
    except (OSError, urllib.error.URLError):
        raise UpdateError("Could not reach the public Studio Manager V2 release channel. Try again when online.") from None


def releases(current, get=read_remote):
    """Only published, non-draft V2 prereleases. Never follow releases/latest (V1)."""
    now = version_tuple(current)
    matches = []
    for page in range(1, 5):
        try:
            data = json.loads(get(f"https://api.github.com/repos/{REPO}/releases?per_page=100&page={page}"))
        except (TypeError, ValueError) as e:
            if isinstance(e, UpdateError):
                raise
            raise UpdateError("The release channel returned invalid metadata.") from None
        if not isinstance(data, list):
            raise UpdateError("The release channel is unavailable.")
        for item in data:
            if not isinstance(item, dict) or item.get("draft") is not False or item.get("prerelease") is not True:
                continue
            tag = item.get("tag_name")
            if not isinstance(tag, str) or not tag.startswith(TAG):
                continue
            candidate = tag[len(TAG):]
            try:
                if version_tuple(candidate) > now:
                    matches.append(candidate)
            except UpdateError:
                pass
        # Releases are newest first, but choose highest semantic version across
        # returned page(s); stop on a short page or once V2 candidates were found.
        if len(data) < 100 or matches:
            break
    return max(matches, key=version_tuple) if matches else None


def asset_url(v, name):
    version_tuple(v)
    if name not in {MANIFEST, BUNDLE, installer_name(v)}:
        raise UpdateError("Unexpected update asset.")
    return f"https://github.com/{REPO}/releases/download/{TAG}{v}/{name}"


def load_release(current, target=None, get=read_remote, verify=verify_manifest):
    version_tuple(current)
    v = releases(current, get) if target is None else target
    if v is None:
        return None
    if version_tuple(v) <= version_tuple(current):
        raise UpdateError("Downgrades and reinstalling the running version are blocked.")
    # A manual request is still tied to the exact official tag.
    if target is not None:
        item = json.loads(get(f"https://api.github.com/repos/{REPO}/releases/tags/{TAG}{v}"))
        if not isinstance(item, dict) or item.get("tag_name") != TAG+v or item.get("draft") is not False or item.get("prerelease") is not True:
            raise UpdateError("The selected V2 release is no longer available.")
    raw = get(asset_url(v, MANIFEST), 65536)
    bundle = get(asset_url(v, BUNDLE), 2 * 1024 * 1024)
    m = verify(raw, bundle)
    if m["version"] != v:
        raise UpdateError("The signed update version does not match its release tag.")
    return m, raw, bundle


def sha_size(path):
    with path.open("rb") as f:
        h, total = hashlib.sha256(), 0
        while data := f.read(1024 * 1024):
            total += len(data)
            if total > MAX_INSTALLER:
                raise UpdateError("The installer exceeds the allowed size.")
            h.update(data)
    return h.hexdigest(), total


def verify_installer(path, m):
    if path.is_symlink() or not path.is_file() or sha_size(path) != (m["sha256"], m["size"]):
        raise UpdateError("The installer did not match its signed SHA-256 and size.")
    with path.open("rb") as f:
        header = f.read(64)
        if len(header) != 64 or header[:2] != b"MZ":
            raise UpdateError("The update is not a Windows executable.")
        pos = int.from_bytes(header[60:64], "little")
        if not 64 <= pos < m["size"] - 4:
            raise UpdateError("The Windows executable header is invalid.")
        f.seek(pos)
        if f.read(4) != b"PE\0\0":
            raise UpdateError("The Windows executable signature is invalid.")


def _download(v, m, dest):
    try:
        with _open(asset_url(v, m["filename"])) as r, dest.open("xb") as f:
            total = 0
            while chunk := r.read(1024 * 1024):
                total += len(chunk)
                if total > m["size"]:
                    raise UpdateError("The downloaded installer exceeds its signed size.")
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        raise UpdateError("The installer could not be downloaded. Try again.") from None
    verify_installer(dest, m)


def local_root():
    root = os.environ.get("LOCALAPPDATA")
    if not root:
        raise UpdateError("Windows local app data is unavailable.")
    result = Path(root) / APP / "updates"
    result.mkdir(parents=True, exist_ok=True)
    return result


def result_status():
    path = local_root() / "result.json"
    try:
        with path.open("rb") as f:
            data = json.loads(f.read(4096))
        if isinstance(data, dict) and data.get("status") in ("installed", "failed"):
            return {"status": data["status"], "version": str(data.get("version", ""))[:32]}
    except (OSError, ValueError):
        pass
    return None


def check(current):
    found = load_release(current)
    result = result_status()
    if found is None:
        return {"available": False, "current": current, "previous": result}
    m, _, _ = found
    return {"available": True, "current": current, "version": m["version"], "notes": m["notes"], "size": m["size"], "previous": result}


def stage(current, target):
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        raise UpdateError("Installing updates is available only in the installed Windows application.")
    found = load_release(current, target)
    if not found:
        raise UpdateError("No newer verified update is available.")
    m, raw, bundle = found
    directory = Path(tempfile.mkdtemp(prefix="update-", dir=local_root()))
    try:
        _download(m["version"], m, directory/"installer.exe")
        (directory/MANIFEST).write_bytes(raw)
        (directory/BUNDLE).write_bytes(bundle)
        # Helper must run OUTSIDE the installation directory so NSIS can replace it.
        engine = Path(sys.executable).resolve().parent
        shutil.copytree(engine, directory/"worker")
        worker = directory/"worker"/"studio-engine.exe"
        if not worker.is_file():
            raise UpdateError("The update helper could not be staged.")
        # Clean this directory on failure, otherwise the next app startup can remove it.
        return {"stage": str(directory), "worker": str(worker), "version": m["version"]}
    except Exception:
        shutil.rmtree(directory, ignore_errors=True)
        raise


def write_result(status, version):
    root = local_root()
    tmp = root/"result.pending.json"
    tmp.write_text(json.dumps({"status": status, "version": version}), encoding="utf-8")
    os.replace(tmp, root/"result.json")


def cleanup_old_stages():
    import time
    for p in local_root().glob("update-*"):
        try:
            if p.is_dir() and not p.is_symlink() and time.time() - p.stat().st_mtime > 24*3600:
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass


def worker(parent_pid, current, target, old_executable):
    """Fixed installation path/arguments; reverify the signed bytes after parent exits."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return 2
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    k.CreateMutexW.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.OpenProcess.restype = wintypes.HANDLE
    k.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    k.WaitForSingleObject.restype = wintypes.DWORD
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    k.CloseHandle.restype = wintypes.BOOL
    # Main desktop refuses new starts while installation is running.
    lock = k.CreateMutexW(None, False, "Local\\StudioManagerV2PreviewUpdate")
    if not lock:
        return 3
    if ctypes.get_last_error() == 183:
        k.CloseHandle(lock)
        return 3
    stage_dir = Path(sys.executable).resolve().parent.parent
    root = local_root().resolve()
    old = Path(old_executable)
    launch = False
    try:
        if stage_dir.parent != root or not stage_dir.name.startswith("update-") or not old.is_absolute() or old.name.casefold() != "studio-manager-v2.exe":
            raise UpdateError("Invalid update helper location.")
        if version_tuple(target) <= version_tuple(current):
            raise UpdateError("Downgrade blocked.")
        # Wait for the calling process, but never kill it or another MIDI application.
        handle = k.OpenProcess(0x00100000, False, int(parent_pid))
        if not handle:
            raise UpdateError("The original Studio Manager process could not be identified.")
        try:
            # Signaling readiness before the parent exits avoids an NSIS/app shutdown race.
            (stage_dir/"ready").touch(exist_ok=False)
            if k.WaitForSingleObject(handle, 45000) != 0:
                raise UpdateError("Studio Manager did not close. No update was installed.")
            launch = True
        finally:
            k.CloseHandle(handle)
        with (stage_dir/MANIFEST).open("rb") as f: raw = f.read(65537)
        with (stage_dir/BUNDLE).open("rb") as f: bundle = f.read(2*1024*1024+1)
        m = verify_manifest(raw, bundle)
        if m["version"] != target:
            raise UpdateError("Wrong signed update version.")
        installer = stage_dir/"installer.exe"
        verify_installer(installer, m)
        # No /R: we wait for the exit code and release the restart mutex before launching.
        ran = subprocess.run([str(installer), "/P", "/UPDATE"], timeout=300, check=False)
        if ran.returncode != 0:
            raise UpdateError("The Windows update installer failed.")
        write_result("installed", target)
    except Exception:
        write_result("failed", target)
    finally:
        k.CloseHandle(lock)
    if launch and old.is_file():
        try:
            subprocess.Popen([str(old)], close_fds=True)
        except OSError:
            pass
    return 0


def verify_local_for_ci(manifest, bundle, installer):
    m = verify_manifest(Path(manifest).read_bytes(), Path(bundle).read_bytes())
    verify_installer(Path(installer), m)
    return {"version": m["version"], "sha256": m["sha256"], "signatureVerified": True}
