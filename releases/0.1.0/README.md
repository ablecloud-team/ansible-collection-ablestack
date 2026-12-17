# ABLESTACK Mold 0.1.0

[한국어](README.ko.md) · [Source and issue tracker](https://github.com/ablecloud-team/ansible-collection-ablestack)

Use this collection to query zones, manage a VM and build a dynamic inventory from ABLESTACK Mold. The development repository includes additional modules. Only the scope listed here is included in this release.

## Install and verify

Use an isolated controller environment. Install the Python dependency on every module execution host and on the controller for dynamic inventory.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install ansible-core==2.19.15 cs==5.2.0
export ANSIBLE_COLLECTIONS_PATH="$VIRTUAL_ENV/collections"
# For a downloaded archive, verify SHA256SUMS first.
sha256sum --check SHA256SUMS
ansible-galaxy collection install ./ablestack-mold-0.1.0.tar.gz --offline -p "$ANSIBLE_COLLECTIONS_PATH"
ansible-doc ablestack.mold.instance
```

After Galaxy publication, the equivalent online install is `ansible-galaxy collection install ablestack.mold:0.1.0`.
Use Python 3.12 / ansible-core 2.19, 3.13 / 2.20 or 3.14 / 2.21. The tested platform is Mold 4.23.0.0 on KVM.

## Connect and inspect

Set MOLD_ENDPOINT to your HTTPS API URL ending in /client/api. Inject MOLD_KEY and MOLD_SECRET at runtime. Use MOLD_VERIFY for a private CA bundle. Do not commit credentials. The client uses POST and HMAC-SHA256. After a timeout, check server state before retrying.

```bash
cd "$ANSIBLE_COLLECTIONS_PATH/ansible_collections/ablestack/mold"
ansible-playbook -i localhost, examples/mold/zones.yml
ansible-playbook -i localhost, examples/compute/show.yml -e mold_zone=ZONE_UUID -e vm_name=VM_NAME
ansible-inventory -i examples/inventory/mold-instances.yml --graph
ansible-inventory -i examples/inventory/mold-instances.yml --list
```

Replace ZONE_UUID and VM_NAME with values visible to your account. The inventory example selects running VMs with a default IPv4 address. It uses the cloudstack group and does not connect to guests.

## Scope

- `ablestack.mold.zone_info` lists visible zones.
- `ablestack.mold.instance_info` reads VM state, offering and volume information.
- `ablestack.mold.instance` supports creation, start, stop, restart, stopped VM offering changes and deletion. Use check mode before applying changes. Expunging a VM permanently removes its root volume.
- `ablestack.mold.instance` is also the inventory plugin. Use a file ending in mold-instances.yml or mold-instances.yaml.

A Running state does not prove guest readiness. Review privileges, storage capacity and guest network selection before any write.
See COPYING for the GPL license and individual files for attribution. Derived from ngine_io.cloudstack.
