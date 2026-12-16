#!/usr/bin/python
# Copyright (c) 2026, ABLECLOUD
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

DOCUMENTATION = r"""
module: shared_fs
short_description: Manage Mold SharedFS lifecycle
description:
- Create with new storage or manage an existing filesystem. Deletion requires a stopped resource and preserves DATA
  unless explicitly selected.
author: ABLECLOUD (@dhslove)
version_added: 0.1.0
options:
  zone:
    description: Zone name or UUID.
    type: str
    required: true
  name:
    description: Exact SharedFS name.
    type: str
    required: true
  id:
    description: Existing UUID. Supplying this prevents creation. Required for removal.
    type: str
  state:
    description: Use resume with the original request UUID for interrupted creation. Absent expunges a stopped resource after plan confirmation.
    type: str
    default: present
    choices:
    - present
    - started
    - stopped
    - resume
    - absent
  description:
    description: Description of the shared filesystem.
    type: str
  network_id:
    description: Network UUID for creation.
    type: str
  service_offering_id:
    description: Fixed eligible compute offering UUID.
    type: str
  disk_offering_id:
    description: Disk offering UUID for the new data disk.
    type: str
  storage_pool:
    description: Primary storage name or UUID for initial allocation.
    type: str
  size:
    description: Data disk size in GiB for a custom offering.
    type: int
  filesystem:
    description: Filesystem format for a new data disk.
    type: str
    default: XFS
    choices:
    - XFS
    - EXT4
  network_mode:
    description: Network mode for creation.
    type: str
    default: DHCP
    choices:
    - DHCP
    - STATIC
  ip_cidr:
    description: Static IPv4 address and prefix for an L2 network.
    type: str
  gateway:
    description: Static gateway.
    type: str
  dns1:
    description: Primary DNS for static addressing.
    type: str
  dns2:
    description: Secondary DNS for static addressing.
    type: str
  request_id:
    description: Stable request UUID for creation or a separate UUID for deletion. Reuse only for the same operation.
    type: str
  plan_fingerprint:
    description: Approved fingerprint from shared_fs_info for removal.
    type: str
  confirm_name:
    description: Retype the exact name to confirm removal.
    type: str
  delete_volume_ids:
    description: Explicitly approved DATA volume UUIDs. Other DATA volumes are preserved.
    type: list
    elements: str
  confirm_data_loss:
    description: Confirm permanent deletion of the selected DATA volumes.
    type: bool
    default: false
extends_documentation_fragment:
- ablestack.mold.cloudstack
"""

EXAMPLES = r"""
- name: Manage Mold SharedFS lifecycle
  ablestack.mold.shared_fs:
    zone: example
    name: team-files
    state: started
    id: 12345678-1234-4234-8234-123456789abc
"""

RETURN = r"""
shared_fs:
  description: Observed SharedFS resource, or an empty dictionary if absent.
  returned: on success
  type: dict
"""

from ansible.module_utils.basic import AnsibleModule

from ..module_utils.cloudstack import cs_argument_spec
from ..module_utils.mold import SharedFSResource


class Resource(SharedFSResource):
    def create(self):
        p = self.params
        self.module.fail_on_missing_params(required_params=["request_id", "network_id", "service_offering_id", "disk_offering_id"])
        if p["size"] is not None and p["size"] <= 0:
            self.fail_json(msg="size must be positive.")
        if p["network_mode"] == "STATIC" and not p["ip_cidr"]:
            self.fail_json(msg="STATIC requires ip_cidr.")
        if p["network_mode"] == "DHCP" and any(p[k] for k in ("ip_cidr", "gateway", "dns1", "dns2")):
            self.fail_json(msg="Static network options cannot be used with DHCP.")
        zone = self.get_zone("id")
        offerings = self.rows("listSharedFileSystemServiceOfferings", zoneid=zone)
        choice = self.single([o for o in offerings if o.get("offering", {}).get("id") == p["service_offering_id"]], "SharedFS offering")
        eligibility = choice.get("eligibility", {})
        if not eligibility.get("selectable") or eligibility.get("inputrequired"):
            self.fail_json(msg="Choose an eligible fixed SharedFS offering.")
        self.job(
            "createSharedFileSystem",
            name=p["name"],
            zoneid=zone,
            description=p["description"],
            requestid=p["request_id"],
            diskofferingid=p["disk_offering_id"],
            serviceofferingid=p["service_offering_id"],
            networkid=p["network_id"],
            storageid=self.storage_pool_id(p["storage_pool"]),
            size=p["size"],
            filesystem=p["filesystem"],
            networkmode=p["network_mode"],
            ipcidr=p["ip_cidr"],
            gateway=p["gateway"],
            dns1=p["dns1"],
            dns2=p["dns2"],
            initialfilebacking=True,
        )
        if self.module.check_mode:
            return {}
        row = self.single(self.filesystems(), "created SharedFS")
        if row.get("creationrequestid") != p["request_id"]:
            self.fail_json(msg="Cannot confirm SharedFS creation request.")
        if row.get("state") != "Ready" or row.get("creationstage") != "READY":
            self.fail_json(msg="Inspect shared_fs_info and resume the same creation request.", shared_fs=self.summary(row))
        return row

    def remove(self, row):
        p = self.params
        if row["state"] != "Stopped":
            self.fail_json(msg="Stop the SharedFS before removing it.")
        self.module.fail_on_missing_params(required_params=["id", "request_id", "confirm_name", "plan_fingerprint"])
        plan = self.deletion_plan(row)
        if p["confirm_name"] != row["name"] or p["plan_fingerprint"] != plan["fingerprint"]:
            self.fail_json(msg="SharedFS name or deletion plan changed. Review the current impact.")
        if plan.get("blocked") or plan.get("rootdeleteprotected") or plan.get("supported") is False:
            self.fail_json(msg="SharedFS removal is blocked.")
        selected = p["delete_volume_ids"] or []
        allowed = {v["uuid"] for v in plan["volumes"] if v.get("deletable") and v.get("type") == "DATADISK"}
        if selected and (not p["confirm_data_loss"] or not set(selected).issubset(allowed)):
            self.fail_json(msg="Confirm data loss and select only deletable DATA volumes.")
        self.job(
            "destroySharedFileSystem",
            id=row["id"],
            requestid=p["request_id"],
            expunge=True,
            forced=False,
            planfingerprint=plan["fingerprint"],
            confirmresource=p["confirm_name"],
            volumepolicy="DELETE_SELECTED" if selected else "PRESERVE",
            deletevolumeids=selected or None,
            confirmdataloss=bool(selected),
        )
        if not self.module.check_mode and self.filesystems():
            self.fail_json(msg="SharedFS removal has not been confirmed. Inspect its deletion operation.")

    def run(self):
        p = self.params
        state = p["state"]
        if not p["name"].strip():
            self.fail_json(msg="A non-empty SharedFS name is required.")
        row = self.single(self.filesystems(), "SharedFS", required=False)
        if state == "absent":
            if row:
                self.remove(row)
            self.finish(shared_fs=self.summary(row) if row and self.module.check_mode else {})
            return
        if row is None:
            if p["id"] or state != "present":
                self.fail_json(msg="SharedFS not found. Use present without id to create.")
            row = self.create()
        elif state == "resume":
            if not p["id"] or not p["request_id"] or row.get("creationrequestid") != p["request_id"] or row.get("backingmode") != "NEW":
                self.fail_json(msg="Resume requires the original UUIDs and a newly allocated backing volume.")
            if row.get("creationstage") != "READY":
                self.job("resumeSharedFileSystemCreation", id=row["id"], requestid=p["request_id"], action="CONTINUE")
                if not self.module.check_mode:
                    row = self.single(self.filesystems(), "resumed SharedFS")
                    if row.get("creationstage") != "READY":
                        self.fail_json(msg="SharedFS preparation is not complete. Inspect shared_fs_info before resuming.")
        elif state == "present":
            if row.get("state") not in ("Ready", "Stopped"):
                self.fail_json(msg="SharedFS is not ready. Check creationstage and the original request before resuming.")
            for option, field in (
                ("network_id", "networkid"),
                ("service_offering_id", "serviceofferingid"),
                ("disk_offering_id", "diskofferingid"),
                ("request_id", "creationrequestid"),
            ):
                if p[option] and row.get(field) != p[option]:
                    self.fail_json(msg="Existing SharedFS does not match " + option)
            if p["description"] is not None and row.get("description") != p["description"]:
                self.result["changed"] = True
                if not self.module.check_mode:
                    self.query_api("updateSharedFileSystem", id=row["id"], description=p["description"])
                    row = self.single(self.filesystems(), "updated SharedFS")
                    if row.get("description") != p["description"]:
                        self.fail_json(msg="SharedFS description change was not confirmed.")
        else:
            desired = "Ready" if state == "started" else "Stopped"
            if row["state"] not in ("Ready", "Stopped"):
                self.fail_json(msg="SharedFS is not in a stable state.")
            if row["state"] != desired:
                self.job("startSharedFileSystem" if state == "started" else "stopSharedFileSystem", id=row["id"])
                if not self.module.check_mode:
                    row = self.single(self.filesystems(), "SharedFS")
                    if row["state"] != desired:
                        self.fail_json(msg="SharedFS state change was not confirmed.")
        self.finish(shared_fs=self.summary(row))


def main():
    spec = cs_argument_spec()
    spec.update(
        zone=dict(type="str", required=True),
        name=dict(type="str", required=True),
        id=dict(type="str"),
        state=dict(type="str", default="present", choices=["present", "started", "stopped", "resume", "absent"]),
        description=dict(type="str"),
        network_id=dict(type="str"),
        service_offering_id=dict(type="str"),
        disk_offering_id=dict(type="str"),
        storage_pool=dict(type="str"),
        size=dict(type="int"),
        filesystem=dict(type="str", default="XFS", choices=["XFS", "EXT4"]),
        network_mode=dict(type="str", default="DHCP", choices=["DHCP", "STATIC"]),
        ip_cidr=dict(type="str"),
        gateway=dict(type="str"),
        dns1=dict(type="str"),
        dns2=dict(type="str"),
        request_id=dict(type="str"),
        plan_fingerprint=dict(type="str"),
        confirm_name=dict(type="str"),
        delete_volume_ids=dict(type="list", elements="str"),
        confirm_data_loss=dict(type="bool", default=False),
    )
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
    )
    Resource(module).run()


if __name__ == "__main__":
    main()
