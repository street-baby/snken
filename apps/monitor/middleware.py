import logging
import time

from django.conf import settings

from apps.monitor.models import RequestLatencyLog

logger = logging.getLogger(__name__)


class RequestTimingMiddleware:
    """统计每个 HTTP 请求的耗时，注入响应头、输出日志并按配置持久化入库。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.perf_counter()
        response = self.get_response(request)
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)

        response["X-Request-Duration-Ms"] = f"{duration_ms:.2f}"
        logger.info(
            "HTTP %s %s -> %s (%.2fms)",
            request.method,
            request.path,
            response.status_code,
            duration_ms,
        )

        if getattr(settings, "REQUEST_LATENCY_LOG_TO_DB", True):
            try:
                RequestLatencyLog.objects.create(
                    method=request.method,
                    path=request.path[:255],
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                )
            except Exception:
                logger.exception("Failed to persist RequestLatencyLog for %s", request.path)

        return response
