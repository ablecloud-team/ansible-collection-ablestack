#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$(pwd -P)
[[ "$root" == */ansible_collections/ablestack/mold ]] || { echo "See CONTRIBUTING.md for checkout layout" >&2; exit 1; }
py=$(python -c 'import sys; print("%d.%d" % sys.version_info[:2])')
case "$py" in
  3.12|3.13|3.14) ;;
  *) echo "Use Python 3.12, 3.13 or 3.14" >&2; exit 1 ;;
esac
python -m pip check
PYTHONPATH="${root%/ansible_collections/ablestack/mold}" python -m pytest -q tests/unit
ansible-test sanity --local --python "$py" --requirements \
  --test compile --test shebang --test import --test runtime-metadata --test validate-modules --test ansible-doc --test yamllint

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
ansible-galaxy collection build --output-path "$work"
cd "$work"
unset PYTHONPATH
export ANSIBLE_HOME="$work/home" ANSIBLE_COLLECTIONS_PATH="$work/collections" ANSIBLE_COLLECTIONS_SCAN_SYS_PATH=false
ansible-galaxy collection install ./ablestack-mold-*.tar.gz --offline -p "$ANSIBLE_COLLECTIONS_PATH"
ansible-playbook -i localhost, --syntax-check "$root/tests/mold/lifecycle.yml"
installed="$ANSIBLE_COLLECTIONS_PATH/ansible_collections/ablestack/mold"
for example in "$root"/examples/*/*.yml; do
  relative=${example#"$root"/}
  test -f "$installed/$relative"
  if [[ "$relative" != "examples/inventory/mold-instances.yml" ]]; then
    ansible-playbook -i localhost, --syntax-check "$installed/$relative"
  fi
done
ansible-doc -t inventory -j ablestack.mold.instance > inventory.json
ansible-doc -t lookup -j ablestack.mold.api > lookup.json
ansible-doc -l ablestack.mold | awk '{print $1}' > module-names
mapfile -t modules < module-names
ansible-doc -j "${modules[@]}" > modules.json
python - "$root" <<'PY'
import json
import sys
from pathlib import Path

installed = Path("collections/ansible_collections/ablestack/mold").resolve()
for unexpected in (".pytest_cache", "requirements-dev.txt", "tests/output", "tests/mold"):
    if (installed / unexpected).exists():
        sys.exit(f"Development artifact included in collection: {unexpected}")
for kind, names in {
    "modules": {p.stem for p in Path(sys.argv[1], "plugins/modules").glob("[!_]*.py")},
    "inventory": {"instance"},
    "lookup": {"api"},
}.items():
    docs = json.loads(Path(kind + ".json").read_text())
    if not names or set(docs) != {"ablestack.mold." + n for n in names}:
        sys.exit(f"Unexpected {kind} in package: {set(docs)}")
    for plugin in docs.values():
        if not Path(plugin["doc"]["filename"]).resolve().is_relative_to(installed):
            sys.exit("Plugin loaded outside the isolated installation")
    print(f"Verified {len(names)} {kind} from the installed collection")
PY
