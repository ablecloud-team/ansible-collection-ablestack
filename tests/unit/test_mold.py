# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

from ansible_collections.ablestack.mold.plugins.modules.api_request import AnsibleCloudStackAPIRequest
from ansible_collections.ablestack.mold.plugins.modules.zone_info import AnsibleCloudStackZoneInfo


def test_collection_routing():
    root = Path(__file__).resolve().parents[2]
    runtime = yaml.safe_load((root / "meta/runtime.yml").read_text())
    modules = {p.stem for p in (root / "plugins/modules").glob("[!_]*.py")}
    assert set(runtime["action_groups"]["mold"]) == modules
    for route in runtime["plugin_routing"]["modules"].values():
        assert route["redirect"] in {f"ablestack.mold.{name}" for name in modules}


@pytest.mark.parametrize("response, expected", [([], []), ([{"id": "1", "name": "demo"}], [{"id": "1", "name": "demo"}])])
def test_zone_lookup(response, expected):
    zones = AnsibleCloudStackZoneInfo(Mock(params={"zone": None}))
    zones._cs = Mock()
    zones._cs.listZones.return_value = response
    assert zones.get_zone() == {"zones": expected}
    zones._cs.listZones.assert_called_once_with(fetch_list=True)


def test_api_arguments():
    module = Mock(params={"free_form": 'listZones name="first zone" listall=true page=1', "params": {"page": 2}})
    assert AnsibleCloudStackAPIRequest(module).get_request() == ("listZones", {"name": "first zone", "listall": True, "page": 2})


def test_reject_conflicting_commands():
    request = AnsibleCloudStackAPIRequest(Mock(params={"free_form": "listZones", "command": "listHosts"}))
    request.module.fail_json.side_effect = ValueError("invalid command")
    with pytest.raises(ValueError, match="invalid command"):
        request.get_request()
    assert "Conflicting command" in request.module.fail_json.call_args.kwargs["msg"]
