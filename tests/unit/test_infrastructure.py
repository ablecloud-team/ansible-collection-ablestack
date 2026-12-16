# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import pytest

from ansible_collections.ablestack.mold.plugins.module_utils.cloudstack import AnsibleCloudStack
from ansible_collections.ablestack.mold.plugins.modules.cluster import AnsibleCloudStackCluster
from ansible_collections.ablestack.mold.plugins.modules.pod import AnsibleCloudStackPod


def test_exact_paged_pod_id():
    pod = AnsibleCloudStackPod(Mock(params={"zone": "zone-1", "id": "pod-2", "name": "new"}))
    pod._cs = Mock()
    pod.cs.listZones.return_value = [{"id": "zone-1", "name": "Zone"}]
    pod.cs.listPods.return_value = [{"id": "pod-1", "name": "new"}, {"id": "pod-2", "name": "old", "startip": []}]
    assert pod.get_pod()["name"] == "old"
    pod.cs.listPods.assert_called_once_with(fetch_list=True, zoneid="zone-1")


def test_cluster_scope():
    cluster = AnsibleCloudStackCluster(Mock(params={"zone": "zone-1", "pod": "pod-1", "name": "demo"}))
    cluster._cs = Mock()
    cluster.cs.listZones.return_value = [{"id": "zone-1", "name": "Zone"}]
    cluster.cs.listPods.return_value = [{"id": "pod-1", "name": "Pod"}]
    cluster.cs.listClusters.return_value = [{"id": "other", "name": "demo-old"}]
    assert cluster.get_cluster() is None
    cluster.cs.listClusters.assert_called_once_with(fetch_list=True, zoneid="zone-1", podid="pod-1")


@pytest.mark.parametrize("resource_id", [None, "unknown"])
def test_ambiguous_or_missing_id_never_mutates(resource_id):
    module = Mock(params={"state": "present"})
    module.fail_json.side_effect = ValueError("unsafe selector")
    client = AnsibleCloudStack(module)
    client._cs = Mock()
    client.cs.listHosts.return_value = [{"id": "a", "name": "host"}, {"id": "b", "name": "host"}]
    with pytest.raises(ValueError, match="unsafe selector"):
        client.find_infrastructure("listHosts", "host", resource_id)
