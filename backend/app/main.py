import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__
from app.core.config import Settings, get_settings
from app.core.logging import setup_logging
from app.core.middleware import SecurityHeadersMiddleware
from app.core.security import require_auth
from app.db.migrate import migrate
from app.modules import load_modules
from app.modules.system import registry as settings_registry
from app.modules.tasks.runner import runner
from app.services import cache, events

log = logging.getLogger("app")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings)
    modules = load_modules(settings.disabled_modules)

    for m in modules:
        settings_registry.register(m.settings)
        for name, spec in m.jobs.items():
            if name not in runner.jobs:
                runner.register(name, spec)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.db_auto_migrate:
            migrate()
        cache.configure(settings.redis_url)
        await events.configure(settings.redis_url).start()
        for m in modules:
            if m.on_startup:
                await m.on_startup()
        if not settings.auth_enabled:
            log.warning("API auth is DISABLED (XENMETA_API_TOKEN empty) — local use only")
        log.info("XenMetaTool %s started (env=%s, modules=%s)", __version__, settings.env, [m.name for m in modules])
        yield
        for m in reversed(modules):
            if m.on_shutdown:
                await m.on_shutdown()
        await events.get_bus().stop()

    app = FastAPI(
        title="XenMetaTool",
        version=__version__,
        lifespan=lifespan,
        # API docs are a recon gift; only expose them off-production
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.state.modules = [m.name for m in modules]

    # outermost first: host check → CORS → security headers
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    for m in modules:
        if m.public_router:
            app.include_router(m.public_router, prefix="/api")
        if m.router:
            app.include_router(m.router, prefix="/api", dependencies=[Depends(require_auth)])
    return app


app = create_app()


def run() -> None:
    s = get_settings()
    uvicorn.run(app, host=s.host, port=s.port, log_config=None)


if __name__ == "__main__":
    run()
