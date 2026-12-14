import time
from typing import Callable

from fastapi import status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config.settings import settings
from app.core.security import decode_token, InvalidTokenError
from app.services.cache_service import cache_store
from app.services.metrics_service import metrics_registry


class EnterpriseAuthContextMiddleware(BaseHTTPMiddleware):
    """
    Enterprise authentication, token revocation, metrics, and security-header middleware.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start_time = time.perf_counter()
        metrics_registry.enter_request()
        try:
            # Always allow CORS preflight requests
            if request.method == "OPTIONS":
                response = await call_next(request)
                self._finalize_response(request, response, start_time)
                return response

            # Public endpoints that do not require authentication
            public_paths = {
                f"{settings.API_V1_PREFIX}/auth/login",
                f"{settings.API_V1_PREFIX}/auth/register",
                f"{settings.API_V1_PREFIX}/auth/refresh",
                f"{settings.API_V1_PREFIX}/auth/forgot-password",
                f"{settings.API_V1_PREFIX}/auth/reset-password",
                "/health",
            }
            if not settings.is_production:
                public_paths.update({
                    f"{settings.API_V1_PREFIX}/openapi.json",
                    "/openapi.json",
                    "/docs",
                    "/docs/",
                    "/redoc",
                    "/redoc/",
                    "/test-cors",
                    "/metrics",
                })

            path = request.url.path

            # Allow public auth/health endpoints (and Swagger/metrics in non-production)
            is_public_docs = (not settings.is_production) and (
                path.startswith("/docs")
                or path.startswith("/redoc")
                or path.startswith(f"{settings.API_V1_PREFIX}/openapi.json")
            )
            if path in public_paths or is_public_docs:
                response = await call_next(request)
                self._finalize_response(request, response, start_time)
                return response

            auth_header = request.headers.get("Authorization")

            if not auth_header or not auth_header.startswith("Bearer "):
                resp = JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={
                        "success": False,
                        "message": "Authorization credentials missing or malformed.",
                        "data": None,
                        "errors": {
                            "auth": "Bearer token protocol required inside request header context."
                        },
                    },
                )
                self._finalize_response(request, resp, start_time)
                return resp

            token = auth_header.split(" ", 1)[1]

            try:
                payload = decode_token(token)
                if payload.get("type") != "access":
                    raise InvalidTokenError("Invalid token type for API access.")
                if await cache_store.is_token_revoked(payload.get("jti")):
                    raise InvalidTokenError("Token has been revoked.")

                request.state.user_email = payload.get("sub")
                request.state.token_claims = payload

            except InvalidTokenError:
                resp = JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={
                        "success": False,
                        "message": "Access denied. Authentication token has expired, been revoked, or is invalid.",
                        "data": None,
                        "errors": {
                            "auth": "Signature or revocation validation check failed."
                        },
                    },
                )
                self._finalize_response(request, resp, start_time)
                return resp

            response = await call_next(request)
            self._finalize_response(request, response, start_time)
            return response
        finally:
            metrics_registry.leave_request()

    def _finalize_response(
        self,
        request: Request,
        response: Response,
        start_time: float,
    ) -> None:
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        metrics_registry.record(request.method, request.url.path, response.status_code, duration_ms)
        self._apply_telemetry_headers(response, duration_ms)

    def _apply_telemetry_headers(
        self,
        response: Response,
        duration_ms: float,
    ) -> None:
        response.headers["X-Process-Runtime-Ms"] = f"{duration_ms:.2f}"
        response.headers["X-Enterprise-Architecture"] = "BusinessOS-AI"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"