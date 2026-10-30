from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Domain error with an HTTP status and a stable machine-readable `code` for the UI."""

    def __init__(self, status: int, detail: str, code: str = "") -> None:
        super().__init__(detail)
        self.status, self.detail, self.code = status, detail, code


async def app_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)  # noqa: S101
    return JSONResponse({"detail": exc.detail, "code": exc.code}, status_code=exc.status)
