"""统一错误响应：{ "error": { "code": "...", "message": "..." } }。

前端 ui/src/api.ts 和 MCP 都按这个结构取 message，不能改。
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message

    @classmethod
    def unauthorized(cls) -> "ApiError":
        return cls(401, "UNAUTHORIZED", "请先登录")

    @classmethod
    def not_found(cls) -> "ApiError":
        return cls(404, "NOT_FOUND", "数据不存在")

    @classmethod
    def bad_request(cls, message: str) -> "ApiError":
        return cls(400, "BAD_REQUEST", message)

    @classmethod
    def conflict(cls, message: str) -> "ApiError":
        return cls(409, "CONFLICT", message)


def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def _format_validation_error(error: RequestValidationError) -> str:
    parts: list[str] = []
    for item in error.errors():
        location = ".".join(
            str(part) for part in item.get("loc", ()) if part not in ("body", "query")
        )
        message = item.get("msg", "格式不正确")
        parts.append(f"{location}：{message}" if location else message)
    return "字段校验失败：" + "；".join(parts)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, error: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=error.status_code, content=error_body(error.code, error.message)
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _: Request, error: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content=error_body("BAD_REQUEST", _format_validation_error(error)),
        )
