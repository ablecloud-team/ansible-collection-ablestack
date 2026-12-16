#!/usr/bin/python
# Copyright (c) 2026, ABLECLOUD
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

DOCUMENTATION = r"""
module: backup_restore
short_description: Restore a Mold NAS recovery point to a new stopped VM
description:
- Never overwrite the source VM. A matching target is reused only if tagged with the same recovery point.
author: ABLECLOUD (@dhslove)
version_added: 0.1.0
options:
  zone:
    description: Zone name or UUID.
    type: str
    required: true
  backup_id:
    description: Source recovery point UUID.
    type: str
    required: true
  name:
    description: Unique target VM name.
    type: str
    required: true
  network_ids:
    description: Target network UUIDs.
    type: list
    required: true
    elements: str
  service_offering_id:
    description: Target compute offering UUID.
    type: str
    required: true
extends_documentation_fragment:
- ablestack.mold.cloudstack
"""

EXAMPLES = r"""
- name: Restore a Mold NAS recovery point to a new stopped VM
  ablestack.mold.backup_restore:
    zone: example
    name: recovered
    backup_id: 12345678-1234-4234-8234-123456789abc
    network_ids:
    - 76543210-1234-4234-8234-123456789abc
    service_offering_id: 12345678-1234-4234-8234-123456789abc
"""

RETURN = r"""
instance:
  description: Restored VM identity and state when available.
  returned: on success
  type: dict
"""

import time

from ansible.module_utils.basic import AnsibleModule

from ..module_utils.cloudstack import cs_argument_spec
from ..module_utils.mold import BackupResource, project_fields


class Resource(BackupResource):
    def target(self):
        p = self.params
        rows = self.rows("listVirtualMachines", zoneid=self.get_zone("id"), keyword=p["name"])
        matches = [v for v in rows if p["name"].lower() in (v["name"].lower(), (v.get("displayname") or "").lower())]
        return self.single(matches, "target VM", required=False)

    def wait_for_target(self, vm_id):
        deadline = time.monotonic() + self.params["api_job_timeout"]
        while True:
            row = self.vm_by_id(vm_id)
            if row["state"] == "Stopped":
                return row
            remaining = deadline - time.monotonic()
            if row["state"] not in ("Restoring", "Creating", "Starting", "Stopping") or remaining <= 0:
                self.fail_json(msg="Could not confirm the new stopped VM. Inspect the restore before retrying.", target_id=vm_id)
            time.sleep(min(remaining, self.params["api_poll_interval"]))

    def run(self):
        p = self.params
        if not p["network_ids"] or not p["name"].strip():
            self.fail_json(msg="Target name and at least one network are required.")
        zone = self.get_zone("id")
        point = self.single([b for b in self.backups(zoneid=zone, id=p["backup_id"]) if b["id"] == p["backup_id"] and b.get("zoneid") == zone], "backup")
        if (
            not point.get("virtualmachineid")
            or point.get("provider") != "ablestack-nas"
            or point.get("status") != "BackedUp"
            or point.get("deletionpending")
            or point.get("vmrestoreavailable") is False
        ):
            self.fail_json(msg="This recovery point is not available for NAS restore.")
        marker = {"key": "mold_restore_source", "value": point["id"]}
        vm = self.target()
        if vm:
            if (
                vm["name"] != p["name"]
                or vm["id"] == point["virtualmachineid"]
                or not any(t.get("key") == marker["key"] and t.get("value") == marker["value"] for t in vm.get("tags", []))
            ):
                self.fail_json(msg="Target name is already in use. No VM was overwritten.")
        else:
            created = self.job(
                "createVMFromBackup",
                result_key="virtualmachine",
                backupid=point["id"],
                zoneid=zone,
                name=p["name"],
                displayname=p["name"],
                serviceofferingid=p["service_offering_id"],
                networkids=p["network_ids"],
                preserveip=False,
                startvm=False,
            )
            if not self.module.check_mode:
                if not created.get("id") or created["id"] == point["virtualmachineid"]:
                    self.fail_json(msg="A new restore target ID was not confirmed.")
                vm = self.wait_for_target(created["id"])
                if vm["name"] != p["name"] or vm.get("zoneid") != zone:
                    self.fail_json(msg="Could not confirm the new stopped VM. Inspect the restore before retrying.")
                self.job("createTags", resourceids=vm["id"], resourcetype="UserVm", tags=[marker])
        self.finish(instance=project_fields(vm or {}, "id name zoneid state serviceofferingid"))


def main():
    spec = cs_argument_spec()
    spec.update(
        zone=dict(type="str", required=True),
        backup_id=dict(type="str", required=True),
        name=dict(type="str", required=True),
        network_ids=dict(type="list", required=True, elements="str"),
        service_offering_id=dict(type="str", required=True),
    )
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
    )
    Resource(module).run()


if __name__ == "__main__":
    main()
