"""`{{ path }}` placeholders in node parameters. No code is evaluated: a path only looks values up.

Roots: `trigger` (the run's input), `nodes.<id>` (a node's output), `item` / `index` (inside a loop), `now`.
Steps are `.key` or `[0]`: `{{ nodes.http_1.body.items[0].id }}`.

A string that is only one placeholder keeps the value's type (a list stays a list); placeholders inside text are
rendered as text, with dicts and lists as JSON. A missing path renders as empty / None.
"""

import json
import re
from typing import Any

PLACEHOLDER = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
STEP = re.compile(r"\.?([A-Za-z_$][\w$-]*)|\[(-?\d+)\]")
MISSING = object()


def lookup(scope: dict, path: str) -> Any:
    pos, value = 0, scope
    path = path.strip()
    while pos < len(path):
        m = STEP.match(path, pos)
        if not m or m.end() == pos:
            return None  # not a path: render nothing rather than guess
        key, index = m.group(1), m.group(2)
        pos = m.end()
        if key is not None:
            if isinstance(value, dict) and key in value:
                value = value[key]
            elif isinstance(value, list) and key == "length":
                value = len(value)
            else:
                return None
        else:
            i = int(index)
            if not isinstance(value, list) or not -len(value) <= i < len(value):
                return None
            value = value[i]
    return value


def to_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict | list):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def render(value: Any, scope: dict) -> Any:
    """Fill placeholders in a string, or in every string inside a dict / list."""
    if isinstance(value, str):
        whole = PLACEHOLDER.fullmatch(value.strip())
        if whole:
            return lookup(scope, whole.group(1))
        return PLACEHOLDER.sub(lambda m: to_text(lookup(scope, m.group(1))), value)
    if isinstance(value, dict):
        return {k: render(v, scope) for k, v in value.items()}
    if isinstance(value, list):
        return [render(v, scope) for v in value]
    return value
