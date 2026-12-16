# -*- coding: utf-8 -*-
# Copyright (c) 2024, Lorenzo Tanganelli
# Simplified BSD License (see licenses/simplified_bsd.txt or https://opensource.org/licenses/BSD-2-Clause)

from __future__ import absolute_import, division, print_function

__metaclass__ = type


import base64
import hashlib
import hmac
import os
from urllib.parse import quote, urlsplit

from ansible.module_utils.parsing.convert_bool import boolean

try:
    from cs import CloudStack
    from requests.exceptions import SSLError, Timeout
except ImportError:
    MoldClient = None
else:

    class MoldClient(CloudStack):
        """Use Mold ApiServer's HMAC-SHA256 over the SDK's transformed parameters."""

        def _sign(self, data):
            # Java URLEncoder leaves '*' literal but escapes '~'.
            canonical = "&".join(key + "=" + quote(value, safe="*").replace("~", "%7E") for key, value in sorted(data.items()) if key.lower() != "signature")
            digest = hmac.new(self.secret.encode("utf-8"), canonical.lower().encode("utf-8"), hashlib.sha256)
            data["signature"] = base64.b64encode(digest.digest()).decode("ascii")


class MoldError(Exception):
    """A diagnostic safe to return to the caller."""


def create_client(options):
    if MoldClient is None:
        raise MoldError("Install the Python cs library on the execution host.")
    if not all(options.get(name) for name in ("api_url", "api_key", "api_secret")):
        raise MoldError("Mold requires api_url, api_key and api_secret.")
    endpoint = options["api_url"]
    if "://" not in endpoint:
        endpoint = "https://" + endpoint
    try:
        url = urlsplit(endpoint)
        if url.scheme not in ("https", "http") or not url.hostname or url.username is not None or url.query or url.fragment:
            raise ValueError
        timeout = int(options.get("api_timeout", 10))
        if timeout <= 0:
            raise MoldError("api_timeout must be positive.")
        method = options.get("api_http_method", "post")
        if method not in ("get", "post"):
            raise MoldError("api_http_method must be get or post.")
        validate = options.get("validate_certs")
        if validate is None:
            validate = not boolean(os.environ.get("CLOUDSTACK_DANGEROUS_NO_TLS_VERIFY", "false"), strict=True)
        ca = options.get("api_verify_ssl_cert")
        if ca and not validate:
            raise MoldError("A CA bundle requires validate_certs=true.")
        if ca and not os.path.isfile(ca):
            raise MoldError("api_verify_ssl_cert must point to a CA bundle file.")
        return MoldClient(
            endpoint=endpoint,
            key=options["api_key"],
            secret=options["api_secret"],
            method=method,
            timeout=timeout,
            verify=ca or None,
            dangerous_no_tls_verify=not validate,
        )
    except (TypeError, ValueError, OSError):
        raise MoldError("Invalid Mold endpoint or connection settings.") from None


def api_error(command, data, status=None):
    # Never stringify SDK exceptions or server messages: they can contain
    # signed URLs, credentials, and arbitrary request parameters.
    code = data.get("errorcode") if isinstance(data, dict) else None
    detail = "permission denied" if status in (401, 403) or str(code) in ("401", "403", "511") else "API request failed"
    if isinstance(status, int):
        detail += " (HTTP %d)" % status
    if str(code).isdigit():
        detail += " (Mold %s)" % code
    return MoldError("%s: %s" % (command, detail))


def request(client, command, **params):
    try:
        response = getattr(client, command)(**params)
    except SSLError:
        raise MoldError("%s: TLS handshake failed. Check the endpoint and CA bundle." % command) from None
    except Timeout:
        raise MoldError("%s: HTTP request timed out." % command) from None
    except Exception as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        raise api_error(command, getattr(exc, "error", None), status) from None
    if isinstance(response, dict) and ("errortext" in response or "errorcode" in response):
        raise api_error(command, response)
    return response
