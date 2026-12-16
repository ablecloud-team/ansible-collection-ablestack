# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import pytest

from ansible_collections.ablestack.mold.plugins.modules.instance import AnsibleCloudStackInstance
from ansible_collections.ablestack.mold.plugins.modules.instance_info import AnsibleCloudStackInstanceInfo
from ansible_collections.ablestack.mold.plugins.modules.service_offering import AnsibleCloudStackServiceOffering


def service(cls, **params):
    module = Mock(params=params, check_mode=True)
    module.fail_json.side_effect = ValueError("invalid selection")
    obj = cls(module)
    obj._cs = Mock()
    obj.zone = {"name": "zone", "id": "zone-id"}
    obj.get_account = Mock(return_value=None)
    obj.get_domain = Mock(return_value=None)
    obj.get_project = Mock(return_value=None)
    return obj


def test_restore_check_mode():
    vm = service(AnsibleCloudStackInstance)
    vm.instance = {"id": "existing"}
    assert vm.restore_instance() == vm.instance
    assert vm.result["changed"]
    vm.cs.restoreVirtualMachine.assert_not_called()


def test_zone_scoped_vm_and_cache_refresh():
    vm = service(AnsibleCloudStackInstance, name="server", zone="zone", match_display_name=True)
    vm.cs.listVirtualMachines.side_effect = [[{"name": "server-old"}, {"name": "server", "id": "found"}], []]
    assert vm.get_instance()["id"] == "found"
    assert vm.cs.listVirtualMachines.call_args.kwargs["zoneid"] == "zone-id"
    assert vm.get_instance(refresh=True) is None


def test_zone_scoped_instance_info():
    vm = service(AnsibleCloudStackInstanceInfo, zone="zone", name="server", match_display_name=True)
    vm.cs.listVirtualMachines.return_value = [{"name": "server-old"}, {"name": "server"}]
    assert vm.get_instances() == [{"name": "server"}]
    assert vm.cs.listVirtualMachines.call_args.kwargs["zoneid"] == "zone-id"


def test_unique_offering_selection():
    vm = service(AnsibleCloudStackInstance, service_offering="small")
    vm.cs.listServiceOfferings.return_value = [{"name": "small", "id": "a"}, {"name": "small", "id": "b"}]
    with pytest.raises(ValueError):
        vm.get_service_offering_id()
    vm.module.params["service_offering"] = "b"
    assert vm.get_service_offering_id() == "b"
    vm.cs.listServiceOfferings.assert_called_with(issystem=False, zoneid="zone-id", fetch_list=True)


def test_offering_delete_requires_exact_unique_match():
    obj = service(AnsibleCloudStackServiceOffering, name="small", is_system=False)
    obj.module.check_mode = False
    obj.cs.listServiceOfferings.return_value = [{"name": "small-old", "id": "a"}]
    assert obj.absent_service_offering() is None
    obj.cs.listServiceOfferings.return_value = [{"name": "small", "id": "a"}, {"name": "small", "id": "b"}]
    with pytest.raises(ValueError):
        obj.absent_service_offering()
    obj.cs.deleteServiceOffering.assert_not_called()


@pytest.mark.parametrize("networks", [["duplicate"], ["unknown"], ["a", "a"]])
def test_network_selection_failure_prevents_deployment(networks):
    vm = service(AnsibleCloudStackInstance, networks=networks)
    vm.module.check_mode = False
    vm.cs.listNetworks.return_value = [{"name": "duplicate", "id": "a"}, {"name": "duplicate", "id": "b"}]
    with pytest.raises(ValueError):
        vm.deploy_instance()
    vm.cs.deployVirtualMachine.assert_not_called()


def test_template_readiness_and_size():
    vm = service(AnsibleCloudStackInstance, template="base", root_disk_size=10)
    vm.cs.listTemplates.return_value = [
        {"id": "downloading", "name": "base", "isready": False},
        {"id": "large", "name": "base", "size": 11 * 1024**3},
        {"id": "ready", "name": "base", "size": 10 * 1024**3, "isready": True},
    ]
    assert vm.get_template_or_iso("id") == "ready"
