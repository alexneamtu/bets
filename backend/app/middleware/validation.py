from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp
import re

class ValidationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Sanitize path parameters if they exist in scope
        path_params = request.path_params
        if "match_id" in path_params:
            try:
                match_id = int(path_params["match_id"])
                if match_id < 1:
                    return JSONResponse(
                        status_code=422,
                        content={"detail": "Invalid match ID: must be positive"}
                    )
            except (ValueError, TypeError):
                return JSONResponse(
                    status_code=422,
                    content={"detail": "Invalid match ID: must be an integer"}
                )

        response = await call_next(request)
        return response