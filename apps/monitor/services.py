from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import logging
import time

from django.db.models import Count, Q
from django.utils import timezone
import requests

from apps.monitor.models import DailyHealthStat, HealthCheckLog, Service

logger = logging.getLogger(__name__)


def perform_health_check(
    service: Service,
    triggered_by: str = HealthCheckLog.TriggerSource.MANUAL,
) -> HealthCheckLog:
    """对指定内网服务发起主动 HTTP 健康检查并记录结果。"""
    plain_token = service.get_plain_token()
    headers = {"X-Inspection-Token": plain_token}

    start = time.perf_counter()
    status_code: int | None = None
    is_healthy = False
    error_message = ""

    try:
        response = requests.get(
            service.health_check_url,
            headers=headers,
            timeout=service.timeout_seconds,
        )
        status_code = response.status_code
        is_healthy = status_code == service.expected_status_code
        if not is_healthy:
            error_message = (
                f"Expected HTTP {service.expected_status_code}, got {status_code}."
            )
    except requests.RequestException as exc:
        error_message = str(exc)
        logger.warning(
            "Health check failed for service=%s url=%s error=%s",
            service.name,
            service.health_check_url,
            error_message,
        )

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return HealthCheckLog.objects.create(
        service=service,
        status_code=status_code,
        is_healthy=is_healthy,
        response_time_ms=elapsed_ms,
        error_message=error_message,
        triggered_by=triggered_by,
    )


def compute_daily_health_stats(target_time: datetime | None = None) -> int:
    """
    统计 [target_time - 24h, target_time) 窗口内每个服务在环境 × 团队维度下的健康率，
    并幂等写入 DailyHealthStat 表。返回写入/更新的记录条数。
    """
    window_end = target_time or timezone.now()
    if timezone.is_naive(window_end):
        window_end = timezone.make_aware(window_end, timezone.get_current_timezone())

    window_start = window_end - timedelta(hours=24)
    stat_date = timezone.localtime(window_start).date()

    # 单次聚合查询获取每个服务在 24 小时窗口内的总次数与成功次数，避免 N+1 查询
    aggregated = (
        HealthCheckLog.objects.filter(
            checked_at__gte=window_start,
            checked_at__lt=window_end,
        )
        .values("service_id")
        .annotate(
            total_checks=Count("id"),
            success_checks=Count("id", filter=Q(is_healthy=True)),
        )
    )
    stats_by_service = {row["service_id"]: row for row in aggregated}

    written_count = 0
    services = Service.objects.select_related("environment", "team").all()
    for service in services:
        counts = stats_by_service.get(service.id)
        total_checks = counts["total_checks"] if counts else 0
        success_checks = counts["success_checks"] if counts else 0
        if total_checks > 0:
            health_rate = (Decimal(success_checks) / Decimal(total_checks)).quantize(
                Decimal("0.0001"),
                rounding=ROUND_HALF_UP,
            )
        else:
            health_rate = Decimal("0.0000")

        DailyHealthStat.objects.update_or_create(
            stat_date=stat_date,
            service=service,
            defaults={
                "environment": service.environment,
                "team": service.team,
                "window_start": window_start,
                "window_end": window_end,
                "total_checks": total_checks,
                "success_checks": success_checks,
                "health_rate": health_rate,
            },
        )
        written_count += 1

    return written_count
