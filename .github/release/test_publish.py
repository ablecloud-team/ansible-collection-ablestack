"""Run the production state machine against in-memory transports only."""

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
import yaml

import package
import publish


@pytest.fixture(scope="session")
def bundle(tmp_path_factory):
    if os.getenv("ARCHIVE"):
        return Path(os.environ["ARCHIVE"]), os.environ["CANDIDATE"], os.environ["EXPECTED_SHA"]
    info = yaml.safe_load(Path("galaxy.yml").read_text())
    tag = "v" + info["version"]
    archive = package.build(tag, tmp_path_factory.mktemp("release"))
    return archive, tag, package.digest(archive.read_bytes())


@pytest.fixture
def remote(monkeypatch, bundle):
    archive, tag, sha = bundle
    commit = "a" * 40
    for key, value in dict(
        GITHUB_EVENT_NAME="push",
        GITHUB_REF="refs/tags/" + tag,
        GITHUB_REPOSITORY=publish.REPO,
        GITHUB_RUN_ID="123",
        GALAXY_PUBLISH_ENABLED="true",
        GH_TOKEN="test-github",
        GALAXY_API_TOKEN="test-galaxy",
    ).items():
        monkeypatch.setenv(key, value)
    state = SimpleNamespace(
        approvals=[{"state": "approved", "environments": [{"name": publish.ENVIRONMENT}]}],
        commit=commit,
        release=None,
        published=None,
        uploads=0,
        fail_import=False,
        fail_final=False,
        assets={},
        tag=tag,
        namespace=True,
        comparison="ahead",
    )

    def transport(method, url, **kwargs):
        if url.startswith(publish.GALAXY):
            assert method == "GET"
            if url.endswith("/namespaces/ablestack/"):
                return {"name": "ablestack" if state.namespace else "unknown"}
            assert url.endswith("/ablestack/mold/versions/" + tag[1:] + "/")
            if not state.published:
                return None
            return {"name": "mold", "version": tag[1:], "namespace": {"name": "ablestack"}, "artifact": {"sha256": state.published}}
        assert kwargs["headers"]["Authorization"] == "Bearer test-github"
        path = url.split(publish.REPO + "/")[1]
        if method == "GET":
            if path == "actions/runs/123/approvals":
                return state.approvals
            if path == "git/ref/tags/" + tag:
                return {"object": {"type": "tag", "sha": "tag-object"}}
            if path == "git/tags/tag-object":
                return {"object": {"type": "commit", "sha": state.commit}}
            if path == f"compare/{commit}...main":
                return {"status": state.comparison}
            if path == "releases":
                return [state.release] if state.release else []
        if (method, path) == ("POST", "releases"):
            assert not state.release and kwargs["json"]["draft"]
            state.release = dict(kwargs["json"], id=42, assets=[])
            return state.release
        if (method, path) == ("POST", "releases/42/assets"):
            name = kwargs["params"]["name"]
            assert name not in state.assets
            state.assets[name] = kwargs["data"]
            asset = dict(name=name, state="uploaded", digest="sha256:" + package.digest(state.assets[name]))
            state.release["assets"].append(asset)
            return asset
        if (method, path) == ("PATCH", "releases/42"):
            assert state.published == sha and kwargs["json"] == {"draft": False}
            if state.fail_final:
                raise RuntimeError("GitHub unavailable")
            state.release.update(kwargs["json"])
            return state.release
        pytest.fail("Unexpected endpoint " + path)

    def cli(args, **kwargs):
        assert args[:3] == ["ansible-galaxy", "collection", "publish"]
        assert "test-galaxy" not in str(args) and "GH_TOKEN" not in kwargs["env"]
        assert kwargs["env"]["ANSIBLE_GALAXY_SERVER_PRODUCTION_TOKEN"] == "test-galaxy"
        assert state.assets[archive.name] == Path(args[3]).read_bytes()
        assert state.release["draft"]
        state.uploads += 1
        if state.fail_import:
            return SimpleNamespace(returncode=1)
        state.published = sha
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(publish, "request", transport)
    monkeypatch.setattr(publish.subprocess, "run", cli)
    state.run = lambda: publish.publish(archive, tag, commit, sha)
    return state


def test_tag_and_namespace(bundle):
    archive, tag, sha = bundle
    package.verify(archive, tag, sha)
    for wrong in ["latest", "v01.2.3", tag + "-rc.1", tag + ".0", "v999.123.876"]:
        with pytest.raises(ValueError):
            package.verify(archive, wrong, sha)
    with pytest.raises(ValueError):
        package.identity({"name": "cloudstack", "namespace": "ngine_io", "version": tag[1:]}, tag)
    with pytest.raises(ValueError):
        package.verify(archive, tag, "0" * 64)


@pytest.mark.parametrize(
    "key,value",
    [
        ("GITHUB_EVENT_NAME", "workflow_dispatch"),
        ("GITHUB_REPOSITORY", "other/fork"),
        ("GALAXY_API_TOKEN", ""),
        ("GALAXY_PUBLISH_ENABLED", "false"),
        ("GITHUB_REF", "refs/heads/main"),
    ],
)
def test_disabled(remote, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError):
        remote.run()
    assert remote.release is None and not remote.uploads


@pytest.mark.parametrize("field,value", [("approvals", []), ("commit", "moved"), ("namespace", False), ("comparison", "diverged"), ("published", "f" * 64)])
def test_remote_conflict(remote, field, value):
    setattr(remote, field, value)
    with pytest.raises(ValueError):
        remote.run()
    assert remote.release is None and not remote.uploads


def test_retry_after_import_failure(remote):
    remote.fail_import = True
    with pytest.raises(ValueError, match="import failed"):
        remote.run()
    assert remote.release["draft"] and not remote.published
    remote.fail_import = False
    remote.run()
    assert not remote.release["draft"] and remote.uploads == 2


def test_retry_after_finalization_failure(remote):
    remote.fail_final = True
    with pytest.raises(RuntimeError, match="unavailable"):
        remote.run()
    assert remote.published and remote.release["draft"]
    remote.fail_final = False
    remote.run()
    remote.run()
    assert remote.uploads == 1 and not remote.release["draft"]


def test_conflicting_asset(remote):
    remote.run()
    remote.release["assets"][0]["digest"] = "sha256:" + "f" * 64
    with pytest.raises(ValueError, match="digest mismatch"):
        remote.run()
    assert remote.uploads == 1


@pytest.mark.parametrize("status", [401, 403, 429, 500, 302])
def test_transport_fails_closed(monkeypatch, status):
    monkeypatch.setattr(requests, "request", Mock(return_value=SimpleNamespace(status_code=status)))
    with pytest.raises(ValueError, match="HTTP"):
        publish.galaxy_digest("0.1.0")


def test_unexpected_namespace_or_prerelease():
    with pytest.raises(ValueError, match="stable"):
        package.identity({"namespace": "ablestack", "name": "mold", "version": "1.0.0-rc.1"}, "v1.0.0-rc.1")


def test_wrong_environment_cannot_approve(remote):
    remote.approvals = [{"state": "approved", "environments": [{"name": "development"}]}]
    with pytest.raises(ValueError, match="approval"):
        remote.run()
    assert remote.release is None


def test_wrong_galaxy_digest_keeps_draft(remote, monkeypatch):
    monkeypatch.setattr(publish, "galaxy_digest", Mock(side_effect=[None, "f" * 64]))
    with pytest.raises(ValueError, match="Published Galaxy digest mismatch"):
        remote.run()
    assert remote.release["draft"] and remote.uploads == 1


def test_namespace_404_does_not_start_release(remote, monkeypatch):
    original = publish.request

    def missing(method, url, **kwargs):
        if url.startswith(publish.GALAXY):
            raise ValueError("HTTP 404")
        return original(method, url, **kwargs)

    monkeypatch.setattr(publish, "request", missing)
    with pytest.raises(ValueError, match="404"):
        remote.run()
    assert remote.release is None and not remote.uploads


def test_initial_release_scope(bundle):
    import tarfile
    from scope import check_scope

    archive, tag = bundle[:2]
    check_scope(archive, tag[1:])
    if tag == "v0.1.0":
        with tarfile.open(archive) as tar:
            names = set(tar.getnames())
            assert {Path(n).stem for n in names if n.startswith("plugins/modules/") and n.endswith(".py") and "__init__" not in n} == {
                "zone_info",
                "instance",
                "instance_info",
            }
            assert "plugins/inventory/instance.py" in names
            assert not any(n.startswith(("plugins/action/", "plugins/lookup/", "tests/", ".github/")) for n in names)
            assert "examples/mold/lab.yml" not in names


def test_refuse_extra_release_file(bundle, tmp_path):
    import tarfile
    from scope import check_scope

    archive, tag = bundle[:2]
    candidate = tmp_path / archive.name
    with tarfile.open(archive) as src, tarfile.open(candidate, "w:gz") as dst:
        for entry in src:
            dst.addfile(entry, src.extractfile(entry) if entry.isfile() else None)
        dst.addfile(tarfile.TarInfo("plugins/modules/unverified.py"))
    with pytest.raises(ValueError, match="Unexpected release contents"):
        check_scope(candidate, tag[1:])


def test_missing_version_profile_is_not_a_full_build(tmp_path, monkeypatch):
    from scope import stage

    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError):
        stage({"version": "1.2.3"}, tmp_path)
