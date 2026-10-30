"""Permission registry.

Permissions are declared in code by modules (`Module.permissions`), so they're versioned with the
features that check them. Roles (stored in the DB, editable in the UI) are sets of permission codes.

Codes are `<module>.<action>`. Grants may use wildcards: `*` (everything) or `accounts.*`.
"""

from collections.abc import Iterable

PERMISSIONS: dict[str, str] = {}
# realtime topic prefix → permission required to receive it (see /api/events)
EVENT_PERMISSIONS: dict[str, str] = {}


def register(perms: dict[str, str], events: dict[str, str] | None = None) -> None:
    for code, description in perms.items():
        if "." not in code or code.endswith(".*"):
            raise ValueError(f"Invalid permission code {code!r}: use '<module>.<action>'")
        PERMISSIONS.setdefault(code, description)
    for prefix, perm in (events or {}).items():
        EVENT_PERMISSIONS.setdefault(prefix, perm)


def is_valid_grant(grant: str) -> bool:
    return (
        grant == "*"
        or grant in PERMISSIONS
        or (grant.endswith(".*") and any(p.startswith(grant[:-1]) for p in PERMISSIONS))
    )


def grants(granted: Iterable[str], perm: str) -> bool:
    """Does any grant in `granted` cover `perm`?"""
    for g in granted:
        if g == "*" or g == perm or (g.endswith(".*") and perm.startswith(g[:-1])):
            return True
    return False


def covers(granted: Iterable[str], grant: str) -> bool:
    """Can a holder of `granted` hand out `grant`? (no privilege escalation)"""
    granted = set(granted)
    if "*" in granted:
        return True
    if grant == "*":
        return False
    if grant.endswith(".*"):
        prefix = grant[:-1]
        return grant in granted or all(grants(granted, p) for p in PERMISSIONS if p.startswith(prefix))
    return grants(granted, grant)


def event_permission(topic: str) -> str | None:
    for prefix, perm in EVENT_PERMISSIONS.items():
        if topic.startswith(prefix):
            return perm
    return None
