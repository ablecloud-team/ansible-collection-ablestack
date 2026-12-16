#!/usr/bin/python
# -*- coding: utf-8 -*-
#
# Copyright (c) 2017, Marc-Aurèle Brothier @marcaurele
# Copyright (c) 2017, René Moser <mail@renemoser.net>
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type


DOCUMENTATION = """
---
module: instance_nic
short_description: Manages NICs of an instance on Apache CloudStack based clouds.
description:
    - Add and remove nic to and from network
author:
  - Marc-Aurèle Brothier (@marcaurele)
  - René Moser (@resmo)
version_added: 0.1.0
options:
  vm:
    description:
      - Name of instance.
    required: true
    type: str
    aliases: [ name ]
  network:
    description:
      - Name of the network.
    type: str
    required: true
  enabled:
    description:
      - Set the KVM NIC link state. Requires I(poll_async=true).
    type: bool
  ip_address:
    description:
      - IP address to be used for the nic.
    type: str
  vpc:
    description:
      - Name of the VPC the I(vm) is related to.
    type: str
  domain:
    description:
      - Domain the instance is related to.
    type: str
  account:
    description:
      - Account the instance is related to.
    type: str
  project:
    description:
      - Name of the project the instance is deployed in.
    type: str
  zone:
    description:
      - Name of the zone in which the instance is deployed in.
    type: str
    required: true
  state:
    description:
      - State of the nic.
    type: str
    default: present
    choices: [ present, absent ]
  poll_async:
    description:
      - Poll async jobs until job has finished.
    type: bool
    default: true
extends_documentation_fragment:
- ablestack.mold.cloudstack
"""

EXAMPLES = """
- name: Add a nic on another network
  ablestack.mold.instance_nic:
    vm: privnet
    network: privNetForBasicZone
    zone: zone01

- name: Ensure IP address on a nic
  ablestack.mold.instance_nic:
    vm: privnet
    ip_address: 10.10.11.32
    network: privNetForBasicZone
    zone: zone01

- name: Remove a secondary nic
  ablestack.mold.instance_nic:
    vm: privnet
    state: absent
    network: privNetForBasicZone
    zone: zone01
"""

RETURN = """
---
enabled:
  description: NIC link state reported by Mold.
  returned: when available
  type: bool
id:
  description: UUID of the nic.
  returned: success
  type: str
  sample: 87b1e0ce-4e01-11e4-bb66-0050569e64b8
vm:
  description: Name of the VM.
  returned: success
  type: str
  sample: web-01
ip_address:
  description: Primary IP of the NIC.
  returned: success
  type: str
  sample: 10.10.10.10
netmask:
  description: Netmask of the NIC.
  returned: success
  type: str
  sample: 255.255.255.0
mac_address:
  description: MAC address of the NIC.
  returned: success
  type: str
  sample: 02:00:33:31:00:e4
network:
  description: Name of the network if not default.
  returned: success
  type: str
  sample: sync network
domain:
  description: Domain the VM is related to.
  returned: success
  type: str
  sample: example domain
account:
  description: Account the VM is related to.
  returned: success
  type: str
  sample: example account
project:
  description: Name of project the VM is related to.
  returned: success
  type: str
  sample: Production
"""

from ansible.module_utils.basic import AnsibleModule

from ..module_utils.cloudstack import AnsibleCloudStack, cs_argument_spec, cs_required_together


class AnsibleCloudStackInstanceNic(AnsibleCloudStack):
    """AnsibleCloudStackInstanceNic"""

    def __init__(self, module):
        super(AnsibleCloudStackInstanceNic, self).__init__(module)
        self.nic = None
        self.returns = {
            "ipaddress": "ip_address",
            "enabled": "enabled",
            "macaddress": "mac_address",
            "netmask": "netmask",
        }

    def get_nic(self):
        if self.nic:
            return self.nic
        args = {
            "virtualmachineid": self.get_vm(key="id"),
            "networkid": self.get_network(key="id"),
        }
        nics = self.query_api("listNics", fetch_list=True, **args)
        matches = [nic for nic in nics if nic["networkid"] == args["networkid"]]
        if len(matches) > 1:
            self.fail_json(msg="Multiple NICs on the requested network.")
        self.nic = matches[0] if matches else None
        return self.nic

    def read_back(self, field=None, expected=None):
        self.nic = None
        nic = self.get_nic()
        if not nic or (field and nic.get(field) != expected):
            self.fail_json(msg="Mold completed the NIC job but listNics did not confirm the requested %s." % (field or "network"))
        return nic

    def add_nic(self):
        self.result["changed"] = True
        args = {
            "virtualmachineid": self.get_vm(key="id"),
            "networkid": self.get_network(key="id"),
            "ipaddress": self.module.params.get("ip_address"),
        }
        if not self.module.check_mode:
            res = self.query_api("addNicToVirtualMachine", **args)
            if self.module.params.get("poll_async"):
                self.poll_job(res, "virtualmachine")
                return self.read_back("ipaddress" if args["ipaddress"] else None, args["ipaddress"])
        return None

    def update_nic(self, nic):
        for field, option, command in (("ipaddress", "ip_address", "updateVmNicIp"), ("enabled", "enabled", "updateVmNic")):
            value = self.module.params.get(option)
            if value is None or nic.get(field) == value:
                continue
            self.result["changed"] = True
            if not self.module.check_mode:
                res = self.query_api(command, nicid=nic["id"], **{field: value})
                if self.module.params.get("poll_async"):
                    self.poll_job(res, "virtualmachine")
                    nic = self.read_back(field, value)
        return nic

    def remove_nic(self, nic):
        self.result["changed"] = True
        args = {
            "virtualmachineid": self.get_vm(key="id"),
            "nicid": nic["id"],
        }
        if not self.module.check_mode:
            res = self.query_api("removeNicFromVirtualMachine", **args)

            if self.module.params.get("poll_async"):
                self.poll_job(res, "virtualmachine")
        return nic

    def present_nic(self):
        if self.module.params.get("enabled") is not None and not self.module.params.get("poll_async"):
            self.fail_json(msg="enabled requires poll_async=true")
        nic = self.get_nic() or self.add_nic()
        return self.update_nic(nic) if nic else None

    def absent_nic(self):
        nic = self.get_nic()
        if nic:
            return self.remove_nic(nic)
        return nic

    def get_result(self, resource):
        super(AnsibleCloudStackInstanceNic, self).get_result(resource)
        if resource and not self.module.params.get("network"):
            self.module.params["network"] = resource.get("networkid")
        self.result["network"] = self.get_network(key="name")
        self.result["vm"] = self.get_vm(key="name")
        return self.result


def main():
    argument_spec = cs_argument_spec()
    argument_spec.update(
        dict(
            vm=dict(required=True, aliases=["name"]),
            network=dict(required=True),
            vpc=dict(),
            ip_address=dict(),
            enabled=dict(type="bool"),
            state=dict(choices=["present", "absent"], default="present"),
            domain=dict(),
            account=dict(),
            project=dict(),
            zone=dict(required=True),
            poll_async=dict(type="bool", default=True),
        )  # type: ignore
    )

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_together=cs_required_together(),
        supports_check_mode=True,
    )

    acs_nic = AnsibleCloudStackInstanceNic(module)

    state = module.params.get("state")
    if state == "absent":
        nic = acs_nic.absent_nic()
    else:
        nic = acs_nic.present_nic()

    result = acs_nic.get_result(nic)

    module.exit_json(**result)


if __name__ == "__main__":
    main()
