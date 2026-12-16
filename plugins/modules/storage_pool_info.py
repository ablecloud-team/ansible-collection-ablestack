#!/usr/bin/python
# Copyright (c) 2026, ABLECLOUD
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

DOCUMENTATION = r"""
module: storage_pool_info
short_description: List Mold primary storage pools
description:
- Inspect Glue RBD and GFS candidates without exposing storage connection credentials.
author: ABLECLOUD (@dhslove)
version_added: 0.1.0
options:
  zone:
    description: Zone name or UUID.
    type: str
    required: true
  name:
    description: Exact pool name or UUID.
    type: str
  pool_type:
    description: Mold storage type.
    type: str
    choices:
    - RBD
    - SharedMountPoint
extends_documentation_fragment:
- ablestack.mold.cloudstack
"""

EXAMPLES = r"""
- name: List Mold primary storage pools
  ablestack.mold.storage_pool_info:
    zone: example
    pool_type: SharedMountPoint
"""

RETURN = r"""
pools:
  description: Pool identity, type, scope, capacity in bytes and shared mount path when available.
  returned: on success
  type: list
  elements: dict
"""

from ansible.module_utils.basic import AnsibleModule

from ..module_utils.cloudstack import cs_argument_spec
from ..module_utils.mold import MoldResource, project_fields


class Resource(MoldResource):
    def run(self):
        selector = self.params["name"]
        kind = self.params["pool_type"]
        pools = []
        for pool in self.rows("listStoragePools", zoneid=self.get_zone("id")):
            if selector and selector not in (pool["id"], pool["name"]):
                continue
            if kind and pool.get("type") != kind:
                continue
            fields = "id name type scope zoneid clusterid state provider disksizetotal disksizeused disksizeallocated overprovisionfactor"
            if pool.get("type") == "SharedMountPoint":
                fields += " path"
            pools.append(project_fields(pool, fields))
        self.finish(pools=pools)


def main():
    spec = cs_argument_spec()
    spec.update(zone=dict(type="str", required=True), name=dict(type="str"), pool_type=dict(type="str", choices=["RBD", "SharedMountPoint"]))
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
    )
    Resource(module).run()


if __name__ == "__main__":
    main()
