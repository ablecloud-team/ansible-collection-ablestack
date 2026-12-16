# -*- coding: utf-8 -*-

# Copyright (c) 2015, René Moser <mail@renemoser.net>
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type


class ModuleDocFragment(object):

    # Additional Cloudstack Configuration with Environment Variables Mappings
    DOCUMENTATION = """
options:
  api_key:
    env:
      - name: CLOUDSTACK_KEY
      - name: MOLD_KEY
  api_secret:
    env:
      - name: CLOUDSTACK_SECRET
      - name: MOLD_SECRET
  api_url:
    env:
      - name: CLOUDSTACK_ENDPOINT
      - name: MOLD_ENDPOINT
  api_http_method:
    env:
      - name: CLOUDSTACK_METHOD
      - name: MOLD_METHOD
  api_timeout:
    env:
      - name: CLOUDSTACK_TIMEOUT
      - name: MOLD_TIMEOUT
  api_verify_ssl_cert:
    env:
      - name: CLOUDSTACK_VERIFY
      - name: MOLD_VERIFY
  validate_certs:
    env:
      - name: CLOUDSTACK_VALIDATE_CERTS
      - name: MOLD_VALIDATE_CERTS
  api_job_timeout:
    env:
      - name: CLOUDSTACK_JOB_TIMEOUT
      - name: MOLD_JOB_TIMEOUT
  api_poll_interval:
    env:
      - name: CLOUDSTACK_POLL_INTERVAL
      - name: MOLD_POLL_INTERVAL
"""
