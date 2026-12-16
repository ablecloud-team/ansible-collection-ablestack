# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import pytest
from ansible.errors import AnsibleError

from ansible_collections.ablestack.mold.plugins.inventory.instance import InventoryModule


def plugin(**options):
    source = InventoryModule()
    source.get_option = Mock(side_effect=options.get)
    source.query_api = Mock()
    return source


def test_normalization_keeps_types_and_excludes_private_fields():
    data = InventoryModule.normalize_instance_data(
        {
            "name": "vm",
            "id": "123",
            "hostname": "hypervisor",
            "nic": [{"networkname": "other", "ipaddress": "192.0.2.2"}, {"networkname": "main", "isdefault": True, "ipaddress": "192.0.2.1"}],
            "tags": [{"key": "on", "value": "yes"}, {"key": "label", "value": "test: value\nextra: false"}],
            "password": "hidden",
            "userdata": "hidden",
            "haenable": False,
        }
    )
    assert data["hostname"] == "vm"
    assert data["v4_default_ip"] == "192.0.2.1"
    assert data["networks"] == ["other", "main"]
    assert data["tags"] == {"on": "yes", "label": "test: value\nextra: false"}
    assert data["ha_enabled"] is False
    assert not {"password", "userdata", "extra"}.intersection(data)


@pytest.mark.parametrize("nics", [None, [], [{}], [{"isdefault": True}, {"ipaddress": "192.0.2.1"}]])
def test_missing_ip_never_picks_secondary(nics):
    data = InventoryModule.normalize_instance_data({"name": "vm", "nic": nics})
    assert "v4_default_ip" not in data


def test_filter_scope_and_pagination():
    source = plugin(filter_by_zone="zone", filter_by_domain="ROOT/demo", filter_by_account="owner", filter_by_project="test", filter_by_state="Running")
    source.query_api.side_effect = [
        [{"name": "zone", "id": "z"}],
        [{"path": "ROOT/demo", "id": "d"}],
        [{"name": "owner", "id": "a", "domainid": "d"}],
        [{"name": "test", "id": "p"}],
    ]
    assert source.get_filters() == dict(zoneid="z", domainid="d", account="owner", projectid="p", state="Running", fetch_list=True)
    assert all(call.kwargs["fetch_list"] for call in source.query_api.call_args_list)


def test_all_projects():
    source = plugin(filter_by_project="-1")
    assert source.get_filters() == {"projectid": "-1", "fetch_list": True}
    source.query_api.assert_not_called()


@pytest.mark.parametrize("items", [[], [{"name": "demo", "id": "1"}, {"name": "demo", "id": "2"}]])
def test_unknown_or_ambiguous_filter_stops(items):
    source = plugin(filter_by_zone="demo")
    source.query_api.return_value = items
    with pytest.raises(AnsibleError, match="filter_by_zone"):
        source.get_filters()


def test_duplicate_names_and_missing_address():
    source = plugin(hostname="v4_default_ip", skip_missing_address=True)
    source.inventory = Mock()
    source._set_composite_vars = Mock()
    source._add_host_to_composed_groups = Mock()
    source._add_host_to_keyed_groups = Mock()
    source.populate(
        [
            {"name": "app", "id": "one", "nic": [{"ipaddress": "192.0.2.1"}]},
            {"name": "app", "id": "two", "nic": [{"ipaddress": "192.0.2.2"}]},
            {"name": "other", "id": "three"},
        ]
    )
    assert [c.args[0] for c in source.inventory.add_host.call_args_list] == ["app__one", "app__two"]
