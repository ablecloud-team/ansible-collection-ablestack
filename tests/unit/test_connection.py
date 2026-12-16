# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from ansible.module_utils.common.arg_spec import ArgumentSpecValidator
from requests.exceptions import SSLError, Timeout

from ansible_collections.ablestack.mold.plugins.module_utils import cloudstack, cloudstack_api as api


@pytest.fixture
def connection(monkeypatch):
    for name in ("MOLD", "CLOUDSTACK"):
        for suffix in ("METHOD", "VERIFY", "TIMEOUT", "DANGEROUS_NO_TLS_VERIFY", "VALIDATE_CERTS", "JOB_TIMEOUT", "POLL_INTERVAL"):
            monkeypatch.delenv(name + "_" + suffix, raising=False)
        monkeypatch.setenv(name + "_KEY", name + "-key")
        monkeypatch.setenv(name + "_SECRET", name + "-secret")
        monkeypatch.setenv(name + "_ENDPOINT", name.lower() + ".example/client/api")
    return ArgumentSpecValidator(cloudstack.cs_argument_spec())


def test_precedence_and_masking(connection, monkeypatch):
    resolved = connection.validate({})
    assert not resolved.error_messages
    assert all(cloudstack.cs_argument_spec()[k]["no_log"] for k in ("api_key", "api_secret"))
    client = api.create_client(resolved.validated_parameters)
    assert (client.endpoint, client.method, client.verify) == ("https://mold.example/client/api", "post", True)
    assert (client.key, client.secret) == ("MOLD-key", "MOLD-secret")
    monkeypatch.delenv("MOLD_KEY")
    monkeypatch.setenv("MOLD_TIMEOUT", "30")
    params = connection.validate({"api_secret": "explicit", "api_http_method": "get", "api_timeout": 12}).validated_parameters
    client = api.create_client(params)
    assert (client.key, client.secret, client.method, client.timeout) == ("CLOUDSTACK-key", "explicit", "get", 12)
    assert "api_key" not in cloudstack.AnsibleCloudStack(Mock(params=params)).result


def test_tls_options(connection, monkeypatch, tmp_path):
    bundle = tmp_path / "ca.pem"
    bundle.touch()
    monkeypatch.setenv("MOLD_VERIFY", str(bundle))
    assert api.create_client(connection.validate({}).validated_parameters).verify == str(bundle)
    with pytest.raises(api.MoldError, match="CA bundle"):
        api.create_client(connection.validate({"validate_certs": False}).validated_parameters)
    monkeypatch.delenv("MOLD_VERIFY")
    monkeypatch.setenv("CLOUDSTACK_DANGEROUS_NO_TLS_VERIFY", "false")
    assert api.create_client(connection.validate({}).validated_parameters).verify is True
    monkeypatch.setenv("MOLD_VALIDATE_CERTS", "false")
    assert api.create_client(connection.validate({}).validated_parameters).verify is False
    assert api.create_client(connection.validate({"validate_certs": True}).validated_parameters).verify is True


@pytest.mark.parametrize(
    "options", [{"api_url": "ftp://example"}, {"api_url": "https://user:pw@example"}, {"api_timeout": 0}, {"api_verify_ssl_cert": "/nonexistent/mold.pem"}]
)
def test_invalid_settings(connection, options):
    with pytest.raises(api.MoldError):
        api.create_client(connection.validate(options).validated_parameters)


@pytest.mark.parametrize("error, message", [(Timeout("private"), "timed out"), (SSLError("private"), "TLS"), (ValueError("private"), "failed")])
def test_transport_errors(error, message):
    client = Mock()
    client.listZones.side_effect = error
    with pytest.raises(api.MoldError, match=message) as exc:
        api.request(client, "listZones")
    assert "private" not in str(exc.value)


@pytest.mark.parametrize("as_exception", [True, False])
def test_permission_denied(as_exception):
    client = Mock()
    data = {"errorcode": 403, "errortext": "MOLD-key MOLD-secret signed URL"}
    if as_exception:
        error = RuntimeError(data["errortext"])
        error.error = data
        error.response = SimpleNamespace(status_code=403)
        client.listZones.side_effect = error
    else:
        client.listZones.return_value = data
    with pytest.raises(api.MoldError, match="permission denied") as exc:
        api.request(client, "listZones")
    assert "403" in str(exc.value)
    assert "MOLD-" not in str(exc.value)


@pytest.fixture
def jobs(monkeypatch):
    clock = Mock(now=0)
    clock.monotonic.side_effect = lambda: clock.now
    clock.sleep.side_effect = lambda seconds: setattr(clock, "now", clock.now + seconds)
    monkeypatch.setattr(cloudstack, "time", clock)
    module = Mock(params={"api_job_timeout": 3, "api_poll_interval": 2})
    module.fail_json.side_effect = reject
    service = cloudstack.AnsibleCloudStack(module)
    service._cs = Mock(timeout=10)
    return service, clock


def reject(msg, **kwargs):
    raise api.MoldError(msg)


def test_async_success(jobs):
    service, clock = jobs
    assert service.poll_job({"id": 1}) == {"id": 1}
    service.cs.queryAsyncJobResult.side_effect = [{"jobstatus": "0"}, {"jobstatus": 1, "jobresult": {"vm": {"id": 1}}}]
    assert service.poll_job({"jobid": "abc"}, "vm") == {"id": 1}
    assert service.cs.timeout == 10
    assert "jobid" not in service.result
    clock.sleep.assert_called_once_with(2)


@pytest.mark.parametrize(
    "response",
    [
        {"jobstatus": 2},
        {"jobstatus": "2", "jobresult": {"errortext": "private"}},
        {"jobstatus": 1},
        {"jobstatus": 1, "jobresult": {}},
        {"jobstatus": 1, "jobresult": {"success": False}},
        {"jobstatus": -1},
        None,
    ],
)
def test_async_failure(jobs, response):
    service, clock = jobs
    service.cs.queryAsyncJobResult.return_value = response
    with pytest.raises(api.MoldError) as exc:
        service.poll_job({"jobid": "abc"})
    assert "private" not in str(exc.value)
    assert service.result["jobid"] == "abc"
    assert service.cs.timeout == 10
    clock.sleep.assert_not_called()


def test_async_time_budget(jobs):
    service, clock = jobs
    budgets = []

    def pending(jobid):
        assert jobid == "abc"
        budgets.append(service.cs.timeout)
        return {"jobstatus": 0}

    service.cs.queryAsyncJobResult.side_effect = pending
    with pytest.raises(api.MoldError, match="timed out"):
        service.poll_job({"jobid": "abc"})
    assert budgets == [3, 1]
    assert clock.now == 3
    assert service.cs.timeout == 10


@pytest.mark.parametrize("option", ["api_job_timeout", "api_poll_interval"])
def test_invalid_poll_settings(option):
    module = Mock(params={option: 0})
    module.fail_json.side_effect = reject
    with pytest.raises(api.MoldError, match=option):
        cloudstack.AnsibleCloudStack(module)


def test_success_only_delete(jobs):
    service, clock = jobs
    service.cs.queryAsyncJobResult.return_value = {"jobstatus": 1, "jobresult": {"success": True}}
    assert service.poll_job({"jobid": "abc"}, "account") == {"jobid": "abc"}
    clock.sleep.assert_not_called()


def test_mold_signature():
    client = api.create_client(dict(api_key="key", api_secret="test", api_url="https://example.invalid/client/api", validate_certs=True))
    data = {"name": "A B+~*/", "command": "listZones", "apiKey": "key"}
    client._sign(data)
    assert data["signature"] == "tFCcAoqorF8j7Xg/ghYfJsDGT2NzwymFcGDHXykB7LI="
