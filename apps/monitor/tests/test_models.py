from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from apps.monitor.models import DailyHealthStat, Environment, HealthCheckLog, Service, Team


@pytest.mark.django_db
def test_default_environments_seeded():
    names = set(Environment.objects.values_list("name", flat=True))
    assert {"dev", "test", "prod"}.issubset(names)


@pytest.mark.django_db
def test_service_auto_generates_encrypted_token_and_rotates():
    env = Environment.objects.get(name="prod")
    team = Team.objects.create(name="平台基础组", owner="张三", contact_email="platform@example.com")

    service = Service.objects.create(
        name="user-service",
        environment=env,
        team=team,
        base_url="http://10.0.1.10:8080/",
        health_check_path="/healthz",
    )

    assert service.encrypted_token
    assert service.token_updated_at is not None
    plain_before = service.get_plain_token()
    assert len(plain_before) >= 32
    assert plain_before != service.encrypted_token
    assert service.health_check_url == "http://10.0.1.10:8080/healthz"

    old_encrypted = service.encrypted_token
    new_plain = service.rotate_token(save=True)
    service.refresh_from_db()

    assert new_plain != plain_before
    assert service.encrypted_token != old_encrypted
    assert service.get_plain_token() == new_plain


@pytest.mark.django_db
def test_service_unique_per_environment_and_protect_on_delete():
    env_dev = Environment.objects.get(name="dev")
    env_prod = Environment.objects.get(name="prod")
    team = Team.objects.create(name="交易研发组", owner="李四")

    Service.objects.create(
        name="order-api",
        environment=env_dev,
        team=team,
        base_url="http://10.0.2.1:8000",
    )
    # 同名服务在不同环境允许创建
    Service.objects.create(
        name="order-api",
        environment=env_prod,
        team=team,
        base_url="http://10.0.3.1:8000",
    )

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Service.objects.create(
                name="order-api",
                environment=env_dev,
                team=team,
                base_url="http://10.0.2.2:8000",
            )

    with pytest.raises(ProtectedError):
        team.delete()


@pytest.mark.django_db
def test_health_check_log_and_daily_stat_constraints():
    env = Environment.objects.get(name="test")
    team = Team.objects.create(name="支付组", owner="王五")
    service = Service.objects.create(
        name="pay-gateway",
        environment=env,
        team=team,
        base_url="http://10.0.4.1:9000",
    )

    log = HealthCheckLog.objects.create(
        service=service,
        status_code=200,
        is_healthy=True,
        response_time_ms=23.5,
        triggered_by=HealthCheckLog.TriggerSource.MANUAL,
    )
    assert log.service == service

    now = timezone.now()
    DailyHealthStat.objects.create(
        stat_date=date(2026, 12, 17),
        environment=env,
        team=team,
        service=service,
        window_start=now - timedelta(hours=24),
        window_end=now,
        total_checks=10,
        success_checks=9,
        health_rate=Decimal("0.9000"),
    )

    with pytest.raises(IntegrityError):
        DailyHealthStat.objects.create(
            stat_date=date(2026, 12, 17),
            environment=env,
            team=team,
            service=service,
            window_start=now - timedelta(hours=24),
            window_end=now,
            total_checks=5,
            success_checks=5,
            health_rate=Decimal("1.0000"),
        )
