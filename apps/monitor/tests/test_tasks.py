from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from django.conf import settings
from django.utils import timezone

from apps.monitor.models import DailyHealthStat, Environment, HealthCheckLog, Service, Team
from apps.monitor.tasks import aggregate_daily_health_stats, rotate_service_tokens


def test_celery_beat_schedule_contains_required_periodic_tasks():
    schedule = settings.CELERY_BEAT_SCHEDULE
    assert "rotate-service-tokens-every-8-hours" in schedule
    assert "aggregate-daily-health-stats-at-midnight" in schedule

    rotate_sched = schedule["rotate-service-tokens-every-8-hours"]["schedule"]
    daily_sched = schedule["aggregate-daily-health-stats-at-midnight"]["schedule"]
    assert rotate_sched._orig_hour == "*/8"
    assert rotate_sched._orig_minute == 0
    assert daily_sched._orig_hour == 0
    assert daily_sched._orig_minute == 0


@pytest.mark.django_db
def test_rotate_service_tokens_rotates_active_only():
    env = Environment.objects.get(name="prod")
    team = Team.objects.create(name="安全组", owner="吴十")
    active_svc = Service.objects.create(
        name="gateway-active",
        environment=env,
        team=team,
        base_url="http://10.5.0.1:8080",
        is_active=True,
    )
    inactive_svc = Service.objects.create(
        name="gateway-inactive",
        environment=env,
        team=team,
        base_url="http://10.5.0.2:8080",
        is_active=False,
    )

    old_active_enc = active_svc.encrypted_token
    old_active_plain = active_svc.get_plain_token()
    old_inactive_enc = inactive_svc.encrypted_token

    rotated_count = rotate_service_tokens()
    assert rotated_count == 1

    active_svc.refresh_from_db()
    inactive_svc.refresh_from_db()
    assert active_svc.encrypted_token != old_active_enc
    assert active_svc.get_plain_token() != old_active_plain
    assert inactive_svc.encrypted_token == old_inactive_enc


@pytest.mark.django_db
def test_aggregate_daily_health_stats_window_zero_checks_and_idempotency():
    env_prod = Environment.objects.get(name="prod")
    env_dev = Environment.objects.get(name="dev")
    team_a = Team.objects.create(name="核心交易组", owner="甲")
    team_b = Team.objects.create(name="数据平台组", owner="乙")

    svc_1 = Service.objects.create(name="svc-1", environment=env_prod, team=team_a, base_url="http://10.6.0.1:8000")
    svc_2 = Service.objects.create(name="svc-2", environment=env_dev, team=team_b, base_url="http://10.6.0.2:8000")

    tz = timezone.get_current_timezone()
    midnight = timezone.make_aware(datetime(2026, 12, 18, 0, 0, 0), tz)

    # 窗口内（2026-12-17 00:00 ~ 2026-12-18 00:00）：3次成功 + 1次失败 => 健康率 0.7500
    for idx, healthy in enumerate([True, True, True, False]):
        HealthCheckLog.objects.create(
            service=svc_1,
            status_code=200 if healthy else 500,
            is_healthy=healthy,
            response_time_ms=15.0,
            checked_at=midnight - timedelta(hours=idx + 1),
        )

    # 窗口外（超过 24 小时前 & 刚好等于 midnight）：不应计入
    HealthCheckLog.objects.create(
        service=svc_1,
        status_code=500,
        is_healthy=False,
        response_time_ms=10.0,
        checked_at=midnight - timedelta(hours=25),
    )
    HealthCheckLog.objects.create(
        service=svc_1,
        status_code=500,
        is_healthy=False,
        response_time_ms=10.0,
        checked_at=midnight,
    )

    # svc_2 近 24 小时 0 次巡检 => total=0, success=0, health_rate=0.0000
    written_first = aggregate_daily_health_stats(target_time_iso=midnight.isoformat())
    assert written_first == 2

    stat_1 = DailyHealthStat.objects.get(stat_date=date(2026, 12, 17), service=svc_1)
    assert stat_1.environment == env_prod
    assert stat_1.team == team_a
    assert stat_1.total_checks == 4
    assert stat_1.success_checks == 3
    assert stat_1.health_rate == Decimal("0.7500")

    stat_2 = DailyHealthStat.objects.get(stat_date=date(2026, 12, 17), service=svc_2)
    assert stat_2.total_checks == 0
    assert stat_2.success_checks == 0
    assert stat_2.health_rate == Decimal("0.0000")

    # 幂等重跑不应产生重复记录
    written_second = aggregate_daily_health_stats(target_time_iso=midnight.isoformat())
    assert written_second == 2
    assert DailyHealthStat.objects.filter(stat_date=date(2026, 12, 17)).count() == 2
