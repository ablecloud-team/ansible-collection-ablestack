# ABLESTACK Mold Ansible Collection

[한국어 사용 가이드](README.ko.md) · [Examples](examples/) · [Development](CONTRIBUTING.md)

Manage VMs, networks, storage, SharedFS and NAS backups with `ablestack.mold`.
For a first run, install the collection, supply credentials and [list zones](#first-connection).
The example runs on the controller and needs no SSH access to guests.

**Release scope:** The [0.1.0 Galaxy candidate](releases/0.1.0/README.md) contains only zone_info, instance_info, instance and the dynamic inventory plugin. Building directly from this checkout produces the full development collection. Use separate installation paths for the two builds.

## Install from source

This is a **development build**. [Galaxy publication](https://github.com/ablecloud-team/ansible-collection-ablestack/issues/18) is pending.
Use the source archive workflow below. Run the remaining commands from the repository root in the same Bash session.

```bash
git clone https://github.com/ablecloud-team/ansible-collection-ablestack.git
cd ansible-collection-ablestack
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install 'ansible-core==2.19.15' -r requirements.txt
export ANSIBLE_COLLECTIONS_PATH="$VIRTUAL_ENV/collections"
ansible-galaxy collection build --force
ansible-galaxy collection install ./ablestack-mold-0.1.0.tar.gz --offline --force -p "$ANSIBLE_COLLECTIONS_PATH"
ansible-galaxy collection list ablestack.mold
ansible-doc ablestack.mold.instance
```

Use the archive filename printed by the build if the version changes.
The collection archive includes the examples, but Python dependencies must be installed separately.
Install `cs>=5.2.0,<6` on the host that executes modules. Inventory and lookup plugins use the controller's Python.
If you delegate work, check the delegated host's Python environment and CA path.

### Tested combinations

| Python | ansible-core | cs | Mold |
|---|---|---|---|
| 3.12 | 2.19.15 | 5.2.0 | 4.23.0.0 KVM |
| 3.13 | 2.20.12 | 5.2.0 | 4.23.0.0 KVM |
| 3.14 | 2.21.7 | 5.2.0 | 4.23.0.0 KVM |

These combinations passed the core integration suite. The inherited minimum in
`meta/runtime.yml` does not establish compatibility with older releases.
[Feature coverage](docs/mold-extensions.md) varies by provider. Live storage tests used Glue GFS. RBD selection was tested with simulated responses.

## First connection

Use a scoped API key pair from Mold. Replace the example endpoint. A credential manager can supply both values to the process.
For an interactive shell, the following prompts keep them out of command history.

```bash
export MOLD_ENDPOINT='https://mold.example.org/client/api'
read -rs -p 'Mold API key: ' MOLD_KEY && echo
read -rs -p 'Mold API secret: ' MOLD_SECRET && echo
export MOLD_KEY MOLD_SECRET
export MOLD_VALIDATE_CERTS=true
# For a private CA, uncomment and set the absolute path to the trusted PEM bundle.
# export MOLD_VERIFY=/etc/ssl/certs/mold-ca.pem
ansible-playbook -i localhost, examples/mold/zones.yml
```

A successful run lists only the names and UUIDs of visible zones and ends with `changed=0` and `failed=0`.
Use a returned UUID for `ZONE`. Do not store credentials in playbooks, inventory, command arguments or Git.
Use `no_log: true` when working with generated keys, guest passwords or sensitive return values. Run `unset MOLD_KEY MOLD_SECRET` when done.

### Connection options

Explicit module or plugin options take precedence over `MOLD_*`, then the corresponding `CLOUDSTACK_*` variable, then the default.

| Option | Environment | Default or meaning |
|---|---|---|
| `api_url` | `MOLD_ENDPOINT` | Required API endpoint. A missing scheme implies HTTPS |
| `api_key`, `api_secret` | `MOLD_KEY`, `MOLD_SECRET` | Required API credentials |
| `api_http_method` | `MOLD_METHOD` | `post`. Use `get` only where supported |
| `validate_certs` | `MOLD_VALIDATE_CERTS` | `true` |
| `api_verify_ssl_cert` | `MOLD_VERIFY` | Optional private CA bundle path, requires verification |
| `api_timeout` | `MOLD_TIMEOUT` | 10 seconds per HTTP request |
| `api_job_timeout` | `MOLD_JOB_TIMEOUT` | 600 seconds per asynchronous job |
| `api_poll_interval` | `MOLD_POLL_INTERVAL` | 2 seconds between checks |

Use positive integers for timeouts and polling. A timeout does not cancel a server operation.
Inspect the job ID and the current resource state before retrying.

## Read-only examples

Replace the sample values with your own zone UUID and VM name. The VM example uses an exact name within the zone.

```bash
ZONE='replace-with-zone-uuid'
ansible-playbook -i localhost, examples/compute/show.yml -e "mold_zone=$ZONE" -e vm_name=web-01
ansible-playbook -i localhost, examples/network/list.yml -e "mold_zone=$ZONE"
ansible-playbook -i localhost, examples/storage/pools.yml -e "mold_zone=$ZONE"
ansible-playbook -i localhost, examples/mold/inspect.yml -e "mold_zone=$ZONE"
```

| Example | Result |
|---|---|
| [VM](examples/compute/show.yml) | ID, power state, offering and disk count |
| [Network](examples/network/list.yml) | Network names and enabled isolated offerings |
| [Storage](examples/storage/pools.yml) | Pool type, state and physical free space. Add `-e pool_type=RBD` or `-e pool_type=SharedMountPoint` to filter |
| [Mold](examples/mold/inspect.yml) | Counts of pools, SharedFS instances, backup offerings and recovery points |

Pool and infrastructure queries can require elevated permissions. Use `ansible-doc ablestack.mold.MODULE` to check inputs and return values.

## Dynamic inventory

The [inventory source](examples/inventory/mold-instances.yml) includes running VMs with a default IPv4 address.
It creates groups by zone and state. The [report](examples/inventory/report.yml) uses only debug tasks and does not connect to the guests.

```bash
ansible-inventory -i examples/inventory/mold-instances.yml --graph
ansible-inventory -i examples/inventory/mold-instances.yml --list
ansible-playbook -i examples/inventory/mold-instances.yml examples/inventory/report.yml
```

Use a filename ending in `mold-instances.yml` or `mold-instances.yaml`.
Use `filter_by_zone`, `filter_by_account`, `filter_by_domain`, `filter_by_project`, `filter_by_vpc`, `filter_by_state` or `filter_by_tags` to narrow results.
The group is `cloudstack`. Duplicate names receive a UUID suffix. The default address comes from the default NIC.
If `skip_missing_address` is false, hosts without an address remain in inventory without `ansible_host`. Inventory output can contain private addresses and tags.

## Disposable lab

Use [the lab](examples/mold/lab.yml) only in a test account. It creates a random `moldlab-` prefix, an isolated network,
a stopped VM and a 1 GiB disk. It repeats the VM declaration, verifies attachment and removes the disk, VM with its root disk, and network in an `always` block.

1. Copy [the variables](examples/mold/lab-vars.yml.example) to a private working directory. Replace all sample values. Use a free private /24 gateway ending in .1 and an enabled non-VPC isolated offering with automatic VLAN selection.
2. Select a ready KVM template, fixed compute offering, custom-size shared disk offering and an available shared pool. Use the exact names or UUIDs. Check capacity, quotas and permissions first.
3. Preview the network. Later tasks require its real UUID and are skipped during the preview. Only the final command creates resources.

```bash
cp examples/mold/lab-vars.yml.example ~/mold-lab.yml
# Edit ~/mold-lab.yml before continuing.
ansible-playbook -i localhost, examples/mold/lab.yml -e "@$HOME/mold-lab.yml" --check
ansible-playbook -i localhost, examples/mold/lab.yml -e "@$HOME/mold-lab.yml" -e apply_lab=true
```

An independent run creates a new prefix. If execution is interrupted or an API job times out before returning its ID, check the printed prefix and ownership in Mold before cleanup.
The lab is separate from the [maintainer integration suite](docs/mold-integration.md).

## Move from ngine_io.cloudstack

| Existing usage | Mold equivalent |
|---|---|
| `ngine_io.cloudstack.instance` | `ablestack.mold.instance` |
| Inventory `plugin: ngine_io.cloudstack.instance` | `plugin: ablestack.mold.instance` |
| `lookup('ngine_io.cloudstack.api', ...)` | `lookup('ablestack.mold.api', ...)` |
| `group/ngine_io.cloudstack.cloudstack` in module defaults | `group/ablestack.mold.mold` |
| `CLOUDSTACK_ENDPOINT`, `CLOUDSTACK_KEY`, `CLOUDSTACK_SECRET` | Replace the prefix with `MOLD_` and check for stale overrides |

Update collection lists, roles and inventory sources. The legacy inventory filename suffix `cloudstack-instances.yml` is accepted.
Mold 4.23 uses HMAC-SHA256. The collection overrides the SDK signer only for its own client and does not retry with SHA1.
Remove `CLOUDSTACK_DANGEROUS_NO_TLS_VERIFY` before switching. If no positive setting is provided, a legacy value of true disables certificate validation.
Test with zone discovery first. Review `--check` on one disposable VM before moving workloads. Use `state: started` for a running VM.
`Running` is a returned power state and does not guarantee guest readiness. A forced configuration change can restart a VM.

| Symptom | Check |
|---|---|
| Module or plugin missing | Compare `ansible --version`, `ansible-galaxy collection list` and the activated environment |
| HTTP 401 | Key pair, endpoint, clock synchronization and Mold signing support |
| HTTP 432 | API availability and role permissions in the selected zone |
| TLS handshake fails | Endpoint hostname, certificate chain and readable CA file on the execution host |
| Empty inventory | Scope, power state and the default NIC's IPv4 address |

## Development and attribution

See the [proposed compatibility policy](docs/compatibility.md#english-summary) and [release checklist](docs/release-readiness.md).

For `ansible-test`, use a checkout ending in `ansible_collections/ablestack/mold`. See [CONTRIBUTING](CONTRIBUTING.md).
[Migration and backup scope](docs/mold-extensions.md) and [network limitations](docs/network-validation.md) include provider-specific test results in Korean.

Derived from [ngine_io.cloudstack](https://github.com/ngine-io/ansible-collection-cloudstack/tree/1c164d665b177fdc5e44cc80c5de113eb0d13fbc).
The historical changelog covers the original project. This fork changes the collection identity, routing, inventory, modules, examples and build configuration.
Licensed under [GPL-3.0-or-later](COPYING). Original authors and individual file license notices, including BSD notices, are retained.
