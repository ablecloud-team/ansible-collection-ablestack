"""Execute the installed 0.1.0 public surface with a deterministic in-memory Mold API."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import Mock, patch

from ansible_collections.ablestack.mold.plugins.inventory import instance as inventory
from ansible_collections.ablestack.mold.plugins.modules import instance, instance_info, zone_info

from package import check


class FakeMold:
    timeout = 10

    def __init__(self):
        self.vm = None
        self.last = None
        self.writes = []

    def request(self, command, **args):
        if command == "listZones":
            return [{"id": "zone", "name": "test"}]
        if command == "listVirtualMachines":
            check(args["zoneid"] == "zone", "VM lookup lost the zone scope")
            return [deepcopy(self.vm)] if self.vm else []
        if command == "listVolumes":
            return [{"name": "ROOT", "type": "ROOT", "size": 1073741824}]
        if command == "listTemplates":
            return [{"id": "img", "name": "base", "hypervisor": "KVM", "isready": True}]
        if command == "listNetworks":
            return [{"id": "net", "name": "isolated"}]
        if command == "listServiceOfferings":
            return [{"id": "small", "name": "S"}, {"id": "large", "name": "L"}]
        if command == "queryAsyncJobResult":
            return {"jobstatus": 1, "jobresult": {"virtualmachine": deepcopy(self.last)}}

        self.writes.append(command)
        if command == "deployVirtualMachine":
            check(not self.vm and args["networkids"] == "net" and args["templateid"] == "img" and args["serviceofferingid"] == "small", "Incorrect deployment")
            self.vm = {
                "id": "vm",
                "name": args["name"],
                "state": "Running" if args["startvm"] else "Stopped",
                "serviceofferingid": "small",
                "nic": [{"isdefault": True, "ipaddress": "192.0.2.1", "networkname": "isolated"}],
            }
        elif command == "changeServiceForVirtualMachine":
            check(self.vm["state"] == "Stopped", "Unexpected online offering change")
            self.vm["serviceofferingid"] = args["serviceofferingid"]
            return {"virtualmachine": deepcopy(self.vm)}
        elif command in ("startVirtualMachine", "stopVirtualMachine", "rebootVirtualMachine"):
            self.vm["state"] = "Stopped" if command == "stopVirtualMachine" else "Running"
        elif command == "destroyVirtualMachine":
            self.vm["state"] = "Destroyed"
        else:
            raise ValueError("Unexpected API command: " + command)
        self.last = deepcopy(self.vm)
        if args.get("expunge"):
            self.vm = None
        return {"jobid": "job"}


def invoke(api, plugin, preview=False, **params):
    module = Mock(params=dict(params, poll_async=True), check_mode=preview)
    module.fail_json.side_effect = ValueError("Module reported failure")
    with patch.object(plugin, "AnsibleModule", return_value=module), patch.object(plugin.AnsibleCloudStack, "query_api", side_effect=api.request), patch.object(
        plugin.AnsibleCloudStack, "cs", api
    ):
        plugin.main()
    module.exit_json.assert_called_once()
    return module.exit_json.call_args.kwargs


def main(root):
    for plugin in (instance, instance_info, zone_info, inventory):
        check(Path(plugin.__file__).resolve().is_relative_to(root), "Fixture loaded plugin outside installed collection")
    api = FakeMold()
    check(invoke(api, zone_info)["zones"][0]["id"] == "zone", "Zone lookup failed")
    params = dict(zone="test", name="guest", networks=["isolated"], template="base", service_offering="S")

    def apply(state, changed, preview=False):
        calls = len(api.writes)
        result = invoke(api, instance, state=state, preview=preview, **params)
        check(result["changed"] is changed, "Incorrect changed flag for " + state)
        if preview or not changed:
            check(len(api.writes) == calls, "Unexpected mutation for " + state)

    apply("stopped", True, preview=True)
    apply("stopped", True)
    check(api.vm["state"] == "Stopped", "Expected a stopped VM")
    apply("stopped", False)
    apply("started", True)
    apply("started", False)
    apply("restarted", True)
    check(api.writes[-1] == "rebootVirtualMachine", "Missing reboot")
    record = invoke(api, instance_info, zone="zone", name="guest")["instances"][0]
    check(record["state"] == "Running" and record["volumes"][0]["type"] == "ROOT", "VM read-back failed")
    host = inventory.InventoryModule.normalize_instance_data(api.vm)
    check(host["mold_id"] == record["id"] and host["v4_default_ip"] == "192.0.2.1", "Inventory identity mismatch")
    apply("stopped", True)
    params["service_offering"] = "L"
    apply("stopped", True)
    check(api.vm["serviceofferingid"] == "large", "Offering change failed")
    apply("stopped", False)
    apply("absent", True)
    apply("absent", False)
    apply("expunged", True)
    apply("expunged", False)
    check(api.vm is None, "Fixture survived expunge")
    print("PASS offline module lifecycle and inventory")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
