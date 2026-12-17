import logging

import pytest
from rest_framework.test import APIClient

from apps.monitor.models import RequestLatencyLog


@pytest.mark.django_db
def test_request_timing_middleware_adds_header_logs_and_persists(caplog):
    client = APIClient()
    with caplog.at_level(logging.INFO, logger="apps.monitor.middleware"):
        resp = client.get("/api/environments/")

    assert resp.status_code == 200
    assert "X-Request-Duration-Ms" in resp
    duration_ms = float(resp["X-Request-Duration-Ms"])
    assert duration_ms >= 0.0

    assert any("/api/environments/" in record.message for record in caplog.records)

    log_entry = RequestLatencyLog.objects.filter(path="/api/environments/", method="GET").first()
    assert log_entry is not None
    assert log_entry.status_code == 200
    assert log_entry.duration_ms >= 0.0

    # 验证只读耗时查询接口
    latencies_resp = client.get("/api/request-latencies/")
    assert latencies_resp.status_code == 200
    assert latencies_resp.data["count"] >= 1
