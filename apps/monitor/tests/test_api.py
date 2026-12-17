from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
import requests
from django.utils import timezone
from rest_framework.test import APIClient

from apps.monitor.models import DailyHealthStat, Environment, HealthCheckLog, Service, Team


@pytest.fixture
def api_client():
    return APIClient()


@pytest.mark.django_db
def test_environment_crud(api_client):
    list_resp = api_client.get("/api/environments/")
    assert list_resp.status_code == 200
    names = {item["name"] for item in list_resp.data["results"]}
    assert {"dev", "test", "prod"}.issubset(names)

    create_resp = api_client.post(
        "/api/environments/",
        {"name": "staging", "description": "预发布环境"},
        format="json",
    )
    assert create_resp.status_code == 201
    env_id = create_resp.data["id"]

    patch_resp = api_client.patch(
        f"/api/environments/{env_id}/",
        {"description": "灰度预发布环境"},
        format="json",
    )
    assert patch_resp.status_code == 200
    assert patch_resp.data["description"] == "灰度预发布环境"

    del_resp = api_client.delete(f"/api/environments/{env_id}/")
    assert del_resp.status_code == 204


@pytest.mark.django_db
def test_team_crud_and_protected_delete(api_client):
    create_resp = api_client.post(
        "/api/teams/",
        {"name": "基础架构组", "owner": "赵六", "contact_email": "infra@example.com"},
        format="json",
    )
    assert create_resp.status_code == 201
    team_id = create_resp.data["id"]

    env = Environment.objects.get(name="prod")
    Service.objects.create(
        name="auth-service",
        environment=env,
        team_id=team_id,
        base_url="http://10.1.0.1:8000",
    )

    # 有关联服务时删除团队应返回 409 Conflict，而非 500
    del_resp = api_client.delete(f"/api/teams/{team_id}/")
    assert del_resp.status_code == 409


@pytest.mark.django_db
def test_service_crud_and_token_redaction(api_client):
    env = Environment.objects.get(name="dev")
    team = Team.objects.create(name="搜索推荐组", owner="钱七")

    create_resp = api_client.post(
        "/api/services/",
        {
            "name": "search-api",
            "environment": env.id,
            "team": team.id,
            "base_url": "http://10.2.0.5:8080",
            "health_check_path": "/health",
            "expected_status_code": 200,
        },
        format="json",
    )
    assert create_resp.status_code == 201
    assert create_resp.data["has_token"] is True
    assert create_resp.data["token_updated_at"] is not None
    assert "encrypted_token" not in create_resp.data
    assert "token" not in create_resp.data

    service_id = create_resp.data["id"]
    list_resp = api_client.get(f"/api/services/?environment={env.id}&team={team.id}")
    assert list_resp.status_code == 200
    assert list_resp.data["count"] == 1

    patch_resp = api_client.patch(
        f"/api/services/{service_id}/",
        {"expected_status_code": 204},
        format="json",
    )
    assert patch_resp.status_code == 200
    assert patch_resp.data["expected_status_code"] == 204

    del_resp = api_client.delete(f"/api/services/{service_id}/")
    assert del_resp.status_code == 204


@pytest.mark.django_db
def test_trigger_health_check_success_mismatch_and_timeout(api_client):
    env = Environment.objects.get(name="prod")
    team = Team.objects.create(name="订单组", owner="孙八")
    service = Service.objects.create(
        name="order-service",
        environment=env,
        team=team,
        base_url="http://10.3.0.8:8000",
        health_check_path="/api/ping",
        expected_status_code=200,
        timeout_seconds=3.0,
    )
    expected_plain_token = service.get_plain_token()

    # 1. 健康检查成功（状态码 200）
    mock_ok = MagicMock(status_code=200)
    with patch("apps.monitor.services.requests.get", return_value=mock_ok) as mock_get:
        resp = api_client.post(f"/api/services/{service.id}/health-check/")

    assert resp.status_code == 200
    assert resp.data["is_healthy"] is True
    assert resp.data["status_code"] == 200
    assert resp.data["triggered_by"] == "manual"
    mock_get.assert_called_once()
    call_args, call_kwargs = mock_get.call_args
    assert call_args[0] == "http://10.3.0.8:8000/api/ping"
    assert call_kwargs["headers"]["X-Inspection-Token"] == expected_plain_token
    assert call_kwargs["timeout"] == 3.0

    # 2. 状态码不符（返回 503）
    mock_fail = MagicMock(status_code=503)
    with patch("apps.monitor.services.requests.get", return_value=mock_fail):
        resp_fail = api_client.post(f"/api/services/{service.id}/health-check/")

    assert resp_fail.status_code == 200
    assert resp_fail.data["is_healthy"] is False
    assert resp_fail.data["status_code"] == 503

    # 3. 请求超时异常
    with patch("apps.monitor.services.requests.get", side_effect=requests.Timeout("read timed out")):
        resp_timeout = api_client.post(f"/api/services/{service.id}/health-check/")

    assert resp_timeout.status_code == 200
    assert resp_timeout.data["is_healthy"] is False
    assert resp_timeout.data["status_code"] is None
    assert "read timed out" in resp_timeout.data["error_message"]

    assert HealthCheckLog.objects.filter(service=service).count() == 3


@pytest.mark.django_db
def test_daily_health_stats_list_and_summary_and_schema(api_client):
    env = Environment.objects.get(name="prod")
    team = Team.objects.create(name="风控组", owner="周九")
    svc_a = Service.objects.create(name="risk-a", environment=env, team=team, base_url="http://10.4.0.1:8000")
    svc_b = Service.objects.create(name="risk-b", environment=env, team=team, base_url="http://10.4.0.2:8000")
    now = timezone.now()

    DailyHealthStat.objects.create(
        stat_date=date(2026, 12, 17),
        environment=env,
        team=team,
        service=svc_a,
        window_start=now - timedelta(hours=24),
        window_end=now,
        total_checks=10,
        success_checks=10,
        health_rate=Decimal("1.0000"),
    )
    DailyHealthStat.objects.create(
        stat_date=date(2026, 12, 17),
        environment=env,
        team=team,
        service=svc_b,
        window_start=now - timedelta(hours=24),
        window_end=now,
        total_checks=10,
        success_checks=8,
        health_rate=Decimal("0.8000"),
    )

    resp = api_client.get("/api/daily-health-stats/?stat_date=2026-12-17")
    assert resp.status_code == 200
    assert resp.data["count"] == 2

    summary_resp = api_client.get("/api/daily-health-stats/summary/?stat_date=2026-12-17")
    assert summary_resp.status_code == 200
    assert len(summary_resp.data) == 1
    assert summary_resp.data[0]["total_checks"] == 20
    assert summary_resp.data[0]["success_checks"] == 18
    assert summary_resp.data[0]["health_rate"] == "0.9000"

    schema_resp = api_client.get("/api/schema/")
    assert schema_resp.status_code == 200
