from slowapi import Limiter
from slowapi.util import get_remote_address
from config import settings


def _client_ip(request) -> str:
    # Behind nginx the real client is in X-Forwarded-For (first hop). Without a proxy the header is client-controlled.
    if settings.TRUST_PROXY_HEADERS:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    return get_remote_address(request)


limiter = Limiter(
    key_func=_client_ip,
    default_limits=["300/minute"],
    enabled=settings.ENVIRONMENT != "test",
)

LOGIN_LIMIT = "10/minute"
AGENT_REGISTER_LIMIT = "30/minute"
