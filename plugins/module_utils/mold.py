# Copyright (c) 2026, ABLECLOUD
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from .cloudstack import AnsibleCloudStack


def project_fields(row, fields):
    return {field: row[field] for field in fields.split() if field in row}


class MoldResource(AnsibleCloudStack):
    """Common selection and synchronous job handling for Mold operations."""

    @property
    def params(self):
        return self.module.params

    def rows(self, command, **filters):
        return self.query_api(command, fetch_list=True, **filters) or []

    def single(self, rows, label, required=True):
        if len(rows) > 1:
            self.fail_json(msg="Multiple matches for %s. Narrow the selection." % label)
        if not rows and required:
            self.fail_json(msg="No accessible %s matched the selector." % label)
        return rows[0] if rows else None

    def vm_by_id(self, vm_id):
        return self.single([v for v in self.rows("listVirtualMachines", id=vm_id) if v.get("id") == vm_id], "VM")

    def job(self, command, result_key=None, **arguments):
        self.result["changed"] = True
        if self.module.check_mode:
            return
        response = self.query_api(command, **arguments)
        if not isinstance(response, dict) or not response.get("jobid"):
            self.fail_json(msg="%s did not return a job ID. Check the server before retrying." % command)
        return self.poll_job(response, result_key)

    def finish(self, **values):
        self.module.exit_json(**dict(self.result, **values))


class SharedFSResource(MoldResource):
    def filesystems(self):
        zone = self.get_zone("id")
        name = self.params.get("name")
        fs_id = self.params.get("id")
        rows = self.rows("listSharedFileSystems", zoneid=zone)
        for row in rows:
            if len(row.get("nic") or []) == 1:
                row.setdefault("networkid", row["nic"][0].get("networkid"))
        return [row for row in rows if row.get("zoneid") == zone and (not name or row["name"] == name) and (not fs_id or row["id"] == fs_id)]

    @staticmethod
    def summary(row):
        return project_fields(
            row,
            "id name state vmstate description zoneid virtualmachineid serviceofferingid networkid networkmode ipaddress "
            "diskofferingid storageid volumeid size filesystem provider backingmode creationstage creationrequestid creationerrorcode creationjobid",
        )

    def deletion_plan(self, row):
        response = self.query_api("getSharedFileSystemDeletionImpact", id=row["id"])
        plan = response.get("sharedfsdeletion", response).get("result") or {}
        if not plan.get("fingerprint") or plan.get("sharedfsuuid") != row["id"] or plan.get("name") != row["name"]:
            self.fail_json(msg="Cannot verify the SharedFS deletion plan and resource identity.")
        result = project_fields(plan, "fingerprint supported blocked rootdeleteprotected")
        result["volumes"] = [project_fields(item, "uuid type deletable") for item in plan.get("volumes", [])]
        return result


class BackupResource(MoldResource):
    def backups(self, **filters):
        return self.rows("listBackups", **filters)

    @staticmethod
    def summary(row):
        return project_fields(
            row,
            "id name virtualmachineid virtualmachinename zoneid status created size type provider backupofferingid "
            "backupofferingname restoreavailable vmrestoreavailable deletionpending deleteallowed",
        )
