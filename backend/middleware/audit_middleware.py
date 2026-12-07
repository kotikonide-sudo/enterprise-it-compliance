"""
Captures client IP / user agent into a context var for audit_service, and records
rejected mutating requests (401/403/429). Successful changes are audited in detail by
the services themselves, so they aren't duplicated here.
"""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from database import SessionLocal
from security import decode_token
from services.audit_service import log_action, request_context
from middleware.rate_limiter import _client_ip

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
AUDITED_FAILURES = {401, 403, 429}


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        token = request_context.set({"ip": _client_ip(request), "user_agent": request.headers.get("user-agent")})
        try:
            response = await call_next(request)
            if (request.method in MUTATING and response.status_code in AUDITED_FAILURES
                    and request.url.path.startswith("/api/") and not request.url.path.startswith("/api/auth/login")):
                self._record_denied(request, response.status_code)
            return response
        finally:
            request_context.reset(token)

    @staticmethod
    def _record_denied(request: Request, status_code: int) -> None:
        user_id = None
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            payload = decode_token(auth[7:]) or {}
            if payload.get("type") == "access":
                user_id = payload.get("sub")
        db = SessionLocal()
        try:
            log_action(db, "http.denied", None, "http", None, result="failure",
                       username=f"user:{user_id}" if user_id else None,
                       details=f"{request.method} {request.url.path} -> {status_code}")
        except Exception:
            pass
        finally:
            db.close()
