#!/usr/bin/python
# Copyright (c) 2026, ABLECLOUD
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

DOCUMENTATION = r"""
module: shared_fs_info
short_description: Inspect Mold SharedFS resources
description:
- List visible shared filesystems in the requested zone. Optionally inspect the deletion impact of one resource.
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
  id:
    description: SharedFS UUID.
    type: str
  deletion_impact:
    description: Return a deletion plan for a specific UUID.
    type: bool
    default: false
extends_documentation_fragment:
- ablestack.mold.cloudstack
"""

EXAMPLES = r"""
- name: Inspect Mold SharedFS resources
  ablestack.mold.shared_fs_info:
    zone: example
"""

RETURN = r"""
filesystems:
  description: Selected shared filesystems and their status.
  returned: on success
  type: list
  elements: dict
"""

from ansible.module_utils.basic import AnsibleModule

from ..module_utils.cloudstack import cs_argument_spec
from ..module_utils.mold import SharedFSResource


class Resource(SharedFSResource):
    def run(self):
        if self.params["deletion_impact"] and not self.params.get("id"):
            self.fail_json(msg="deletion_impact requires id.")
        filesystems = []
        for row in self.filesystems():
            item = self.summary(row)
            if self.params["deletion_impact"]:
                item["deletion_plan"] = self.deletion_plan(row)
            filesystems.append(item)
        self.finish(filesystems=filesystems)


def main():
    spec = cs_argument_spec()
    spec.update(zone=dict(type="str", required=True), name=dict(type="str"), id=dict(type="str"), deletion_impact=dict(type="bool", default=False))
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
    )
    Resource(module).run()


if __name__ == "__main__":
    main()
