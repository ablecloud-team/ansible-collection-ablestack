# ABLESTACK Mold Ansible Collection

`ablestack.mold` is under development. Galaxy publication and live Mold
compatibility checks are tracked in [Epic #1](https://github.com/ablecloud-team/ansible-collection-ablestack/issues/1).
The version in galaxy.yml identifies the development build.

Mold 4.23 signs API requests with HMAC-SHA256. Install the supported
`cs` version from requirements.txt. The collection overrides the SDK's
SHA1 signer without changing the process-wide SDK. It does not retry
failed requests with a weaker signature. SHA1-only CloudStack endpoints
and simulators are outside this compatibility check.

## Build and install from this checkout

Use a Python virtual environment on the control node. The following example
uses Python 3.12 and ansible-core 2.19. Install the cs library wherever the
modules execute, including the controller for inventory and lookup plugins.

```bash
python -m pip install 'ansible-core~=2.19.0' -r requirements.txt
ansible-galaxy collection build --force
ansible-galaxy collection install ./ablestack-mold-0.1.0.tar.gz --force
ansible-doc ablestack.mold.zone_info
```

Supply `MOLD_ENDPOINT`, `MOLD_KEY` and `MOLD_SECRET` at runtime. Explicit
options override `MOLD_*` variables, which override their `CLOUDSTACK_*`
counterparts. POST and TLS certificate validation are the defaults. For a
private CA, set `MOLD_VERIFY` to the CA bundle file. Review the
[connection and timeout settings](docs/docsite/rst/guide.rst) before migrating.
Do not commit credentials.

```yaml
- name: List Mold zones
  hosts: localhost
  connection: local
  gather_facts: false
  vars:
    ansible_python_interpreter: "{{ ansible_playbook_python }}"
  tasks:
    - name: Read zones
      ablestack.mold.zone_info: {}
      register: result
    - ansible.builtin.debug:
        var: result.zones
```

See the [inventory example](examples/inventory/mold-instances.yml) and [filter guide](docs/dynamic-inventory.md).

For inventory, save the following as `mold-instances.yml` and run
`ansible-inventory -i mold-instances.yml --graph`.

```yaml
plugin: ablestack.mold.instance
```

See [Mold storage, migration and backup modules](docs/mold-extensions.md) and the [read-only inspection playbook](examples/mold/inspect.yml).

## Development and attribution

Check out the repository under `ansible_collections/ablestack/mold` to run
`ansible-test sanity --test compile --local`. See [CONTRIBUTING](CONTRIBUTING.md).

Derived from [ngine_io.cloudstack](https://github.com/ngine-io/ansible-collection-cloudstack/tree/1c164d665b177fdc5e44cc80c5de113eb0d13fbc).
The historical changelog covers the original project. This fork changes the
collection identity, routing, examples, inventory and build configuration.
The collection is licensed under [GPL-3.0-or-later](COPYING).
Original authors and individual file license notices, including BSD notices,
are retained.
