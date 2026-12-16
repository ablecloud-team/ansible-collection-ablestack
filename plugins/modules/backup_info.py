#!/usr/bin/python
# Copyright (c) 2026, ABLECLOUD
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

DOCUMENTATION = r"""
module: backup_info
short_description: Inspect Mold backups
description:
- Return recovery points visible to the caller. Excludes job logs and VM configuration details.
author: ABLECLOUD (@dhslove)
version_added: 0.1.0
options:
  zone:
    description: Zone name or UUID.
    type: str
    required: true
  vm_id:
    description: Filter by VM UUID.
    type: str
  backup_id:
    description: Filter by recovery point UUID.
    type: str
extends_documentation_fragment:
- ablestack.mold.cloudstack
"""

EXAMPLES = r"""
- name: Inspect Mold backups
  ablestack.mold.backup_info:
    zone: example
"""

RETURN = r"""
backups:
  description: Recovery point metadata.
  returned: on success
  type: list
  elements: dict
offerings:
  description: Visible backup offerings in the zone.
  returned: on success
  type: list
  elements: dict
"""

from ansible.module_utils.basic import AnsibleModule

from ..module_utils.cloudstack import cs_argument_spec
from ..module_utils.mold import BackupResource, project_fields


class Resource(BackupResource):
    def run(self):
        zone = self.get_zone("id")
        backups = self.backups(zoneid=zone, virtualmachineid=self.params.get("vm_id"), id=self.params.get("backup_id"))
        offerings = self.rows("listBackupOfferings", zoneid=zone)
        self.finish(
            backups=[self.summary(b) for b in backups], offerings=[project_fields(o, "id name zoneid provider allowuserdrivenbackups") for o in offerings]
        )


def main():
    spec = cs_argument_spec()
    spec.update(zone=dict(type="str", required=True), vm_id=dict(type="str"), backup_id=dict(type="str"))
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
    )
    Resource(module).run()


if __name__ == "__main__":
    main()
