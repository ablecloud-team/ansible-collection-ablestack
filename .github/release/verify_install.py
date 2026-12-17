"""Verify a release archive or, after publication, a pinned Galaxy installation."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import yaml

from package import check, digest, identity, verify
from scope import check_scope, paths


def run(command, env, cwd):
    result = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True, timeout=180, check=False)
    for key in ("MOLD_KEY", "MOLD_SECRET"):
        if env.get(key):
            check(env[key] not in result.stdout + result.stderr, "Credential detected in command output")
    check(result.returncode == 0, command[0] + " failed. Check the connection, version and permissions.")
    return result.stdout


def value(item):
    return item.get("__ansible_unsafe") if isinstance(item, dict) else item


def inspect_live(base, installed, env):
    for name in ("MOLD_ENDPOINT", "MOLD_KEY", "MOLD_SECRET"):
        check(os.environ.get(name), "Missing " + name)
        env[name] = os.environ[name]
    if os.getenv("MOLD_VERIFY"):
        env["MOLD_VERIFY"] = str(Path(os.environ["MOLD_VERIFY"]).resolve())
    env["MOLD_VALIDATE_CERTS"] = "true"
    inv = str(installed / "examples/inventory/mold-instances.yml")
    cli = ["ansible-inventory", "-i", inv]
    hosts = json.loads(run(cli + ["--list"], env, base))["_meta"]["hostvars"]
    graph = run(cli + ["--graph"], env, base)
    check(hosts, "No running guest with a default IPv4 address available for verification")
    check(all(any(line.strip().endswith("|--" + key) for line in graph.splitlines()) for key in hosts), "Inventory graph mismatch")
    # Use a unique inventory host rather than a hard-coded lab identity.
    guest = next((h for name, h in hosts.items() if value(h["name"]) == name), None)
    check(guest is not None, "No unambiguous VM name available")
    check(value(guest["state"]) == "Running" and value(guest["ansible_host"]) == value(guest["v4_default_ip"]), "Unexpected guest state or NIC")
    args = {"mold_zone": value(guest["zone_id"]), "vm_name": value(guest["name"])}
    cli = ["ansible-playbook", "-i", "localhost,"]
    for example in ("mold/zones.yml", "compute/show.yml"):
        output = run(cli + [str(installed / "examples" / example), "-e", json.dumps(args)], env, base)
        check("changed=0" in output and "failed=0" in output, "Unexpected playbook recap")
        check((args["mold_zone"] if example.startswith("mold/") else value(guest["mold_id"])) in output, "Read-back UUID mismatch")
    print(f"Verified {len(hosts)} inventory hosts, zone and VM read-back. No changes.")


def isolated_env(base):
    folder = base / "collections"
    return dict(
        PATH=os.environ["PATH"],
        HOME=str(base),
        LANG="C.UTF-8",
        ANSIBLE_HOME=str(base / "home"),
        ANSIBLE_COLLECTIONS_PATH=str(folder),
        ANSIBLE_COLLECTIONS_SCAN_SYS_PATH="false",
        ANSIBLE_INVENTORY_ANY_UNPARSED_IS_FAILED="true",
        ANSIBLE_NOCOLOR="true",
    )


def inspect_installed(base, installed, env, version, modules):
    tag = "v" + version
    filename = f"ablestack-mold-{version}.tar.gz"
    manifest = json.loads((installed / "MANIFEST.json").read_text())
    check(identity(manifest["collection_info"], tag) == filename, "Wrong installed version")
    names = {"ablestack.mold." + name for name in modules}
    docs = json.loads(run(["ansible-doc", "-j", *sorted(names)], env, base))
    listed = run(["ansible-doc", "-l", "ablestack.mold"], env, base)
    check(set(docs) == names == {line.split()[0] for line in listed.splitlines() if line.strip()}, "Installed module set differs")
    inventory = json.loads(run(["ansible-doc", "-t", "inventory", "-j", "ablestack.mold.instance"], env, base))
    check(set(inventory) == {"ablestack.mold.instance"}, "Missing inventory")
    for entry in [*docs.values(), *inventory.values()]:
        check(Path(entry["doc"]["filename"]).resolve().is_relative_to(installed), "Unexpected external plugin")
    for example in sorted((installed / "examples").rglob("*.yml")):
        if not example.name.endswith("mold-instances.yml"):
            run(["ansible-playbook", "-i", "localhost,", "--syntax-check", str(example)], env, base)
    print(f"Verified ablestack.mold {version}, {len(modules)} modules and dynamic inventory in an isolated installation.")
    return docs, inventory["ablestack.mold.instance"]


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--archive", type=Path)
    source.add_argument("--galaxy", action="store_true", help="Download the pinned version after publication")
    parser.add_argument("--live", action="store_true", help="Run read-only checks with runtime Mold credentials")
    args = parser.parse_args()
    info = yaml.safe_load(Path("galaxy.yml").read_text())
    version = info["version"]
    tag = "v" + version
    filename = identity(info, tag)
    modules = paths(version)[2]
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        folder = base / "collections"
        installed = folder / "ansible_collections/ablestack/mold"
        env = isolated_env(base)
        if args.archive:
            archive = args.archive.resolve()
            sha = digest(archive.read_bytes())
            check(archive.with_name("SHA256SUMS").read_text() == f"{sha}  {filename}\n", "Incorrect SHA256SUMS")
            verify(archive, tag, sha)
            check_scope(archive, version)
            spec = [str(archive), "--offline"]
        else:
            spec = ["ablestack.mold:" + version, "--server", "https://galaxy.ansible.com/"]
        run(["ansible-galaxy", "collection", "install", *spec, "-p", str(folder)], env, base)
        inspect_installed(base, installed, env, version, modules)
        if args.live:
            inspect_live(base, installed, env)


if __name__ == "__main__":
    main()
