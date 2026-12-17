from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.monitor.views import (
    DailyHealthStatViewSet,
    EnvironmentViewSet,
    HealthCheckLogViewSet,
    RequestLatencyLogViewSet,
    ServiceViewSet,
    TeamViewSet,
    TriggerDailyStatsView,
    TriggerTokenRotationView,
)

router = DefaultRouter()
router.register("environments", EnvironmentViewSet, basename="environment")
router.register("teams", TeamViewSet, basename="team")
router.register("services", ServiceViewSet, basename="service")
router.register("health-check-logs", HealthCheckLogViewSet, basename="health-check-log")
router.register("daily-health-stats", DailyHealthStatViewSet, basename="daily-health-stat")
router.register("request-latencies", RequestLatencyLogViewSet, basename="request-latency")

urlpatterns = [
    *router.urls,
    path("ops/rotate-tokens/", TriggerTokenRotationView.as_view(), name="ops-rotate-tokens"),
    path("ops/aggregate-stats/", TriggerDailyStatsView.as_view(), name="ops-aggregate-stats"),
]
