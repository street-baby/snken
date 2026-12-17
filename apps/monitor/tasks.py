from datetime import datetime
import logging

from celery import shared_task
from django.utils import timezone

from apps.monitor.models import Service
from apps.monitor.services import compute_daily_health_stats

logger = logging.getLogger(__name__)


@shared_task(name="apps.monitor.tasks.rotate_service_tokens")
def rotate_service_tokens() -> int:
    """每 8 小时定时任务：为所有活跃服务随机重置巡检调用 Token 并加密记录。"""
    active_services = list(Service.objects.filter(is_active=True))
    if not active_services:
        logger.info("No active services found for token rotation.")
        return 0

    now = timezone.now()
    for service in active_services:
        service.rotate_token(save=False)
        service.updated_at = now

    Service.objects.bulk_update(
        active_services,
        ["encrypted_token", "token_updated_at", "updated_at"],
    )
    logger.info("Rotated inspection tokens for %d active services.", len(active_services))
    return len(active_services)


@shared_task(name="apps.monitor.tasks.aggregate_daily_health_stats")
def aggregate_daily_health_stats(target_time_iso: str | None = None) -> int:
    """每日 00:00 定时任务：按环境和团队维度统计每个服务近 24 小时的健康率并写入数据库。"""
    target_time = datetime.fromisoformat(target_time_iso) if target_time_iso else None
    written_count = compute_daily_health_stats(target_time=target_time)
    logger.info("Aggregated daily health stats for %d services.", written_count)
    return written_count
