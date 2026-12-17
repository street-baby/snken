import pytest
from rest_framework.test import APIClient

from apps.monitor.models import DailyHealthStat, Environment, Service, Team


@pytest.mark.django_db
def test_dashboard_homepage_renders_successfully():
    client = APIClient()
    resp = client.get("/")

    assert resp.status_code == 200
    assert "text/html" in resp["Content-Type"]
    assert "X-Request-Duration-Ms" in resp
    html = resp.content.decode("utf-8")
    assert "内网服务健康巡检控制台" in html
    assert "monitor/app.js" in html


@pytest.mark.django_db
def test_ops_trigger_endpoints_rotate_tokens_and_aggregate_stats():
    client = APIClient()
    env = Environment.objects.get(name="prod")
    team = Team.objects.create(name="前端演示组", owner="演示员")
    service = Service.objects.create(
        name="demo-api",
        environment=env,
        team=team,
        base_url="http://127.0.0.1:8000",
        health_check_path="/api/environments/",
    )
    old_token = service.encrypted_token

    rotate_resp = client.post("/api/ops/rotate-tokens/")
    assert rotate_resp.status_code == 200
    assert rotate_resp.data["rotated_count"] == 1
    service.refresh_from_db()
    assert service.encrypted_token != old_token

    agg_resp = client.post("/api/ops/aggregate-stats/")
    assert agg_resp.status_code == 200
    assert agg_resp.data["written_count"] == 1
    assert DailyHealthStat.objects.filter(service=service).count() == 1
