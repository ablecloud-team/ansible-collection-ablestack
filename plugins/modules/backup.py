#!/usr/bin/python
# Copyright (c) 2026, ABLECLOUD
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

DOCUMENTATION = r"""
module: backup
short_description: Manage Mold NAS backup enrollment and recovery points
description:
- Assign an offering explicitly before creating a named backup. Removal refuses dependent recovery points and never
  forces deletion.
author: ABLECLOUD (@dhslove)
version_added: 0.1.0
options:
  vm_id:
    description: UUID of the source VM.
    type: str
    required: true
  state:
    description: Desired enrollment or backup state.
    type: str
    default: present
    choices:
    - assigned
    - unassigned
    - present
    - absent
  offering_id:
    description: Backup offering UUID. Required for assignment and unassignment.
    type: str
  name:
    description: Unique backup name within the VM. Required for present and absent.
    type: str
  confirm_backup_id:
    description: Exact recovery point UUID required for removal.
    type: str
  quiesce:
    description: Request a guest filesystem freeze when taking the backup.
    type: bool
    default: false
extends_documentation_fragment:
- ablestack.mold.cloudstack
"""

EXAMPLES = r"""
- name: Manage Mold NAS backup enrollment and recovery points
  ablestack.mold.backup:
    vm_id: 12345678-1234-4234-8234-123456789abc
    name: before-upgrade
"""

RETURN = r"""
backup:
  description: Observed recovery point if present.
  returned: on success
  type: dict
offering_id:
  description: VM backup offering UUID when enrolled.
  returned: on success
  type: str
"""

import time

from ansible.module_utils.basic import AnsibleModule

from ..module_utils.cloudstack import cs_argument_spec
from ..module_utils.mold import BackupResource


class Resource(BackupResource):
    def enrollment(self, vm, current):
        desired = self.params["offering_id"]
        if not desired:
            self.fail_json(msg="Enrollment changes require offering_id.")
        if current and current != desired:
            self.fail_json(msg="The VM is enrolled in a different offering.")
        if self.params["state"] == "assigned":
            offers = self.rows("listBackupOfferings", zoneid=vm["zoneid"])
            offer = self.single([o for o in offers if o["id"] == desired], "backup offering")
            if offer.get("provider") != "ablestack-nas" or not offer.get("allowuserdrivenbackups"):
                self.fail_json(msg="Select an ABLESTACK NAS offering allowing manual backups.")
            if not current:
                compute = self.rows("listServiceOfferings", id=vm["serviceofferingid"])
                if any(o.get("shareable") for o in compute if o["id"] == vm["serviceofferingid"]):
                    self.fail_json(msg="Mold NAS backup requires a compute offering with shareable=false.")
                self.job("assignVirtualMachineToBackupOffering", virtualmachineid=vm["id"], backupofferingid=desired)
        else:
            if current:
                if self.backups(virtualmachineid=vm["id"]) or self.rows("listBackupSchedule", virtualmachineid=vm["id"]):
                    self.fail_json(msg="Unassignment requires a VM without recovery points or schedules.")
                self.job("removeVirtualMachineFromBackupOffering", virtualmachineid=vm["id"], forced=False)
            desired = None
        observed = self.vm_by_id(vm["id"]).get("backupofferingid") if self.result["changed"] and not self.module.check_mode else current
        if not self.module.check_mode and observed != desired:
            self.fail_json(msg="Backup enrollment change was not confirmed.")
        self.finish(backup={}, offering_id=observed)

    def find_point(self):
        matches = [
            b
            for b in self.backups(virtualmachineid=self.params["vm_id"])
            if b.get("name") == self.params["name"] and b.get("virtualmachineid") == self.params["vm_id"]
        ]
        return self.single(matches, "backup", required=False)

    def wait_for_point(self, point):
        # A successful createBackup job only acknowledges scheduling on NAS.
        pending = ("Allocated", "Queued", "BackingUp", "ReadyForImageTransfer", "FinalizingImageTransfer")
        deadline = time.monotonic() + self.params["api_job_timeout"]
        while not point or point.get("status") in pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.fail_json(msg="Backup is still pending. Inspect backup_info before retrying.")
            time.sleep(min(remaining, self.params["api_poll_interval"]))
            point = self.find_point()
        if point.get("status") != "BackedUp":
            self.fail_json(msg="The named recovery point is not usable. Inspect backup_info.")
        return point

    def remove(self, point):
        if not self.params.get("confirm_backup_id") or self.params["confirm_backup_id"] != point["id"]:
            self.fail_json(msg="Removal requires a matching confirm_backup_id.")
        plan = self.query_api("getBackupDeletionPlan", id=point["id"], forced=False).get("backupdeletionplan", {})
        if (
            point.get("provider") != "ablestack-nas"
            or plan.get("provider") != point["provider"]
            or plan.get("id") != point["id"]
            or plan.get("forced") is not False
            or plan.get("state") != "READY"
            or not plan.get("deletionplan")
            or plan.get("dependentbackup") != []
            or [item.get("id") for item in plan.get("backup", [])] != [point["id"]]
        ):
            self.fail_json(msg="Backup deletion requires a verified single-point plan without dependencies.")
        self.job("deleteBackup", id=point["id"], deletionplan=plan["deletionplan"], forced=False)
        if not self.module.check_mode and self.find_point():
            self.fail_json(msg="Backup deletion is not yet confirmed.")

    def run(self):
        vm = self.vm_by_id(self.params["vm_id"])
        current = vm.get("backupofferingid")
        state = self.params["state"]
        if state in ("assigned", "unassigned"):
            return self.enrollment(vm, current)
        if not self.params["name"]:
            self.fail_json(msg="A backup name is required.")
        point = self.find_point()
        if state == "absent":
            if point:
                self.remove(point)
                if not self.module.check_mode:
                    point = None
        else:
            if not point:
                if not current or vm.get("backupprovider") != "ablestack-nas":
                    self.fail_json(msg="Enroll the VM in an ABLESTACK NAS offering first.")
                self.job("createBackup", virtualmachineid=vm["id"], name=self.params["name"], quiescevm=self.params["quiesce"])
            if not self.module.check_mode:
                point = self.wait_for_point(point)
        self.finish(backup=self.summary(point or {}), offering_id=current)


def main():
    spec = cs_argument_spec()
    spec.update(
        vm_id=dict(type="str", required=True),
        state=dict(type="str", default="present", choices=["assigned", "unassigned", "present", "absent"]),
        offering_id=dict(type="str"),
        name=dict(type="str"),
        confirm_backup_id=dict(type="str"),
        quiesce=dict(type="bool", default=False),
    )
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
    )
    Resource(module).run()


if __name__ == "__main__":
    main()
