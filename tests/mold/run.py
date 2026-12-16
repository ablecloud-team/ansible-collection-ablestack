#!/usr/bin/env python3
# Copyright (c) 2026, ABLECLOUD
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Run one installed-collection acceptance pass from the approved controller."""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import tempfile
import time

from ansible.release import __version__

ROOT = Path(__file__).resolve().parents[2]
QUERIES = {
    "compute": "listServiceOfferings",
    "disk": "listDiskOfferings",
    "net": "listNetworks",
    "vm": "listVirtualMachines",
    "data": "listVolumes",
}


class Failure(Exception):
    """Only constant diagnostic strings are printed, never raw API output."""


def require(condition, message):
    if not condition:
        raise Failure(message)


def setting(name):
    value = os.environ.get(name)
    require(value and value.strip(), "Missing " + name)
    return value


def one(rows, selector, label):
    matches = [row for row in rows if selector in (row.get("id"), row.get("name"))]
    require(len(matches) == 1, "Missing or ambiguous " + label)
    return matches[0]


def inventory_id(host):
    # ansible-core 2.19 serializes unsafe strings as a tagged mapping.
    value = host.get("mold_id")
    return value.get("__ansible_unsafe") if isinstance(value, dict) else value


def check_output(output, credentials):
    for value in credentials:
        require(value not in output, "Credential detected in captured output")


class Run:
    def __init__(self, base):
        self.base = base
        self.prefix = "moldci-" + secrets.token_hex(8)
        self.ids = {}
        self.volumes = set()
        self.verified_clean = False
        self.api = None
        self.env = {
            "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
            "HOME": str(base),
            "ANSIBLE_HOME": str(base / "home"),
            "ANSIBLE_COLLECTIONS_PATH": str(base / "collections"),
            "ANSIBLE_COLLECTIONS_SCAN_SYS_PATH": "false",
            "ANSIBLE_INVENTORY_ANY_UNPARSED_IS_FAILED": "true",
            "ANSIBLE_NOCOLOR": "true",
            "LANG": "C.UTF-8",
        }
        self.credentials = (setting("MOLD_KEY"), setting("MOLD_SECRET"))
        self.vars = {"run_id": self.prefix}

    def command(self, *args):
        process = subprocess.run(args, cwd=self.base, env=self.env, capture_output=True, text=True, check=False)
        check_output(process.stdout + process.stderr, self.credentials)
        if process.returncode:
            # Use a known task name only, never echo callbacks or inventory.
            tasks = [line.split("]", 1)[0][6:] for line in process.stdout.splitlines() if line.startswith("TASK [")]
            failed = tasks[-1] if tasks else ""
            label = failed if failed and ("- name: " + failed + "\n") in self.play.read_text() else str(args[0])
            raise Failure("Failed step: " + label)
        return process.stdout

    @property
    def play(self):
        return ROOT / "tests/mold/lifecycle.yml"

    def install(self):
        self.command("ansible-galaxy", "collection", "build", str(ROOT))
        (archive,) = self.base.glob("ablestack-mold-*.tar.gz")
        self.command("ansible-galaxy", "collection", "install", str(archive), "--offline", "-p", self.env["ANSIBLE_COLLECTIONS_PATH"])
        sys.path.insert(0, self.env["ANSIBLE_COLLECTIONS_PATH"])
        from ansible_collections.ablestack.mold.plugins.module_utils.cloudstack_api import create_client

        self.env.update(
            MOLD_ENDPOINT=setting("MOLD_ENDPOINT"),
            MOLD_KEY=self.credentials[0],
            MOLD_SECRET=self.credentials[1],
            MOLD_POLL_INTERVAL="1",
            MOLD_JOB_TIMEOUT="300",
            MOLD_VALIDATE_CERTS="true",
        )
        if os.getenv("MOLD_VERIFY"):
            self.env["MOLD_VERIFY"] = os.path.abspath(os.environ["MOLD_VERIFY"])
        self.api = create_client(
            dict(
                api_url=self.env["MOLD_ENDPOINT"],
                api_key=self.credentials[0],
                api_secret=self.credentials[1],
                validate_certs=True,
                api_verify_ssl_cert=self.env.get("MOLD_VERIFY"),
            )
        )
        self.api.job_timeout = 300

    def rows(self, query, **params):
        return getattr(self.api, query)(fetch_list=True, **params)

    def playbook(self, path, *extra):
        self.command("ansible-playbook", "-i", "localhost,", str(path), "-e", json.dumps(self.vars), *extra)

    def preflight(self, apply):
        zone = one(self.rows("listZones"), setting("MOLD_TEST_ZONE"), "zone")
        self.vars.update(zone_id=zone["id"], mold_zone=zone["id"])
        self.playbook(ROOT / "examples/mold/inspect.yml")
        print("PASS authentication and inspection", flush=True)
        if not apply:
            return
        require(zone.get("allocationstate") == "Enabled" and zone.get("networktype") == "Advanced", "Expected an enabled Advanced zone")
        template = one(self.rows("listTemplates", zoneid=zone["id"], templatefilter="executable"), setting("MOLD_TEST_TEMPLATE"), "template")
        require(
            template.get("isready") and template.get("templatetype") == "USER" and template.get("hypervisor") == "KVM", "Expected a ready user KVM template"
        )
        pool = one(self.rows("listStoragePools", zoneid=zone["id"]), setting("MOLD_TEST_POOL"), "storage pool")
        require(pool.get("state") == "Up" and pool.get("type") in ("SharedMountPoint", "RBD"), "Expected an available shared pool")
        offering = one(self.rows("listNetworkOfferings", zoneid=zone["id"], state="Enabled"), setting("MOLD_TEST_NETWORK_OFFERING"), "network offering")
        require(
            offering.get("guestiptype") == "Isolated" and not offering.get("forvpc") and not offering.get("specifyvlan"),
            "Expected an isolated non-VPC network offering",
        )
        gateway = ipaddress.IPv4Address(setting("MOLD_TEST_GATEWAY"))
        require(gateway.is_private and int(gateway) % 256 == 1, "Use a private /24 test gateway ending in .1")
        self.vars.update(template_id=template["id"], pool_id=pool["id"], network_offering_id=offering["id"], gateway=str(gateway))
        for kind in QUERIES:
            require(not self.lookup(kind), "Run name collision")

    def lookup(self, kind):
        name = self.prefix + "-" + kind
        filters = {"keyword": name} if kind == "vm" else {"name": name}
        if kind in ("net", "vm", "data"):
            filters["zoneid"] = self.vars["zone_id"]
        matches = [r for r in self.rows(QUERIES[kind], **filters) if r.get("name") == name]
        require(len(matches) <= 1, "Ambiguous fixture " + kind)
        if not matches:
            return None
        row = matches[0]
        require(row["id"] == self.ids.get(kind, row["id"]), "Fixture identity changed: " + kind)
        if kind == "vm":
            require(row.get("templateid") == self.vars["template_id"] and row.get("state") == "Stopped", "Unexpected VM identity or power state")
        if kind == "data":
            require(row.get("type") == "DATADISK", "Unexpected volume type")
        if kind == "net":
            require(row.get("type") == "Isolated", "Unexpected network type")
        return row

    def capture(self):
        for kind in QUERIES:
            row = self.lookup(kind)
            require(row, "Missing fixture " + kind)
            self.ids[kind] = row["id"]
        self.volumes.update(v["id"] for v in self.rows("listVolumes", virtualmachineid=self.ids["vm"]))
        self.volumes.add(self.ids["data"])
        vm = self.lookup("vm")
        require(vm["serviceofferingid"] == self.ids["compute"] and [n["networkid"] for n in vm["nic"]] == [self.ids["net"]], "Unexpected VM placement")

    def inventory(self):
        path = self.base / "mold-instances.yml"
        path.write_text(json.dumps({"plugin": "ablestack.mold.instance", "filter_by_zone": self.vars["zone_id"], "filter_by_state": "Stopped"}))

        def cli(mode):
            return self.command("ansible-inventory", "-i", str(path), mode)

        hosts = json.loads(cli("--list"))["_meta"]["hostvars"]
        name = self.prefix + "-vm"
        require(
            inventory_id(hosts.get(name, {})) == self.ids["vm"] and any(line.strip().endswith("|--" + name) for line in cli("--graph").splitlines()),
            "Inventory mismatch",
        )

    def verify(self):
        vm = self.lookup("vm")
        vol = self.lookup("data")
        require(vm["displayname"] == self.prefix + "-updated", "VM update missing")
        require(
            vol.get("virtualmachineid") == vm["id"] and vol.get("cachemode") == "writeback" and vol.get("storageid") == self.vars["pool_id"], "Volume mismatch"
        )
        self.inventory()

    def cleanup(self):
        # Re-resolve after partial creation. Never detach from a different VM.
        vm = self.lookup("vm")
        data = self.lookup("data")
        if vm:
            for disk in self.rows("listVolumes", virtualmachineid=vm["id"]):
                require(disk.get("type") == "ROOT" or (data and disk["id"] == data["id"]), "Unexpected attached disk")
                self.volumes.add(disk["id"])
        if data:
            self.volumes.add(data["id"])
            if data.get("virtualmachineid"):
                require(vm and data["virtualmachineid"] == vm["id"], "Foreign attachment")
                self.api.detachVolume(id=data["id"], fetch_result=True)
            self.api.deleteVolume(id=data["id"], fetch_result=True)
        if vm:
            self.api.destroyVirtualMachine(id=vm["id"], expunge=True, fetch_result=True)
        for kind, command in (("net", "deleteNetwork"), ("disk", "deleteDiskOffering"), ("compute", "deleteServiceOffering")):
            row = self.lookup(kind)
            if row:
                getattr(self.api, command)(id=row["id"], fetch_result=True)
        for attempt in range(6):
            remaining = [k for k in QUERIES if self.lookup(k)]
            volumes = self.volumes.intersection(row["id"] for row in self.rows("listVolumes", zoneid=self.vars["zone_id"]))
            if not remaining and not volumes:
                self.verified_clean = True
                print("PASS cleanup, residual resources=0", flush=True)
                return
            time.sleep(2)
        raise Failure("Residual fixtures: " + ",".join(remaining) + ", volumes=" + str(len(volumes)))

    def run(self, apply, interrupt):
        print("Mold acceptance", self.prefix, sys.version.split()[0], __version__, flush=True)
        self.install()
        self.preflight(apply)
        if not apply:
            return
        try:
            self.playbook(self.play, "--tags", "create")
            self.capture()
            print("PASS creation, check mode and idempotency", flush=True)
            self.playbook(self.play, "--tags", "exercise")
            self.verify()
            print("PASS failed async job, update, read-back and inventory", flush=True)
            if interrupt:
                raise Failure("Injected failure after attachment")
            for kind in QUERIES:
                require(self.lookup(kind), "Fixture disappeared before teardown: " + kind)
            self.playbook(self.play, "--tags", "delete")
            require(not any(self.lookup(k) for k in QUERIES), "Module deletion left resources")
            print("PASS deletion and repeat", flush=True)
        finally:
            self.cleanup()


def interrupted(signum, frame):
    raise Failure("Interrupted")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Create disposable stopped VM, offerings, network and data disk")
    parser.add_argument("--inject-failure", action="store_true", help="Exit nonzero after checking emergency cleanup")
    args = parser.parse_args()
    if args.inject_failure and not args.apply:
        parser.error("--inject-failure requires --apply")
    signal.signal(signal.SIGTERM, interrupted)
    try:
        with tempfile.TemporaryDirectory(prefix="mold-test-") as tmp:
            Run(Path(tmp)).run(args.apply, args.inject_failure)
    except Failure as exc:
        print("FAIL", str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print("FAIL", type(exc).__name__, "Inspect the run prefix in Mold.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
