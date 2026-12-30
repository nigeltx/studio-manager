"""Second, bounded cleanup: remove only older V2 installer CI artifacts.

Five archive executables were already independently hash-verified against
permanent Google Drive copies by the connected client. Two are explicitly
superseded CI-only benchmark artifacts from exact known commits; they were
never release deliveries. Keep 0.1.0, the latest 0.5.1, all V1 artifacts,
releases, source and Drive files. Verify exact live artifact identity.
"""
import json
import os
from pathlib import Path
import subprocess

REPO = "nigeltx/studio-manager"
ROOT = f"repos/{REPO}"


def api(path):
    return json.loads(subprocess.run(["gh", "api", f"{ROOT}/{path}"], capture_output=True, check=True).stdout)


def main():
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_REF") != "refs/heads/v2-development":
        raise SystemExit("Repository or branch guard refused cleanup")
    planned = json.loads(Path(__file__).with_name("v2-cleanup-approved-artifacts.json").read_text())
    assert len(planned) == 7 and {a["runNumber"] for a in planned} == {2,3,4,5,6,7,8}
    removed = 0
    bytes_removed = 0
    for p in planned:
        a = api(f"actions/artifacts/{p['id']}")
        run = api(f"actions/runs/{p['run']}")
        run_artifacts = api(f"actions/runs/{p['run']}/artifacts")["artifacts"]
        assert (a["id"] == p["id"] and a["name"] == "studio-manager-v2-windows-unsigned-development"
                and not a["expired"] and a["digest"] == p["digest"] and a["size_in_bytes"] == p["bytes"]
                and a["created_at"] == p["created"] and sum(x["id"] == p["id"] for x in run_artifacts) == 1)
        assert (run["id"] == p["run"] and run["head_sha"] == p["head"] and run["head_branch"] == "v2-development"
                and run["path"] == ".github/workflows/v2-windows.yml" and run["run_number"] == p["runNumber"]
                and run["status"] == "completed" and run["conclusion"] == "success")
        if p["reason"] == "verified-identical-drive-installer":
            assert p["runNumber"] in (2,3,6,7,8) and len(p["installerSha"]) == 64 and p["installerSize"] > 0
        else:
            assert p["reason"] == "superseded-ci-only-benchmark" and p["head"] in (
                "8c5b083cf6d152440c49eae39ed7df6f818b7721","7deb590719c2c4ccd75f96ad0054c6eab6a922e8")
        subprocess.run(["gh", "api", "--method", "DELETE", f"{ROOT}/actions/artifacts/{p['id']}"], capture_output=True, check=True)
        removed += 1
        bytes_removed += p["bytes"]
        print(f"REMOVED artifact {p['id']}: {p['reason']}", flush=True)
    print("CLEANUP RESULT " + json.dumps({"removed": removed, "removed_bytes": bytes_removed}), flush=True)


if __name__ == "__main__":
    main()
