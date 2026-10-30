"""Background jobs of the accounts module."""

from collections import Counter

from pydantic import BaseModel, Field

from app.db import session_scope
from app.modules.accounts import service
from app.modules.accounts.models import Account
from app.modules.accounts.platforms import PLATFORMS, PlatformError
from app.modules.tasks.runner import JobContext, JobSpec


def account_lock(account_id: str) -> str:
    return f"account:{account_id}"


class ActionParams(BaseModel):
    platform: str
    action: str
    ids: list[str] = Field(max_length=10_000)


async def run_action(ctx: JobContext) -> None:
    """A platform action on many accounts, one at a time. Accounts that succeeded are in the checkpoint, so a retry
    or a restart only does the rest."""
    p: ActionParams = ctx.params
    if p.platform not in PLATFORMS:
        raise PlatformError(f"Platform {p.platform} is no longer installed")

    done = set(ctx.state.get("done", []))
    failures: list[PlatformError] = []
    for i, account_id in enumerate(p.ids, start=1):
        if account_id not in done:
            with session_scope() as s:
                a = s.get(Account, account_id)
                if a is None:
                    ctx.log(f"Skipped {account_id}: account deleted")
                else:
                    email = a.email
                    try:
                        result = await service.run_action(s, a, p.action)
                    except PlatformError as e:
                        ctx.log(f"ERROR: {email}: {e}")
                        failures.append(e)
                        ctx.progress(i * 100 // len(p.ids))
                        continue
                    ctx.log(f"{email}: {result.message or 'OK'}")
            done.add(account_id)
            ctx.state["done"] = sorted(done)
            ctx.save_state()
        ctx.progress(i * 100 // len(p.ids))

    if failures:
        category = Counter(e.category for e in failures).most_common(1)[0][0]
        raise PlatformError(
            f"{len(failures)}/{len(p.ids)} accounts failed", category, any(e.transient for e in failures)
        )


JOBS = {
    service.ACTION_JOB: JobSpec(
        run=run_action,
        params=ActionParams,
        resumable=True,
        max_attempts=3,
        public=False,  # started through /accounts/actions, which checks accounts.write
        locks=lambda p: [account_lock(i) for i in p.ids],
        group=lambda p: f"platform:{p.platform}",
    )
}
