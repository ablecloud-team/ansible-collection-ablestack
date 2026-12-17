"""Build the distribution from an explicit versioned manifest, outside the checkout."""

from pathlib import Path
import shutil
import tarfile

import yaml


def paths(version):
    directory = Path("releases") / version
    scope = yaml.safe_load((directory / "scope.yml").read_text())
    modules = scope["modules"]
    if not modules or len(set(modules)) != len(modules) or not all(name.isidentifier() for name in modules):
        raise ValueError("Invalid release module set")
    files = {
        "COPYING",
        "requirements.txt",
        "plugins/modules/__init__.py",
        "plugins/doc_fragments/__init__.py",
        "plugins/doc_fragments/cloudstack.py",
        "plugins/doc_fragments/cloudstack_environment.py",
        "plugins/module_utils/cloudstack.py",
        "plugins/module_utils/cloudstack_api.py",
        "plugins/inventory/__init__.py",
        "plugins/inventory/instance.py",
    }
    files.update(f"plugins/modules/{name}.py" for name in modules)
    for extra in scope["extras"]:
        if not extra.startswith("examples/") or ".." in Path(extra).parts or not extra.endswith(".yml"):
            raise ValueError("Unexpected release path")
        files.add(extra)
    return directory, files, modules


def stage(info, destination):
    directory, files, modules = paths(info["version"])
    for name in sorted(files):
        source = Path(name)
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Missing or invalid release file: {name}")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for name in ("README.md", "README.ko.md", "CHANGELOG.rst"):
        shutil.copyfile(directory / name, destination / name)
    (destination / "galaxy.yml").write_text(yaml.safe_dump(info, allow_unicode=True))
    (destination / "meta").mkdir()
    metadata = {"requires_ansible": ">=2.19.0", "action_groups": {"mold": sorted(modules)}}
    (destination / "meta/runtime.yml").write_text(yaml.safe_dump(metadata))


def check_scope(archive, version):
    files, modules = paths(version)[1:]
    expected = files | {"MANIFEST.json", "FILES.json", "README.md", "README.ko.md", "CHANGELOG.rst", "meta/runtime.yml"}
    with tarfile.open(archive, "r:gz") as bundle:
        members = bundle.getmembers()
        if any(not (m.isfile() or m.isdir()) for m in members):
            raise ValueError("Unexpected release member type")
        entries = [m.name for m in members if m.isfile()]
        if set(entries) != expected or len(entries) != len(expected):
            raise ValueError(f"Unexpected release contents: {sorted(set(entries) ^ expected)}")
        metadata = yaml.safe_load(bundle.extractfile("meta/runtime.yml"))
        if metadata["action_groups"]["mold"] != sorted(modules) or "plugin_routing" in metadata:
            raise ValueError("Runtime metadata does not match release scope")
