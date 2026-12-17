"""Validate a stable tag and produce one reproducible Galaxy tarball."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

import yaml

from scope import check_scope, stage


def check(condition, message):
    if not condition:
        raise ValueError(message)


def identity(info, tag):
    check((info["namespace"], info["name"]) == ("ablestack", "mold"), "Unexpected collection")
    version = str(info["version"])
    check(re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version), "Expected stable X.Y.Z")
    check(tag == "v" + version, "Tag must equal v + galaxy.yml version")
    return "ablestack-mold-" + version + ".tar.gz"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalize(source, target):
    # Ansible adds wall-clock mtimes and walks directories in filesystem order.
    # Sort the index and update its checksum before normalizing tar/gzip metadata.
    with tarfile.open(source, "r:gz") as src, target.open("wb") as stream:
        files = json.load(src.extractfile("FILES.json"))
        files["files"].sort(key=lambda entry: entry["name"])
        index = json.dumps(files, sort_keys=True).encode()
        manifest = json.load(src.extractfile("MANIFEST.json"))
        manifest["file_manifest_file"]["chksum_sha256"] = digest(index)
        replacements = {"FILES.json": index, "MANIFEST.json": json.dumps(manifest, sort_keys=True).encode()}
        with gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as compressed, tarfile.open(fileobj=compressed, mode="w") as dst:
            for old in sorted(src.getmembers(), key=lambda member: member.name):
                check(old.isfile() or old.isdir(), "Unsupported archive member")
                member = tarfile.TarInfo(old.name)
                member.mode = old.mode
                member.type = old.type
                data = replacements[old.name] if old.name in replacements else src.extractfile(old).read() if old.isfile() else b""
                member.size = len(data)
                dst.addfile(member, io.BytesIO(data))


def verify(path, tag, expected):
    check(digest(path.read_bytes()) == expected, "Archive SHA-256 mismatch")
    with tarfile.open(path, "r:gz") as archive:
        manifest = json.load(archive.extractfile("MANIFEST.json"))
        check(path.name == identity(manifest["collection_info"], tag), "Unexpected filename")
        index = archive.extractfile("FILES.json").read()
        check(digest(index) == manifest["file_manifest_file"]["chksum_sha256"], "FILES.json checksum mismatch")
        for item in json.loads(index)["files"]:
            if item["ftype"] == "file":
                check(digest(archive.extractfile(item["name"]).read()) == item["chksum_sha256"], "Invalid member checksum")


def build(tag, out):
    info = yaml.safe_load(Path("galaxy.yml").read_text())
    tag = tag or "v" + str(info["version"])
    filename = identity(info, tag)
    out.mkdir(parents=True, exist_ok=True)
    path = out / filename
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "source"
        source.mkdir()
        stage(info, source)
        subprocess.run(["ansible-galaxy", "collection", "build", str(source), "--output-path", tmp], check=True)
        normalize(Path(tmp) / filename, path)
    check_scope(path, info["version"])
    sha = digest(path.read_bytes())
    verify(path, tag, sha)
    (out / "SHA256SUMS").write_text(f"{sha}  {filename}\n")
    print(tag, filename, sha)
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            print(f"tag={tag}\nfilename={filename}\nsha256={sha}", file=output)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    build(args.tag, args.out.resolve())
