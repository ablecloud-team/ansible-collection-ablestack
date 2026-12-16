# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import pytest

from ansible_collections.ablestack.mold.plugins.modules.disk_offering import AnsibleCloudStackDiskOffering
from ansible_collections.ablestack.mold.plugins.modules.iso import AnsibleCloudStackIso
from ansible_collections.ablestack.mold.plugins.modules.volume import AnsibleCloudStackVolume
from ansible_collections.ablestack.mold.plugins.modules.volume_snapshot_policy import AnsibleCloudStackSnapshotPolicy


def service(cls, **params):
    module = Mock(params=params, check_mode=False)
    module.fail_json.side_effect = ValueError("invalid selection")
    obj = cls(module)
    obj._cs = Mock()
    obj.zone = {"id": "zone", "name": "zone"}
    obj.get_domain = obj.get_account = obj.get_project = Mock(return_value=None)
    return obj


def test_disk_cache_mode():
    obj = service(AnsibleCloudStackDiskOffering, name="disk", cache_mode="writeback")
    obj.cs.listDiskOfferings.return_value = [{"id": "one", "name": "disk", "cachemode": "writeback", "displaytext": "disk"}]
    obj.present_disk_offering()
    obj.cs.updateDiskOffering.assert_not_called()
    obj.module.params["cache_mode"] = "none"
    obj.cs.updateDiskOffering.return_value = {"diskoffering": {"id": "one", "cachemode": "none"}}
    assert obj.get_result(obj.present_disk_offering())["cache_mode"] == "none"
    assert obj.cs.updateDiskOffering.call_args.kwargs["cachemode"] == "none"


def test_detaching_missing_volume_never_creates():
    obj = service(AnsibleCloudStackVolume, name="missing", disk_offering="disk")
    obj.cs.listVolumes.return_value = []
    assert obj.detached_volume() is None
    obj.cs.createVolume.assert_not_called()


@pytest.mark.parametrize("rows", [[{"name": "data", "virtualmachineid": "vm"}], [{"name": "data"}, {"name": "data"}]])
def test_no_unsafe_volume_delete(rows):
    obj = service(AnsibleCloudStackVolume, name="data")
    obj.cs.listVolumes.return_value = rows
    with pytest.raises(ValueError):
        obj.absent_volume()
    obj.cs.deleteVolume.assert_not_called()
    obj.cs.detachVolume.assert_not_called()


def test_policy_matches_exact_volume_without_vm():
    obj = service(AnsibleCloudStackSnapshotPolicy, volume="data", device_id=0)
    obj.cs.listVolumes.return_value = [{"name": "data-old", "id": "a", "deviceid": 0}, {"name": "data", "id": "b", "deviceid": 0}]
    assert obj.get_volume("id") == "b"
    obj.cs.listVirtualMachines.assert_not_called()


def test_iso_default_includes_ready_images():
    obj = service(AnsibleCloudStackIso, name="demo", is_ready=False)
    obj.cs.listIsos.return_value = [{"id": "first", "name": "demo-other"}, {"id": "second", "name": "demo", "isready": True}]
    assert obj.get_iso()["id"] == "second"
    assert obj.cs.listIsos.call_args.kwargs["isready"] is None
