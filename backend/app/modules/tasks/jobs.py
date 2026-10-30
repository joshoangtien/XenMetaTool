"""Built-in jobs. Feature modules register their own through `Module.jobs`."""

import asyncio

from pydantic import BaseModel, Field

from app.modules.tasks.runner import JobContext, JobSpec


class DemoParams(BaseModel):
    steps: int = Field(default=10, ge=1, le=100)
    delay: float = Field(default=0.5, ge=0, le=5)


async def demo(ctx: JobContext) -> None:
    p: DemoParams = ctx.params
    for i in range(1, p.steps + 1):
        ctx.log(f"step {i}/{p.steps}")
        ctx.progress(i * 100 // p.steps)
        await asyncio.sleep(p.delay)
    ctx.log("Completed")


JOBS = {"demo": JobSpec(run=demo, params=DemoParams, resumable=True)}
