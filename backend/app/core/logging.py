import logging

from app.core.config import Settings


def setup_logging(settings: Settings) -> None:
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        force=True,
    )
    # uvicorn's access log prints full URLs; keep it quiet outside DEBUG
    logging.getLogger("uvicorn.access").setLevel(logging.DEBUG if settings.log_level == "DEBUG" else logging.WARNING)
