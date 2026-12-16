#!/usr/bin/python
# Copyright (c) 2026, ABLECLOUD
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

DOCUMENTATION = r"""
module: instance_migration
short_description: Migrate a running Mold VM to an eligible host
description:
- Perform host-only migration after checking the current placement and migration candidates. Storage motion is not
  supported.
author: ABLECLOUD (@dhslove)
version_added: 0.1.0
options:
  vm_id:
    description: UUID of the source VM.
    type: str
    required: true
  host_id:
    description: Target host UUID.
    type: str
    required: true
extends_documentation_fragment:
- ablestack.mold.cloudstack
"""

EXAMPLES = r"""
- name: Migrate a running Mold VM to an eligible host
  ablestack.mold.instance_migration:
    vm_id: 12345678-1234-4234-8234-123456789abc
    host_id: 76543210-1234-4234-8234-123456789abc
"""

RETURN = r"""
instance:
  description: Observed VM placement.
  returned: on success
  type: dict
target_host_id:
  description: Requested host UUID.
  returned: on success
  type: str
"""

from ansible.module_utils.basic import AnsibleModule

from ..module_utils.cloudstack import cs_argument_spec
from ..module_utils.mold import MoldResource, project_fields


class Resource(MoldResource):
    def run(self):
        target = self.params["host_id"]
        vm = self.vm_by_id(self.params["vm_id"])
        if vm.get("state") != "Running" or not vm.get("hostid"):
            self.fail_json(msg="A running VM and visible host ID are required.")
        if vm["hostid"] != target:
            candidates = self.rows("findHostsForMigration", virtualmachineid=vm["id"])
            selected = self.single([h for h in candidates if h["id"] == target], "migration target")
            if selected.get("suitableformigration") is not True or selected.get("requiresStorageMotion") is not False:
                self.fail_json(msg="Target must be eligible for host-only migration.")
            self.job("migrateVirtualMachine", virtualmachineid=vm["id"], hostid=target)
            if not self.module.check_mode:
                vm = self.vm_by_id(vm["id"])
                if vm.get("hostid") != target or vm.get("state") != "Running":
                    self.fail_json(msg="Migration finished without confirming the requested running placement.")
        self.finish(instance=project_fields(vm, "id name state hostid hostname zoneid"), target_host_id=target)


def main():
    spec = cs_argument_spec()
    spec.update(vm_id=dict(type="str", required=True), host_id=dict(type="str", required=True))
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
    )
    Resource(module).run()


if __name__ == "__main__":
    main()
