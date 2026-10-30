"""Subscription plans (account tiers).

Plans live in code: features are what the code checks, so they ship with it. A user's plan is upgraded by
redeeming a license key (`licenses` module). Roles answer "may this person do X?", plans answer
"does this account include X?" — both are checked independently.

    require_feature("accounts.bulk")      # dependency: 402 if the plan lacks it
    principal.limit("bulk_actions")       # numeric limit, None = unlimited
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Plan:
    id: str
    rank: int  # higher = better; used to decide whether a key is an upgrade
    features: frozenset[str] = field(default_factory=frozenset)
    limits: dict[str, int | None] = field(default_factory=dict)  # None = unlimited


FREE = "free"

PLANS: dict[str, Plan] = {
    "free": Plan("free", 0, frozenset(), {"bulk_actions": 50, "max_concurrency": 2, "mailboxes": 10}),
    "pro": Plan(
        "pro",
        10,
        frozenset({"accounts.bulk", "tasks.priority"}),
        {"bulk_actions": 1000, "max_concurrency": 8, "mailboxes": 200},
    ),
    "business": Plan(
        "business",
        20,
        frozenset({"accounts.bulk", "tasks.priority", "audit.export"}),
        {"bulk_actions": None, "max_concurrency": None, "mailboxes": None},
    ),
}


def get_plan(plan_id: str | None) -> Plan:
    return PLANS.get(plan_id or FREE, PLANS[FREE])
