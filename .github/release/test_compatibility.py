"""Negative controls for compatibility and release boundaries."""

from copy import deepcopy

import pytest

import compatibility


def contract():
    return {
        "instance": {
            "doc": {
                "options": {
                    "state": {"type": "str", "choices": ["started", "stopped"], "default": "present", "aliases": ["power"]},
                    "credentials": {"type": "dict", "suboptions": {"endpoint": {"type": "str", "env": [{"name": "MOLD_ENDPOINT"}]}}},
                }
            },
            "return": {"volumes": {"type": "list", "elements": "dict", "contains": {"id": {"type": "str"}}}},
        }
    }


@pytest.mark.parametrize("change", ["type", "choices", "default", "aliases", "required", "nested_env", "nested_return", "required_option", "scope"])
def test_incompatible_change(change):
    old = contract()
    new = deepcopy(old)
    args = new["instance"]["doc"]["options"]
    if change == "scope":
        new.clear()
    elif change == "nested_return":
        del new["instance"]["return"]["volumes"]["contains"]["id"]
    elif change == "nested_env":
        args["credentials"]["suboptions"]["endpoint"]["env"] = []
    elif change == "required_option":
        args["extra"] = {"required": True}
    else:
        args["state"][change] = {"type": "int", "choices": ["started"], "default": "absent", "aliases": [], "required": True}[change]
    with pytest.raises(ValueError):
        compatibility.compare(old, new)


def test_compatible_additions():
    old = contract()
    new = deepcopy(old)
    args = new["instance"]["doc"]["options"]
    args["state"]["choices"].append("restarted")
    args["state"]["aliases"].append("power_state")
    args["optional"] = {"type": "str", "required": False}
    new["instance"]["return"]["volumes"]["contains"]["size"] = {"type": "int"}
    compatibility.compare(old, new)
