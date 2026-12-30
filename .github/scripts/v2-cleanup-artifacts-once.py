"""One-time, owner-authorized cleanup of an explicit list of old CI artifacts.

Never DELETE a release, tag, repository file or recent artifact. Successful
V1 artifacts are removed only when their exact contained installer matches a
published release asset at the same commit. Old unsuccessful build outputs
with no published release are also obsolete. Keep any uncertain case.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

REPO = "nigeltx/studio-manager"
ROOT = f"repos/{REPO}"
HEX = re.compile(r"sha256:[a-f0-9]{64}")
RELEASE = re.compile(r"v(\d+\.\d+\.\d+)-build(\d+)$")


def api(path):
    result = subprocess.run(["gh", "api", f"{ROOT}/{path}"], capture_output=True, check=True)
    return json.loads(result.stdout)


def pages(path, key=None):
    out = []
    for page in range(1, 30):
        resp = api(path + ("&" if "?" in path else "?") + f"per_page=100&page={page}")
        batch = resp[key] if key else resp
        out.extend(batch)
        if len(batch) < 100:
            return out
    raise RuntimeError("Unexpected pagination length; stopping")


def digest_file(path):
    with path.open("rb") as f:
        return "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()


def asset_matches_release(candidate, release):
    """Verify the exact original artifact ZIP and single executable."""
    tag = release["tag_name"]
    match = RELEASE.fullmatch(tag)
    expected_name = f"StudioManager-Setup-{match[1]}.exe"
    assets = [a for a in release.get("assets", []) if a["name"] == expected_name
              and a.get("state") == "uploaded" and HEX.fullmatch(a.get("digest") or "")
              and a.get("size", 0) > 0]
    if len(assets) != 1 or release.get("draft") or not release.get("published_at"):
        return False
    asset = assets[0]
    ref = api(f"git/ref/tags/{tag}")["object"]
    if ref["type"] != "commit" or ref["sha"] != candidate["head"]:
        return False
    with tempfile.TemporaryDirectory(prefix="v2-ci-clean-") as tmp:
        path = Path(tmp) / "artifact.zip"
        with path.open("wb") as output:
            # gh follows GitHub's authorized artifact redirect; no URL/token is logged.
            subprocess.run(["gh", "api", f"{ROOT}/actions/artifacts/{candidate['id']}/zip"],
                           stdout=output, stderr=subprocess.PIPE, check=True)
        if path.stat().st_size != candidate["bytes"] or digest_file(path) != candidate["digest"]:
            return False
        with zipfile.ZipFile(path) as z:
            if z.namelist() != [expected_name] or z.getinfo(expected_name).file_size != asset["size"]:
                return False
            with z.open(expected_name) as f:
                if f.read(2) != b"MZ":
                    return False
                digest = hashlib.sha256(b"MZ")
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(block)
                if "sha256:" + digest.hexdigest() != asset["digest"]:
                    return False
    # Recheck the current release asset after the byte proof, before deletion.
    now = api(f"releases/{release['id']}")
    return (not now.get("draft") and now.get("published_at") and now.get("tag_name") == tag and
            any(a["id"] == asset["id"] and a["name"] == expected_name and a["size"] == asset["size"]
                and a.get("state") == "uploaded" and a.get("digest") == asset["digest"] for a in now.get("assets", [])))


def cleanup_one(candidate, live, runs, releases):
    ident = candidate["id"]
    try:
        a = live.get(ident)
        if a is None:
            return ("already absent", ident, 0, "")
        if (a.get("name") != "installer" or a.get("expired") or
            a.get("size_in_bytes") != candidate["bytes"] or a.get("digest") != candidate["digest"] or
            a.get("created_at") != candidate["created"] or a.get("workflow_run", {}).get("id") != candidate["run"] or
            a.get("workflow_run", {}).get("head_branch") != "main" or
            a.get("workflow_run", {}).get("head_sha") != candidate["head"]):
            return ("kept", ident, 0, "artifact identity changed")
        run = runs.get(candidate["run"])
        if (not run or run.get("head_branch") != "main" or run.get("head_sha") != candidate["head"] or
            run.get("path") != ".github/workflows/build.yml" or run.get("status") != "completed"):
            return ("kept", ident, 0, "run not an eligible completed V1 build")
        rels = releases.get(run["run_number"], [])
        if len(rels) == 1:
            if not asset_matches_release(candidate, rels[0]):
                return ("kept", ident, 0, "permanent release bytes not confirmed")
            reason = "identical published release installer " + rels[0]["tag_name"]
        elif not rels and run.get("conclusion") in ("failure", "cancelled", "timed_out", "startup_failure", "stale"):
            reason = "old unsuccessful V1 build; no published release"
        else:
            return ("kept", ident, 0, "no unique verified release or unsuccessful build")
        # Re-read the precise artifact before removal; never use a run-delete endpoint.
        current = api(f"actions/artifacts/{ident}")
        if (current.get("id") != ident or current.get("name") != "installer" or
            current.get("size_in_bytes") != candidate["bytes"] or current.get("digest") != candidate["digest"] or
            current.get("created_at") != candidate["created"]):
            return ("kept", ident, 0, "artifact changed before deletion")
        subprocess.run(["gh", "api", "--method", "DELETE", f"{ROOT}/actions/artifacts/{ident}"],
                       capture_output=True, check=True)
        return ("removed", ident, candidate["bytes"], reason)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, zipfile.BadZipFile, RuntimeError) as e:
        return ("kept", ident, 0, type(e).__name__ + "; verification or deletion not confirmed")


def main():
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_REF") != "refs/heads/v2-development":
        raise SystemExit("Repository or branch guard refused cleanup")
    approved = json.loads(Path(__file__).with_name("v2-cleanup-approved-artifacts.json").read_text())
    assert len(approved) == 169 and len({a["id"] for a in approved}) == len(approved)
    assert all(HEX.fullmatch(a["digest"]) for a in approved)
    live = {a["id"]: a for a in pages("actions/artifacts", "artifacts")}
    latest = sorted((a for a in live.values() if a["name"] == "installer" and a.get("workflow_run", {}).get("head_branch") == "main"),
                    key=lambda a: a["created_at"], reverse=True)[:3]
    # Never delete a currently newest artifact even if the repository changed.
    protected = {a["id"] for a in latest}
    runs = {r["id"]: r for r in pages("actions/workflows/build.yml/runs?branch=main", "workflow_runs")}
    releases = {}
    for rel in pages("releases"):
        m = RELEASE.fullmatch(rel.get("tag_name", ""))
        if m:
            releases.setdefault(int(m[2]), []).append(rel)
    print(f"Approved older candidates: {len(approved)}. Protected newest: {sorted(protected)}.", flush=True)
    counts = {}; removed_bytes = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = [pool.submit(cleanup_one, a, live, runs, releases) for a in approved if a["id"] not in protected]
        for task in as_completed(tasks):
            state, ident, size, reason = task.result()
            counts[state] = counts.get(state, 0) + 1
            removed_bytes += size
            print(f"{state.upper()} artifact {ident}: {reason}", flush=True)
    print("CLEANUP RESULT " + json.dumps({"counts": counts, "removed_bytes": removed_bytes, "protected": sorted(protected)}), flush=True)
    remaining = pages("actions/artifacts", "artifacts")
    print("REMAINING " + json.dumps({"count": len(remaining), "bytes": sum(a["size_in_bytes"] for a in remaining if not a.get("expired"))}), flush=True)


if __name__ == "__main__":
    main()
