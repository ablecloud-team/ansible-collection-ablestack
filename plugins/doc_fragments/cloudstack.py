# -*- coding: utf-8 -*-

# Copyright (c) 2015, René Moser <mail@renemoser.net>
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type


class ModuleDocFragment(object):

    # Standard cloudstack documentation fragment
    DOCUMENTATION = """
options:
  api_key:
    description:
      - API key of the CloudStack API.
      - Defaults to C(MOLD_KEY), then C(CLOUDSTACK_KEY).
    type: str
    required: true
  api_secret:
    description:
      - Secret key of the CloudStack API.
      - Defaults to C(MOLD_SECRET), then C(CLOUDSTACK_SECRET).
    type: str
    required: true
  api_url:
    description:
      - URL of the CloudStack API e.g. https://cloud.example.com/client/api.
      - Defaults to C(MOLD_ENDPOINT), then C(CLOUDSTACK_ENDPOINT).
    type: str
    required: true
  api_http_method:
    description:
      - HTTP method used to query the API endpoint.
      - Defaults to C(MOLD_METHOD), then C(CLOUDSTACK_METHOD).
    type: str
    choices: [ get, post ]
    default: post
  api_timeout:
    description:
      - HTTP timeout in seconds.
      - Defaults to C(MOLD_TIMEOUT), then C(CLOUDSTACK_TIMEOUT).
    type: int
    default: 10
  api_job_timeout:
    description:
      - Maximum seconds to wait for each asynchronous job in modules that poll.
      - Defaults to C(MOLD_JOB_TIMEOUT), then C(CLOUDSTACK_JOB_TIMEOUT).
    type: int
    default: 600
  api_poll_interval:
    description:
      - Positive delay in seconds between job status checks.
      - Defaults to C(MOLD_POLL_INTERVAL), then C(CLOUDSTACK_POLL_INTERVAL).
    type: int
    default: 2
  api_verify_ssl_cert:
    description:
      - Verify CA authority cert file.
      - Defaults to C(MOLD_VERIFY), then C(CLOUDSTACK_VERIFY).
    type: str
  validate_certs:
    description:
      - If V(false), SSL certificates will not be validated.
      - Defaults to C(MOLD_VALIDATE_CERTS), then C(CLOUDSTACK_VALIDATE_CERTS). Certificate validation is enabled by default.
      - This should only be used on personally controlled sites using self-signed certificates.
    type: bool
    version_added: 2.4.0
requirements:
  - cs >= 5.2.0, < 6
notes:
  - This module supports check mode.
"""
