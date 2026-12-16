# SPDX-License-Identifier: GPL-3.0-or-later
from unittest.mock import Mock

import pytest

from ansible_collections.ablestack.mold.plugins.modules.account import AnsibleCloudStackAccount
from ansible_collections.ablestack.mold.plugins.modules.domain import AnsibleCloudStackDomain
from ansible_collections.ablestack.mold.plugins.modules.project import AnsibleCloudStackProject
from ansible_collections.ablestack.mold.plugins.modules.user import AnsibleCloudStackUser

RESOURCE_ID = "d7b7066b-0543-4180-95a1-cf81059c4b60"


def service(cls, **params):
    module = Mock(params=params, check_mode=False)
    module.fail_json.side_effect = ValueError("unsafe selection")
    obj = cls(module)
    obj._cs = Mock()
    obj.cs.listDomains.return_value = [{"id": RESOURCE_ID, "path": "ROOT/team", "name": "team"}]
    return obj


@pytest.mark.parametrize("path", ["team", "/team", "/ROOT/team", "ROOT/team", RESOURCE_ID])
def test_domain_path_and_uuid(path):
    domain = service(AnsibleCloudStackDomain, path=path)
    assert domain.get_domain("id") == RESOURCE_ID


def test_root_domain_delete_refused():
    domain = service(AnsibleCloudStackDomain, path="ROOT")
    domain.cs.listDomains.return_value = [{"id": RESOURCE_ID, "path": "ROOT"}]
    with pytest.raises(ValueError, match="unsafe selection"):
        domain.absent_domain()
    domain.cs.deleteDomain.assert_not_called()


def test_account_domain_scope():
    account = service(AnsibleCloudStackAccount, name="customer", domain=RESOURCE_ID)
    account.cs.listAccounts.return_value = [
        {"id": "other", "domainid": "wrong", "name": "customer"},
        {"id": "expected", "domainid": RESOURCE_ID, "name": "customer"},
    ]
    assert account.get_account()["id"] == "expected"
    account.cs.listAccounts.assert_called_once_with(domainid=RESOURCE_ID, listall=True, fetch_list=True)


def test_wrong_user_scope_cannot_delete():
    user = service(AnsibleCloudStackUser, username="one", account="A", domain="team", state="absent")
    user.cs.listAccounts.return_value = [{"id": "a", "domainid": RESOURCE_ID, "name": "A"}]
    user.cs.listUsers.return_value = [{"id": "one", "username": "one", "domainid": RESOURCE_ID, "account": "B"}]
    assert user.absent_user() is None
    user.cs.deleteUser.assert_not_called()


def test_hide_user_credentials_by_default():
    user = service(AnsibleCloudStackUser, username="one")
    result = user.get_result({"username": "one", "apikey": "example", "secretkey": "private"})
    assert "user_api_key" not in result and "user_api_secret" not in result
    user.cs.getUserKeys.assert_not_called()


def test_uuid_selection_preserves_display_name():
    project = service(AnsibleCloudStackProject, name=RESOURCE_ID, domain="team")
    project.get_account = Mock(return_value="owner")
    project.cs.listProjects.return_value = [{"id": RESOURCE_ID, "domainid": RESOURCE_ID, "name": "test", "displaytext": "custom"}]
    assert project.present_project()["displaytext"] == "custom"
    project.cs.listProjects.assert_called_once_with(domainid=RESOURCE_ID, account="owner", listall=False, fetch_list=True)
    project.cs.updateProject.assert_not_called()


def test_missing_project_uuid_never_creates():
    project = service(AnsibleCloudStackProject, name=RESOURCE_ID, domain="team")
    project.get_account = Mock(return_value="owner")
    project.cs.listProjects.return_value = []
    with pytest.raises(ValueError, match="unsafe selection"):
        project.present_project()
    project.cs.createProject.assert_not_called()


def test_ambiguous_project_never_deletes():
    project = service(AnsibleCloudStackProject, name="duplicate", domain=RESOURCE_ID)
    project.get_account = Mock(return_value=None)
    project.cs.listProjects.return_value = [{"name": "duplicate", "id": n, "domainid": RESOURCE_ID} for n in ("one", "two")]
    with pytest.raises(ValueError, match="unsafe selection"):
        project.absent_project()
    project.cs.deleteProject.assert_not_called()
