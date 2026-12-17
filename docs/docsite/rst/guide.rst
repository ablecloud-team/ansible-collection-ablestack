ABLESTACK Mold user guide
=========================

Use the ``ablestack.mold`` collection on a Linux or WSL controller with access to
the Mold API. See the `English installation and migration guide
<https://github.com/ablecloud-team/ansible-collection-ablestack/blob/main/README.md>`_
or the `Korean guide
<https://github.com/ablecloud-team/ansible-collection-ablestack/blob/main/README.ko.md>`_.

Install a local build
---------------------

Run these commands from the source checkout in a Python 3.12 virtual environment.

.. code-block:: bash

    python -m pip install 'ansible-core==2.19.15' -r requirements.txt
    export ANSIBLE_COLLECTIONS_PATH="$VIRTUAL_ENV/collections"
    ansible-galaxy collection build --force
    ansible-galaxy collection install ./ablestack-mold-0.1.0.tar.gz --offline --force -p "$ANSIBLE_COLLECTIONS_PATH"
    ansible-doc ablestack.mold.zone_info

The development archive includes the example playbooks. Install ``cs>=5.2.0,<6``
on module execution hosts and on the controller for inventory and lookup.
The tested combinations use cs 5.2.0 with Python 3.12 / ansible-core 2.19,
Python 3.13 / 2.20, and Python 3.14 / 2.21.

Connect to Mold
---------------

Set ``MOLD_ENDPOINT`` to the API endpoint, such as
``https://mold.example.org/client/api``. Inject ``MOLD_KEY`` and ``MOLD_SECRET``
through the runtime environment. For private certificates, point ``MOLD_VERIFY``
at the trusted CA bundle. Keep ``MOLD_VALIDATE_CERTS=true``.

Explicit options take precedence over ``MOLD_*`` and then ``CLOUDSTACK_*`` environment
variables. Remove the legacy ``CLOUDSTACK_DANGEROUS_NO_TLS_VERIFY`` override.
Mold uses HMAC-SHA256 and defaults to POST. Set ``MOLD_TIMEOUT``,
``MOLD_JOB_TIMEOUT`` and ``MOLD_POLL_INTERVAL`` to positive numbers of seconds
(defaults 10, 600 and 2, respectively). Check server job status before retrying.

Read-only examples
------------------

.. code-block:: bash

    ansible-playbook -i localhost, examples/mold/zones.yml
    ZONE='replace-with-zone-uuid'
    ansible-playbook -i localhost, examples/compute/show.yml -e "mold_zone=$ZONE" -e vm_name=web-01
    ansible-playbook -i localhost, examples/network/list.yml -e "mold_zone=$ZONE"
    ansible-playbook -i localhost, examples/storage/pools.yml -e "mold_zone=$ZONE"
    ansible-inventory -i examples/inventory/mold-instances.yml --graph
    ansible-playbook -i examples/inventory/mold-instances.yml examples/inventory/report.yml

The inventory source selects running guests with a default IPv4 address. Its
report reads inventory variables without contacting the guests. Replace
``ngine_io.cloudstack`` with ``ablestack.mold`` in task and plugin names. To
start a VM, use ``state: started``. The API returns the power state ``Running``.

Disposable lab
--------------

The `lab playbook
<https://github.com/ablecloud-team/ansible-collection-ablestack/blob/main/examples/mold/lab.yml>`_
creates an isolated network, stopped VM and data volume, then deletes the
fixtures. See the installation guide for variables and explicit opt-in.
Check mode previews the network only. If a job is interrupted, verify the
printed resource prefix and ownership in Mold before cleanup.
