# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import pytest

from ansible_collections.ablestack.mold.plugins.modules.firewall import AnsibleCloudStackFirewall
from ansible_collections.ablestack.mold.plugins.modules.instance_nic import AnsibleCloudStackInstanceNic
from ansible_collections.ablestack.mold.plugins.modules.ip_address import AnsibleCloudStackIPAddress
from ansible_collections.ablestack.mold.plugins.modules.network import AnsibleCloudStackNetwork


def service(cls, **params):
    module = Mock(params=params, check_mode=False)
    module.fail_json.side_effect = ValueError("invalid selection")
    obj = cls(module)
    obj._cs = Mock()
    obj.zone = {"name": "test", "id": "zone"}
    obj.get_account = obj.get_domain = obj.get_project = obj.get_vpc = Mock(return_value=None)
    return obj


def test_multiple_networks_never_deleted():
    obj = service(AnsibleCloudStackNetwork, name="demo")
    obj.cs.listNetworks.return_value = [{"id": "one", "name": "demo"}, {"id": "two", "name": "demo"}]
    with pytest.raises(ValueError):
        obj.absent_network()
    obj.cs.deleteNetwork.assert_not_called()


def test_public_ip_selected_by_all_tags():
    obj = service(AnsibleCloudStackIPAddress, tags=[{"key": "env", "value": "test"}, {"key": "role", "value": "db"}])
    obj.cs.listPublicIpAddresses.return_value = [
        {"id": "one", "tags": [{"key": "env", "value": "test"}]},
        {"id": "two", "tags": [{"key": "role", "value": "db", "resourceid": "two"}, {"key": "env", "value": "test"}]},
    ]
    assert obj.get_ip_address("id") == "two"


def test_egress_destination_scope():
    obj = service(AnsibleCloudStackFirewall)
    assert obj._type_dest_cidrs_match({}, None)
    assert not obj._type_dest_cidrs_match({}, ["192.0.2.0/24"])
    assert not obj._type_dest_cidrs_match({"destcidrlist": "192.0.2.0/24"}, None)
    assert obj._type_cidrs_match({"cidrlist": "192.0.2.0/24,198.51.100.0/24"}, ["198.51.100.0/24", "192.0.2.0/24"], None)


def test_missing_nic_and_duplicate_detection():
    obj = service(AnsibleCloudStackInstanceNic)
    obj.vm = {"id": "vm"}
    obj.network = {"id": "net"}
    obj.cs.listNics.return_value = [{"networkid": "other"}]
    assert obj.get_nic() is None
    obj.cs.listNics.return_value = [{"networkid": "net"}, {"networkid": "net"}]
    with pytest.raises(ValueError):
        obj.get_nic()


@pytest.mark.parametrize("check", [True, False])
def test_link_change_and_read_back(check):
    obj = service(AnsibleCloudStackInstanceNic, enabled=False, poll_async=True)
    obj.module.check_mode = check
    obj.vm = {"id": "vm"}
    obj.network = {"id": "net"}
    obj.nic = {"id": "one", "networkid": "net", "enabled": True}
    obj.cs.listNics.return_value = [dict(obj.nic, enabled=False)]
    obj.cs.updateVmNic.return_value = {}
    result = obj.present_nic()
    assert obj.result["changed"]
    if check:
        obj.cs.updateVmNic.assert_not_called()
    else:
        obj.cs.updateVmNic.assert_called_once_with(nicid="one", enabled=False)
        assert result["enabled"] is False
        obj.present_nic()
        assert obj.cs.updateVmNic.call_count == 1


def test_ip_success_requires_readback():
    obj = service(AnsibleCloudStackInstanceNic, ip_address="192.0.2.25", poll_async=True)
    obj.vm = {"id": "vm"}
    obj.network = {"id": "net"}
    obj.cs.listNics.return_value = [{"id": "nic", "networkid": "net", "ipaddress": "192.0.2.24"}]
    obj.cs.updateVmNicIp.return_value = {}
    with pytest.raises(ValueError):
        obj.present_nic()
    obj.cs.removeNicFromVirtualMachine.assert_not_called()
