# -*- coding: utf-8 -*-
#
# Copyright (c) 2020, Rafael del valle <rafael@privaz.io>
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = """
name: instance
short_description: ABLESTACK Mold instance inventory source
author: Rafael del Valle (@rvalle)
version_added: 2.1.0
description:
  - Get inventory hosts from ABLESTACK Mold
  - Allows filtering and grouping inventory hosts.
  - |
      Uses an YAML configuration file ending with either I(mold-instances.yml) or I(mold-instances.yaml)
      to set parameter values (also see examples).
options:
  plugin:
    description: Token that ensures this is a source file for the 'instance' plugin.
    type: string
    required: True
    choices: [ ablestack.mold.instance ]
  hostname:
    description: |
        Connection address for ansible_host. The default uses the default NIC.
        Without a selected address, ansible_host is left unset.
    type: string
    default: v4_default_ip
    choices:
        - v4_default_ip
        - v4_public_ip
        - hostname
  filter_by_state:
    description: Only include VMs with this Mold power state, for example Running or Stopped.
    type: str
  filter_by_account:
    description: Select a visible account by name or UUID. Use filter_by_domain to resolve ambiguous names.
    type: str
  skip_missing_address:
    description: Skip instances that lack the requested connection address.
    type: bool
    default: false
  filter_by_zone:
    description: Only return instances in the provided zone.
    type: string
  filter_by_domain:
    description: Only return instances in the provided domain.
    type: string
  filter_by_project:
    description: Select a project by name or UUID, or use -1 for all accessible projects.
    type: string
  filter_by_vpc:
    description: Only return instances in the provided VPC.
    type: string
  filter_by_tags:
    description: Only return instances with the provided list of tags (key-value pairs).
    version_added: 3.1.0
    type: list
    elements: dict
    suboptions:
      key:
        description: Tag key to filter by.
        type: string
      value:
        description: Tag value to filter by.
        type: string

extends_documentation_fragment:
  - constructed
  - ablestack.mold.cloudstack
  - ablestack.mold.cloudstack_environment
"""

EXAMPLES = """
# mold-instances.yml file in YAML format
# Example command line: ansible-inventory --list -i mold-instances.yml
plugin: ablestack.mold.instance

# Use the default ip as ansible_host
hostname: v4_default_ip
filter_by_state: Running
skip_missing_address: true

# Return only instances related to the VPC vpc1 and in the zone EU, having tag mytag.
filter_by_vpc: vpc1
filter_by_zone: EU
filter_by_tags:
 - key: mytag
   value: mytagvalue

# Group instances with a disk_offering as storage
# Create a group dmz for instances connected to the dmz network
groups:
  storage: disk_offering is defined
  dmz: "'dmz' in networks"

# Group the instances by network, with net_network1 as name of the groups
# Group the instanes by custom tag sla, groups like sla_value for tag sla
keyed_groups:
  - prefix: net
    key: networks
  - prefix: sla
    key: tags.sla
"""

from collections import Counter

from ansible.plugins.inventory import AnsibleError, BaseInventoryPlugin, Constructable

from ..module_utils.cloudstack_api import MoldError, create_client, request


class InventoryModule(BaseInventoryPlugin, Constructable):
    """InventoryModule"""

    NAME = "ablestack.mold.instance"

    def __init__(self):
        super().__init__()
        self._cs = None

    def init_cs(self):
        try:
            self._cs = create_client(self.get_options())
        except MoldError as exc:
            raise AnsibleError(str(exc)) from None

    def query_api(self, command, **args):
        try:
            return request(self._cs, command, **args)
        except MoldError as exc:
            raise AnsibleError(str(exc)) from None

    def verify_file(self, path):
        """return true/false if this is possibly a valid file for this plugin to consume"""
        valid = False
        if super(InventoryModule, self).verify_file(path):
            # base class verifies that file exists and is readable by current user
            if path.endswith(("mold-instances.yaml", "mold-instances.yml", "cloudstack-instances.yaml", "cloudstack-instances.yml")):
                valid = True
        return valid

    def resolve(self, option, command, **scope):
        selector = self.get_option("filter_by_" + option)
        if not selector:
            return None
        items = self.query_api(command, fetch_list=True, **scope)
        matches = [item for item in items if item["id"] == selector]
        if not matches:
            matches = [item for item in items if item.get("name") == selector or (option == "domain" and item.get("path") == selector)]
        if len(matches) != 1:
            raise AnsibleError("Expected exactly one match for filter_by_%s. Check scope or specify a UUID." % option)
        return matches[0]

    def get_filters(self):
        args = {"fetch_list": True}
        for option, command in (("zone", "listZones"), ("domain", "listDomains")):
            item = self.resolve(option, command)
            if item:
                args[option + "id"] = item["id"]
        account = self.resolve("account", "listAccounts", listall=True, domainid=args.get("domainid"))
        if account:
            if args.get("domainid", account["domainid"]) != account["domainid"]:
                raise AnsibleError("Account is outside the requested domain.")
            args.update(account=account["name"], domainid=account["domainid"])
        if self.get_option("filter_by_project") == "-1":
            args["projectid"] = "-1"
        else:
            project = self.resolve("project", "listProjects", listall=True, domainid=args.get("domainid"), account=args.get("account"))
            if project:
                args["projectid"] = project["id"]
        vpc = self.resolve("vpc", "listVPCs", **{k: v for k, v in args.items() if k != "fetch_list"})
        if vpc:
            args["vpcid"] = vpc["id"]
        for name in ("state", "tags"):
            value = self.get_option("filter_by_" + name)
            if value:
                args[name] = value
        return args

    @staticmethod
    def normalize_instance_data(instance):
        # Preserve API types and only expose explicit fields, never arbitrary VM details.
        fields = {
            "id": "mold_id",
            "name": "name",
            "publicip": "v4_public_ip",
            "zonename": "zone",
            "zoneid": "zone_id",
            "domain": "domain",
            "domainid": "domain_id",
            "account": "account",
            "project": "project",
            "projectid": "project_id",
            "username": "username",
            "group": "group",
            "templatename": "template",
            "serviceofferingname": "service_offering",
            "diskofferingname": "disk_offering",
            "haenable": "ha_enabled",
            "passwordenabled": "password_enabled",
            "hypervisor": "hypervisor",
            "cpuspeed": "cpu_speed",
            "cpunumber": "cpu_number",
            "memory": "memory",
            "isdynamicallyscalable": "dynamically_scalable",
            "state": "state",
            "cpuused": "cpu_usage",
            "created": "created",
        }
        data = {key: instance[src] for src, key in fields.items() if instance.get(src) is not None}
        for key in ("domain", "hypervisor"):
            if key in data:
                data[key] = data[key].lower()
        # Mold's hostname is the hypervisor, not the guest.
        data["hostname"] = instance["name"]
        nics = instance.get("nic") or []
        default = next((nic for nic in nics if nic.get("isdefault") is True), None)
        if default is None and len(nics) == 1 and "isdefault" not in nics[0]:
            default = nics[0]
        if default and default.get("ipaddress"):
            data["v4_default_ip"] = default["ipaddress"]
        data["networks"] = [nic["networkname"] for nic in nics if nic.get("networkname")]
        data["tags"] = {tag["key"]: tag.get("value") for tag in instance.get("tags") or [] if tag.get("key")}
        data["affinity_groups"] = [group["name"] for group in instance.get("affinitygroup") or [] if group.get("name")]
        return data

    def parse(self, inventory, loader, path, cache=False):
        super(InventoryModule, self).parse(inventory, loader, path, cache)
        self._read_config_data(path)
        self.init_cs()
        self.populate(self.query_api("listVirtualMachines", **self.get_filters()))

    def populate(self, instances):
        self.inventory.add_group("cloudstack")
        hostname_preference = self.get_option("hostname")
        names = Counter(vm["name"] for vm in instances)
        used = set()
        for vm in instances:
            instance = self.normalize_instance_data(vm)
            inventory_name = instance["name"]
            if names[inventory_name] > 1:
                if hostname_preference == "hostname":
                    raise AnsibleError("Cannot use a duplicate VM name as the connection address. Select an IP or narrow the scope.")
                inventory_name += "__" + instance["mold_id"]
            if inventory_name in used:
                raise AnsibleError("Duplicate inventory hostname after UUID resolution.")
            used.add(inventory_name)
            address = instance.get(hostname_preference)
            if not address and self.get_option("skip_missing_address"):
                continue
            self.inventory.add_host(inventory_name, group="cloudstack")
            for attribute, value in instance.items():
                self.inventory.set_variable(inventory_name, attribute, value)
            if address:
                self.inventory.set_variable(inventory_name, "ansible_host", address)
            strict = self.get_option("strict")
            # Composed variables
            self._set_composite_vars(self.get_option("compose"), instance, inventory_name, strict=strict)

            # Complex groups based on jinja2 conditionals, hosts that meet the conditional are added to group
            self._add_host_to_composed_groups(self.get_option("groups"), instance, inventory_name, strict=strict)

            # Create groups based on variable values and add the corresponding hosts to it
            self._add_host_to_keyed_groups(self.get_option("keyed_groups"), instance, inventory_name, strict=strict)
