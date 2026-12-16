# Copyright (c) 2024, Lorenzo Tanganelli
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = """
name: api
author: Lorenzo Tanganelli (@tanganellilore)
short_description: Iteract with the Cloudstack API via lookup
requirements:
  - None
description:
  - Returns GET requests from the Cloudstack API.
options:
  _terms:
    description:
      - The endpoint to query, i.e. listUserData, listVirtualMachines, etc.
    required: True
  query_params:
    description:
      - The query parameters to search for in the form of key/value pairs.
    type: dict
    required: False
extends_documentation_fragment:
- ablestack.mold.cloudstack
- ablestack.mold.cloudstack_environment
notes:
  - If the query is not filtered properly this can cause a performance impact.
"""

EXAMPLES = """
- name: List all UserData from the API
  set_fact:
    controller_settings: "{{ lookup('ablestack.mold.api', 'listUserData', query_params={ 'listall': true }) }}"

- name: List all Virtual Machines from the API
  set_fact:
    virtual_machines: "{{ lookup('ablestack.mold.api', 'listVirtualMachines') }}"

- name: List specific Virtual Machines from the API
  set_fact:
    virtual_machines: "{{ lookup('ablestack.mold.api', 'listVirtualMachines', query_params={ 'name': 'myvmname' }) }}"
"""

RETURN = """
_raw:
  description:
    - Response from the API
  type: dict
  returned: on successful request
"""

from ansible.plugins.lookup import LookupBase
from ansible.errors import AnsibleError
from ..module_utils.cloudstack_api import MoldError, create_client, request


class LookupModule(LookupBase):
    def run(self, terms, variables=None, **kwargs):
        if len(terms) != 1:
            raise AnsibleError("You must pass exactly one endpoint to query")
        self.set_options(direct=kwargs)
        try:
            client = create_client(self.get_options())
            res = request(client, terms[0], **(self.get_option("query_params") or {}))
        except MoldError as exc:
            raise AnsibleError(str(exc)) from None
        if res is None:
            return []
        if isinstance(res, list):
            return res

        return [res]
