#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
base=${MOLD_TEST_VENVS:?Set MOLD_TEST_VENVS to the parent directory of ci3.12, ci3.13 and ci3.14}
for version in 3.12 3.13 3.14; do
  "$base/ci$version/bin/python" -c '
import sys
from importlib.metadata import version
py = sys.argv[1]
core = {"3.12":"2.19", "3.13":"2.20", "3.14":"2.21"}[py]
if "%s.%s" % sys.version_info[:2] != py or not version("ansible-core").startswith(core + ".") or version("cs") != "5.2.0":
    sys.exit("Unexpected Python, ansible-core or cs version for " + py)
' "$version"
done
for version in 3.12 3.13 3.14; do
  "$base/ci$version/bin/python" tests/mold/run.py "$@"
done
