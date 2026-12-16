# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import pytest

from ansible_collections.ablestack.mold.tests.mold.run import Failure, Run, check_output, inventory_id, one


@pytest.fixture
def runner(tmp_path, monkeypatch):
    monkeypatch.setenv("MOLD_KEY", "fixture-key")
    monkeypatch.setenv("MOLD_SECRET", "fixture-secret")
    obj = Run(tmp_path)
    obj.api = Mock()
    obj.vars.update(zone_id="zone", template_id="template")
    return obj


@pytest.mark.parametrize("item", ["vm", {"__ansible_unsafe": "vm"}])
def test_inventory_formats(item):
    assert inventory_id({"mold_id": item}) == "vm"


@pytest.mark.parametrize("value", ["fixture-key", "fixture-secret"])
def test_credentials_never_echoed(value):
    with pytest.raises(Failure) as caught:
        check_output("diagnostic " + value, ["fixture-key", "fixture-secret"])
    assert value not in str(caught.value)


def test_ambiguous_scope_stops():
    with pytest.raises(Failure, match="ambiguous"):
        one([{"id": "1", "name": "pool"}, {"id": "2", "name": "pool"}], "pool", "storage")


def test_cleanup_ignores_near_matches(runner):
    runner.rows = Mock(return_value=[{"name": runner.prefix + "-vm-old", "id": "foreign"}])
    runner.cleanup()
    runner.api.destroyVirtualMachine.assert_not_called()
    assert runner.verified_clean


def test_cleanup_refuses_replaced_vm(runner):
    runner.ids["vm"] = "original"
    runner.rows = Mock(return_value=[{"name": runner.prefix + "-vm", "id": "other"}])
    with pytest.raises(Failure, match="identity changed"):
        runner.cleanup()
    runner.api.destroyVirtualMachine.assert_not_called()


def test_cleanup_preserves_foreign_attachment(runner):
    runner.lookup = Mock(side_effect=[None, {"id": "disk", "virtualmachineid": "foreign"}])
    with pytest.raises(Failure, match="Foreign attachment"):
        runner.cleanup()
    runner.api.detachVolume.assert_not_called()
    runner.api.deleteVolume.assert_not_called()


def test_preflight_failure_cannot_delete(runner):
    runner.install = Mock()
    runner.preflight = Mock(side_effect=Failure("Run name collision"))
    runner.cleanup = Mock()
    with pytest.raises(Failure, match="collision"):
        runner.run(True, False)
    runner.cleanup.assert_not_called()


def test_cleanup_runs_on_partial_create(runner):
    runner.install = Mock()
    runner.preflight = Mock()
    runner.playbook = Mock(side_effect=Failure("partial creation"))
    runner.cleanup = Mock()
    with pytest.raises(Failure, match="partial creation"):
        runner.run(True, False)
    runner.cleanup.assert_called_once_with()


def test_default_is_read_only(runner):
    runner.install = Mock()
    runner.preflight = Mock()
    runner.playbook = Mock()
    runner.cleanup = Mock()
    runner.run(False, False)
    runner.playbook.assert_not_called()
    runner.cleanup.assert_not_called()
