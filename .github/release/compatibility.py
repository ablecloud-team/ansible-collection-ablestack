"""Exercise a clean install and in-place upgrade without publishing a release."""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

import yaml

from package import check, digest, identity
from scope import stage
from verify_install import inspect_installed, inspect_live, isolated_env, run

# Use the reviewed Mold candidate commit. Local tags can refer to CloudStack.
BASE_COMMIT = "40b31ecb0dd850c586e4963febe99e4addfb67ea"
BASE_INDEX = "469b77b5cba0f36f749e49bac0f3e332c346336a56791f11e1aca2098491dc5b"
MODULES = ("instance", "instance_info", "zone_info")
BASE = "0.1.0"
TARGET = "1.0.0"


def baseline(tmp):
    source = tmp / "baseline"
    source.mkdir()
    tree = subprocess.check_output(["git", "archive", BASE_COMMIT])
    with tarfile.open(fileobj=io.BytesIO(tree)) as tar:
        tar.extractall(source, filter="data")
    # Use the frozen packaging recipe, with no runner credentials or GITHUB_OUTPUT.
    run([sys.executable, ".github/release/package.py", "--out", str(tmp), "--tag", "v" + BASE], isolated_env(tmp), source)
    path = tmp / f"ablestack-mold-{BASE}.tar.gz"
    with tarfile.open(path) as tar:
        check(digest(tar.extractfile("FILES.json").read()) == BASE_INDEX, "Baseline file index differs from the reviewed candidate")
    return path


def target(tmp):
    info = yaml.safe_load(Path("galaxy.yml").read_text())
    identity(info, "v" + info["version"])
    source = tmp / "target"
    source.mkdir()
    stage(info, source)
    if info["version"] == BASE:
        print("SIMULATION: temporary version metadata only. No release artifact will be retained.", flush=True)
        info.update(version=TARGET, description="Local upgrade rehearsal only")
        (source / "galaxy.yml").write_text(yaml.safe_dump(info, allow_unicode=True))
    else:
        check(info["version"] == TARGET, "Review the compatibility baseline before changing release series")
    run(["ansible-galaxy", "collection", "build", str(source), "--output-path", str(tmp)], isolated_env(tmp), tmp)
    return tmp / f"ablestack-mold-{TARGET}.tar.gz"


def compare_fields(old, new, label, inputs=True):
    for name, previous in old.items():
        field = f"{label}.{name}"
        check(name in new, f"Removed {field}")
        current = new[name]
        for key in ("type", "elements", "default", "env", "returned", "vars", "ini"):
            check(previous.get(key) == current.get(key), f"Changed {field}.{key}")
        if inputs:
            check(previous.get("required", False) or not current.get("required"), f"New requirement: {field}")
            check(set(previous.get("aliases", [])) <= set(current.get("aliases", [])), f"Removed alias: {field}")
            if current.get("choices"):
                check(previous.get("choices") and set(previous["choices"]) <= set(current["choices"]), f"Restricted choices: {field}")
        children = "suboptions" if inputs else "contains"
        compare_fields(previous.get(children, {}), current.get(children, {}), field, inputs)
    if inputs:
        for name in new.keys() - old.keys():
            check(not new[name].get("required"), f"New requirement: {label}.{name}")


def compare(old, new):
    check(old.keys() == new.keys(), "Release plugin scope changed")
    for name, plugin in old.items():
        compare_fields(plugin["doc"]["options"], new[name]["doc"]["options"], name)
        compare_fields(plugin.get("return") or {}, new[name].get("return") or {}, name, inputs=False)


def install(base, source, version, *, upgrade=False, live=False):
    base.mkdir(exist_ok=True)
    env = isolated_env(base)
    folder = Path(env["ANSIBLE_COLLECTIONS_PATH"])
    installed = folder / "ansible_collections/ablestack/mold"
    check(installed.exists() == upgrade, "Unexpected installation state")
    command = ["ansible-galaxy", "collection", "install", "-p", str(folder)]
    if upgrade:
        command.append("--upgrade")
    if source is None:
        command.extend(["ablestack.mold:" + version, "--server", "https://galaxy.ansible.com/"])
    else:
        command.extend([str(source), "--offline"])
    run(command, env, base)
    docs, inventory = inspect_installed(base, installed, env, version, MODULES)
    docs["inventory.instance"] = inventory
    runtime = yaml.safe_load((installed / "meta/runtime.yml").read_text())
    check(runtime["requires_ansible"] == ">=2.19.0" and sorted(runtime["action_groups"]["mold"]) == list(MODULES), "Unexpected runtime contract")
    manifest = json.loads((installed / "FILES.json").read_text())
    files = {item["name"]: item["chksum_sha256"] for item in manifest["files"] if item["ftype"] == "file"}
    actual = {
        p.relative_to(installed).as_posix(): digest(p.read_bytes())
        for p in installed.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.name not in ("MANIFEST.json", "FILES.json")
    }
    check(actual == files, "Missing, stale or changed installed files")
    check(
        {
            name
            for name in files
            if name.startswith("plugins/") and "/__init__." not in name and not name.startswith(("plugins/doc_fragments/", "plugins/module_utils/"))
        }
        == {"plugins/inventory/instance.py", *(f"plugins/modules/{name}.py" for name in MODULES)},
        "Unapproved plugin in release",
    )
    probe = Path(__file__).resolve().with_name("probe.py")
    print(run([sys.executable, str(probe), str(folder)], dict(env, PYTHONPATH=str(folder)), base).strip())
    if live:
        inspect_live(base, installed, env.copy())
    return docs, actual


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Run read-only Mold checks after both installation paths")
    parser.add_argument("--galaxy", action="store_true", help="After publication only: install both versions from Galaxy without a local fallback")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="mold-compat-") as work:
        tmp = Path(work)
        if args.galaxy:
            check(yaml.safe_load(Path("galaxy.yml").read_text())["version"] == TARGET, "Use the reviewed 1.0.0 checkout")
            previous = current = None
        else:
            previous = baseline(tmp)
            current = target(tmp)
        old_docs, old_files = install(tmp / "upgrade", previous, BASE)
        new_docs, new_files = install(tmp / "upgrade", current, TARGET, upgrade=True, live=args.live)
        fresh_docs, fresh_files = install(tmp / "clean", current, TARGET, live=args.live)
        compare(old_docs, new_docs)
        compare(new_docs, fresh_docs)
        check(fresh_files == new_files, "Clean install and upgrade differ")
        print(f"PASS {BASE} -> {TARGET}, clean install, plugin contracts, {len(old_files)} baseline and {len(new_files)} target files")


if __name__ == "__main__":
    main()
