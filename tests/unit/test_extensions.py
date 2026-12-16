# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import pytest

from ansible_collections.ablestack.mold.plugins.modules import (
    backup,
    backup_info,
    backup_restore,
    instance_migration,
    shared_fs,
    shared_fs_info,
    storage_pool_info,
)


def fail(msg, **kwargs):
    raise ValueError(msg)


def resource(plugin, **params):
    module = Mock(params=params, check_mode=True)
    module.fail_json.side_effect = fail
    obj = plugin.Resource(module)
    obj.zone = {"id": "z"}
    obj._cs = Mock()
    return obj


@pytest.mark.parametrize("kind", ["RBD", "SharedMountPoint"])
def test_pool_selection_and_credentials(kind):
    obj = resource(storage_pool_info, pool_type=kind, name="primary")
    pool = {"name": "primary", "id": "p", "type": kind, "state": "Up", "details": {"key": "private"}, "path": "internal"}
    obj.cs.listStoragePools.return_value = [pool]
    obj.run()
    result = obj.module.exit_json.call_args.kwargs["pools"][0]
    assert result["id"] == obj.storage_pool_id("primary") == obj.storage_pool_id("p")
    assert "details" not in result
    assert ("path" in result) == (kind == "SharedMountPoint")
    pool["state"] = "Maintenance"
    with pytest.raises(ValueError, match="available"):
        obj.storage_pool_id("p")


def test_shared_fs_visibility():
    obj = resource(shared_fs_info, deletion_impact=False)
    obj.cs.listSharedFileSystems.return_value = [{"name": "fs", "id": "fs1", "zoneid": "z", "nic": [{"networkid": "n"}]}, {"zoneid": "other"}]
    obj.run()
    rows = obj.module.exit_json.call_args.kwargs["filesystems"]
    assert len(rows) == 1 and rows[0]["networkid"] == "n" and "nic" not in rows[0]


@pytest.mark.parametrize("state,command", [("started", "startSharedFileSystem"), ("stopped", "stopSharedFileSystem")])
def test_fs_transitions(state, command):
    obj = resource(shared_fs, state=state, name="fs", id="fs1")
    obj.module.check_mode = False
    before, after = ("Stopped", "Ready") if state == "started" else ("Ready", "Stopped")
    obj.filesystems = Mock(side_effect=[[{"state": s, "id": "fs1"}] for s in (before, after, after)])
    obj.job = Mock()
    obj.run()
    obj.run()
    obj.job.assert_called_once_with(command, id="fs1")


def test_fs_resume_requires_same_request():
    obj = resource(shared_fs, state="resume", id="one", name="fs", request_id="new")
    obj.filesystems = Mock(return_value=[{"id": "one", "creationrequestid": "old", "backingmode": "NEW"}])
    with pytest.raises(ValueError, match="original"):
        obj.run()


def deletion():
    obj = resource(
        shared_fs,
        state="absent",
        name="fs",
        id="one",
        request_id="delete",
        confirm_name="fs",
        plan_fingerprint="plan",
        delete_volume_ids=[],
        confirm_data_loss=False,
    )
    obj.module.check_mode = False
    obj.filesystems = Mock(side_effect=[[{"name": "fs", "id": "one", "state": "Stopped"}], []])
    obj.cs.getSharedFileSystemDeletionImpact.return_value = {
        "sharedfsdeletion": {
            "result": {"name": "fs", "sharedfsuuid": "one", "fingerprint": "plan", "volumes": [{"uuid": "data", "type": "DATADISK", "deletable": True}]}
        }
    }
    obj.job = Mock()
    return obj


@pytest.mark.parametrize(
    "options",
    [{"confirm_name": "wrong"}, {"plan_fingerprint": "old"}, {"delete_volume_ids": ["data"]}, {"delete_volume_ids": ["root"], "confirm_data_loss": True}],
)
def test_reject_stale_or_unsafe_plan(options):
    obj = deletion()
    obj.params.update(options)
    with pytest.raises(ValueError):
        obj.run()
    obj.job.assert_not_called()


def test_preserve_data_by_default():
    obj = deletion()
    obj.run()
    assert obj.job.call_args.kwargs["volumepolicy"] == "PRESERVE"
    assert obj.job.call_args.kwargs["deletevolumeids"] is None


def test_migration_check_mode_and_repeat():
    obj = resource(instance_migration, vm_id="vm", host_id="new")
    obj.cs.listVirtualMachines.return_value = [{"id": "vm", "state": "Running", "hostid": "old"}]
    obj.cs.findHostsForMigration.return_value = [{"id": "new", "suitableformigration": True, "requiresStorageMotion": False}]
    obj.run()
    assert obj.result["changed"]
    obj.cs.migrateVirtualMachine.assert_not_called()
    obj.result["changed"] = False
    obj.cs.listVirtualMachines.return_value[0]["hostid"] = "new"
    obj.run()
    assert not obj.result["changed"]


@pytest.mark.parametrize("motion", [True, None])
def test_reject_storage_motion(motion):
    obj = resource(instance_migration, vm_id="vm", host_id="new")
    obj.cs.listVirtualMachines.return_value = [{"id": "vm", "state": "Running", "hostid": "old"}]
    obj.cs.findHostsForMigration.return_value = [{"id": "new", "suitableformigration": True, "requiresStorageMotion": motion}]
    with pytest.raises(ValueError, match="host-only"):
        obj.run()


def test_backup_info_omits_runtime_paths():
    obj = resource(backup_info)
    obj.cs.listBackups.return_value = [{"id": "a", "backupjobdetails": "sensitive", "status": "BackedUp", "vmdetails": "private"}]
    obj.cs.listBackupOfferings.return_value = []
    obj.run()
    assert obj.module.exit_json.call_args.kwargs["backups"] == [{"id": "a", "status": "BackedUp"}]


def test_backup_waits_for_provider(monkeypatch):
    obj = resource(backup, api_job_timeout=5, api_poll_interval=1)
    clock = Mock()
    clock.monotonic.return_value = 0
    monkeypatch.setattr(backup, "time", clock)
    obj.find_point = Mock(side_effect=[{"status": "BackingUp"}, {"status": "BackedUp"}])
    assert obj.wait_for_point(None)["status"] == "BackedUp"
    assert clock.sleep.call_count == 2


def test_reject_dependent_backup():
    obj = resource(backup, confirm_backup_id="point")
    record = {"id": "point", "provider": "ablestack-nas"}
    obj.cs.getBackupDeletionPlan.return_value = {
        "backupdeletionplan": dict(record, state="READY", forced=False, backup=[record], dependentbackup=[{"id": "child"}], deletionplan="token")
    }
    with pytest.raises(ValueError, match="dependencies"):
        obj.remove(record)
    obj.cs.deleteBackup.assert_not_called()


def test_restore_rejects_existing_vm_without_marker():
    obj = resource(backup_restore, backup_id="pt", name="target", network_ids=["net"])
    obj.cs.listBackups.return_value = [{"id": "pt", "zoneid": "z", "virtualmachineid": "original", "status": "BackedUp", "provider": "ablestack-nas"}]
    obj.cs.listVirtualMachines.return_value = [{"id": "other", "name": "target"}]
    with pytest.raises(ValueError, match="already in use"):
        obj.run()
    obj.cs.createVMFromBackup.assert_not_called()


def test_backup_refuses_shared_compute_before_enrollment():
    obj = resource(backup, state="assigned", vm_id="vm", offering_id="nas")
    obj.cs.listVirtualMachines.return_value = [{"id": "vm", "zoneid": "zone", "serviceofferingid": "shared"}]
    obj.cs.listBackupOfferings.return_value = [{"id": "nas", "provider": "ablestack-nas", "allowuserdrivenbackups": True}]
    obj.cs.listServiceOfferings.return_value = [{"id": "shared", "shareable": True}]
    with pytest.raises(ValueError, match="shareable=false"):
        obj.run()
    obj.cs.assignVirtualMachineToBackupOffering.assert_not_called()


def test_restore_waits_then_reuses_tagged_vm(monkeypatch):
    obj = resource(backup_restore, backup_id="pt", name="target", network_ids=["net"], service_offering_id="compute", api_job_timeout=60, api_poll_interval=2)
    obj.module.check_mode = False
    obj.cs.listBackups.return_value = [{"id": "pt", "zoneid": "z", "virtualmachineid": "source", "status": "BackedUp", "provider": "ablestack-nas"}]
    restored = {"id": "new", "zoneid": "z", "state": "Stopped", "name": "target"}
    obj.cs.listVirtualMachines.side_effect = [
        [],
        [dict(restored, state="Restoring")],
        [restored],
        [dict(restored, tags=[{"key": "mold_restore_source", "value": "pt"}])],
    ]
    clock = Mock()
    clock.monotonic.return_value = 0
    monkeypatch.setattr(backup_restore, "time", clock)
    obj.job = Mock(return_value={"id": "new"})
    obj.run()
    obj.run()
    assert [call.args[0] for call in obj.job.call_args_list] == ["createVMFromBackup", "createTags"]
    assert obj.job.call_args_list[0].kwargs["startvm"] is False
    assert obj.job.call_args_list[1].kwargs["resourceids"] == "new"
    clock.sleep.assert_called_once_with(2)


def test_shared_fs_check_mode_never_calls_delete():
    obj = deletion()
    obj.module.check_mode = True
    obj.job = shared_fs.Resource.job.__get__(obj)
    obj.run()
    assert obj.result["changed"]
    obj.cs.destroySharedFileSystem.assert_not_called()
