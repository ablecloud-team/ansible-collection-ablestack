"""Publish a verified artifact from a reviewed tag. Never overwrite remote files."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import time

import requests

from package import check, digest, verify
from scope import check_scope

REPO = "ablecloud-team/ansible-collection-ablestack"
GALAXY = "https://galaxy.ansible.com"
ENVIRONMENT = "galaxy-production"


def request(method, url, *, optional=False, **kwargs):
    response = requests.request(method, url, allow_redirects=False, timeout=(10, 90), **kwargs)
    if optional and response.status_code == 404:
        return None
    check(200 <= response.status_code < 300, f"{method} {url} returned HTTP {response.status_code}")
    return response.json()


def github(path, method="GET", *, upload=False, **kwargs):
    host = "uploads.github.com" if upload else "api.github.com"
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json"}
    if upload:
        headers["Content-Type"] = "application/octet-stream"
    return request(method, f"https://{host}/repos/{REPO}/{path}", headers=headers, **kwargs)


def authorize(tag, sha):
    check(os.environ.get("GITHUB_REPOSITORY") == REPO, "Not the official repository")
    check(os.environ.get("GITHUB_EVENT_NAME") == "push" and os.environ.get("GITHUB_REF") == "refs/tags/" + tag, "Expected a tag push")
    check(os.environ.get("GALAXY_PUBLISH_ENABLED") == "true", "Publishing disabled")
    check(os.environ.get("GH_TOKEN") and os.environ.get("GALAXY_API_TOKEN"), "Missing publishing credentials")
    reviews = github(f"actions/runs/{os.environ['GITHUB_RUN_ID']}/approvals")
    check(any(r["state"] == "approved" and any(e["name"] == ENVIRONMENT for e in r["environments"]) for r in reviews), "Missing environment approval")
    ref = github("git/ref/tags/" + tag)["object"]
    if ref["type"] == "tag":
        ref = github("git/tags/" + ref["sha"])["object"]
    check(ref["type"] == "commit" and ref["sha"] == sha, "Tag was moved")
    check(github(f"compare/{sha}...main")["status"] in ("identical", "ahead"), "Commit is outside main")
    ns = request("GET", GALAXY + "/api/v3/namespaces/ablestack/")
    check(ns.get("name") == "ablestack", "Missing Galaxy namespace")


def galaxy_digest(version):
    url = GALAXY + "/api/v3/plugin/ansible/content/published/collections/index/ablestack/mold/versions/" + version + "/"
    data = request("GET", url, optional=True)
    if data is None:
        return None
    check(data["namespace"]["name"] == "ablestack" and data["name"] == "mold" and data["version"] == version, "Unexpected Galaxy metadata")
    sha = data["artifact"]["sha256"]
    check(isinstance(sha, str) and len(sha) == 64, "Missing Galaxy artifact digest")
    return sha


def upload_galaxy(archive):
    # Only the CLI receives the Galaxy token. Ignore user and checkout configuration.
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(
            PATH=os.environ["PATH"],
            HOME=tmp,
            LANG="C.UTF-8",
            ANSIBLE_GALAXY_SERVER_LIST="production",
            ANSIBLE_GALAXY_SERVER_PRODUCTION_URL=GALAXY + "/",
            ANSIBLE_GALAXY_SERVER_PRODUCTION_TOKEN=os.environ["GALAXY_API_TOKEN"],
        )
        result = subprocess.run(
            ["ansible-galaxy", "collection", "publish", str(archive.resolve()), "--server", "production", "--import-timeout", "600"],
            cwd=tmp,
            env=env,
            capture_output=True,
            timeout=720,
            check=False,
        )
        check(result.returncode == 0, "Galaxy publication or import failed. Inspect Galaxy imports before retrying.")


def stage_release(tag, sha, files, already_published):
    # The authenticated list includes draft releases. A tag lookup alone may miss one.
    page = 1
    while True:
        releases = github("releases", params={"per_page": 100, "page": page})
        release = next((r for r in releases if r["tag_name"] == tag), None)
        if release or len(releases) < 100:
            break
        page += 1
    if not release:
        release = github(
            "releases",
            "POST",
            json={
                "tag_name": tag,
                "name": "ablestack.mold " + tag,
                "draft": True,
                "target_commitish": sha,
                "body": (Path("releases") / tag[1:] / "notes.md").read_text().rstrip() + f"\n\nSource commit `{sha}`.",
            },
        )
    check(release["target_commitish"] == sha, "Release belongs to a different source commit")
    check(release["draft"] or already_published, "Public GitHub release without matching Galaxy version. Inspect manually.")
    for path in files:
        asset = next((a for a in release["assets"] if a["name"] == path.name), None)
        if asset is None:
            check(release["draft"], "Cannot repair an existing public release automatically")
            asset = github(f"releases/{release['id']}/assets", "POST", upload=True, params={"name": path.name}, data=path.read_bytes())
        check(asset["state"] == "uploaded" and asset.get("digest") == "sha256:" + digest(path.read_bytes()), "GitHub asset missing or digest mismatch")
    return release


def publish(archive, tag, sha, expected):
    verify(archive, tag, expected)
    check_scope(archive, tag[1:])
    checksums = archive.with_name("SHA256SUMS")
    check(checksums.read_text() == f"{expected}  {archive.name}\n", "Checksum file mismatch")
    authorize(tag, sha)
    version = tag[1:]
    existing = galaxy_digest(version)
    check(existing in (None, expected), "This version already exists with different contents")
    release = stage_release(tag, sha, [archive, checksums], existing == expected)
    if existing is None:
        upload_galaxy(archive)
        for attempt in range(12):
            remote = galaxy_digest(version)
            if remote is not None:
                check(remote == expected, "Published Galaxy digest mismatch")
                break
            time.sleep(5)
        else:
            raise RuntimeError("Import not visible yet. Verify Galaxy before retrying.")
    if release["draft"]:
        released = github(f"releases/{release['id']}", "PATCH", json={"draft": False})
        check(not released["draft"], "GitHub release still in draft")
    print(f"Verified ablestack.mold {tag} on Galaxy and GitHub: {expected}")


if __name__ == "__main__":
    publish(Path(os.environ["ARCHIVE"]), os.environ["GITHUB_REF_NAME"], os.environ["GITHUB_SHA"], os.environ["EXPECTED_SHA"])
