import logging

logger = logging.getLogger("django")


class CheckTenantMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not hasattr(request, "tenant"):
            raise AttributeError("Tenant not found")
        return self.get_response(request)


class IpLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Get the client's IP address
        # Log the IP address using Python's logging module or any other logging system
        # We can also include additional information in the log if we want to
        client_ip = request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get(
            "REMOTE_ADDR"
        )
        logger.info("IP:%s for %s", client_ip, request.path)

        response = self.get_response(request)
        return response


def schema_middleware(get_response):
    """Middleware add requested_schema and their permitted_schema in request header"""

    def middleware(request):
        # NOTE: https://stackoverflow.com/questions/26240832/django-and-middleware-which-uses-request-user-is-always-anonymous
        # BECAUSE OF ABOVE ISSUE BEING THE USER IS ALWAYS "ANONYMOUS, BELOW LOGIC CANNOT PROCEED."
        # HENCE, NOW, WE USE "request.user.schema" inside API_VIEW
        request.requested_schema = request.headers.get("customer", "").lower() or None
        response = get_response(request)
        return response

    return middleware


import json
import time
from django.utils.deprecation import MiddlewareMixin


class StructuredLoggingMiddleware(MiddlewareMixin):
    def process_request(self, request):
        request._start_time = time.time()

    def process_response(self, request, response):
        if hasattr(request, "_start_time"):
            duration = time.time() - request._start_time

            # Create structured log entry matching the demo format
            log_entry = {
                "tstamp": time.strftime("%m-%d %H:%M:%S.%f")[
                    :-3
                ],  # Match the ts format
                "method": request.method,
                "level": "info" if response.status_code < 400 else "error",
                "domain": request.get_host(),  # This gives you the domain column
                "ipv4": request.META.get("REMOTE_ADDR", "unknown"),
                "path": request.path,
                "status_code": response.status_code,
                "duration_ms": round(duration * 1000, 1),
                "user_agent": request.META.get("HTTP_USER_AGENT", "")[:50],
                "message": f"{request.method} {request.path} {response.status_code}",
            }

            # Output pure JSON to stdout (this bypasses Django's logging formatters)
            print(json.dumps(log_entry), flush=True)

        return response
