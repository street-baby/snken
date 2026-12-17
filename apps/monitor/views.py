from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Count, ProtectedError, Sum
from django.views.generic import TemplateView
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.monitor.models import (
    DailyHealthStat,
    Environment,
    HealthCheckLog,
    RequestLatencyLog,
    Service,
    Team,
)
from apps.monitor.serializers import (
    DailyHealthStatSerializer,
    DailyHealthSummarySerializer,
    EnvironmentSerializer,
    HealthCheckLogSerializer,
    RequestLatencyLogSerializer,
    ServiceSerializer,
    TeamSerializer,
)
from apps.monitor.services import compute_daily_health_stats, perform_health_check
from apps.monitor.tasks import rotate_service_tokens


class ProtectedDeleteMixin:
    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {"detail": "该资源仍有关联的服务记录，请先解除或删除关联服务后再删除。"},
                status=status.HTTP_409_CONFLICT,
            )


class EnvironmentViewSet(ProtectedDeleteMixin, viewsets.ModelViewSet):
    queryset = Environment.objects.all()
    serializer_class = EnvironmentSerializer
    search_fields = ["name", "description"]
    ordering_fields = ["id", "name", "created_at"]


class TeamViewSet(ProtectedDeleteMixin, viewsets.ModelViewSet):
    queryset = Team.objects.all()
    serializer_class = TeamSerializer
    search_fields = ["name", "owner", "contact_email"]
    ordering_fields = ["id", "name", "created_at"]


class ServiceViewSet(viewsets.ModelViewSet):
    queryset = Service.objects.select_related("environment", "team").all()
    serializer_class = ServiceSerializer
    filterset_fields = ["environment", "team", "is_active"]
    search_fields = ["name", "base_url", "health_check_path"]
    ordering_fields = ["id", "name", "created_at", "token_updated_at"]

    @extend_schema(
        summary="按需触发服务健康检查",
        description="携带当前服务的加密巡检 Token 向指定健康检查路径发起 HTTP GET 请求，校验返回状态码并记录结果。",
        request=None,
        responses={200: HealthCheckLogSerializer},
    )
    @action(detail=True, methods=["post"], url_path="health-check")
    def health_check(self, request, pk=None):
        service = self.get_object()
        log = perform_health_check(service, triggered_by=HealthCheckLog.TriggerSource.MANUAL)
        serializer = HealthCheckLogSerializer(log)
        return Response(serializer.data, status=status.HTTP_200_OK)


class HealthCheckLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = HealthCheckLog.objects.select_related(
        "service", "service__environment", "service__team"
    ).all()
    serializer_class = HealthCheckLogSerializer
    filterset_fields = ["service", "is_healthy", "triggered_by", "service__environment", "service__team"]
    ordering_fields = ["id", "checked_at", "response_time_ms"]


class DailyHealthStatViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DailyHealthStat.objects.select_related("environment", "team", "service").all()
    serializer_class = DailyHealthStatSerializer
    filterset_fields = ["stat_date", "environment", "team", "service"]
    ordering_fields = ["stat_date", "health_rate", "total_checks"]

    @extend_schema(
        summary="按环境 × 团队维度汇总每日健康率",
        responses={200: DailyHealthSummarySerializer(many=True)},
    )
    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        grouped = (
            queryset.values(
                "stat_date",
                "environment_id",
                "environment__name",
                "team_id",
                "team__name",
            )
            .annotate(
                service_count=Count("service_id", distinct=True),
                total_checks=Sum("total_checks"),
                success_checks=Sum("success_checks"),
            )
            .order_by("-stat_date", "environment_id", "team_id")
        )

        results = []
        for row in grouped:
            total = row["total_checks"] or 0
            success = row["success_checks"] or 0
            rate = (
                (Decimal(success) / Decimal(total)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                if total > 0
                else Decimal("0.0000")
            )
            results.append(
                {
                    "stat_date": row["stat_date"],
                    "environment_id": row["environment_id"],
                    "environment_name": row["environment__name"],
                    "team_id": row["team_id"],
                    "team_name": row["team__name"],
                    "service_count": row["service_count"],
                    "total_checks": total,
                    "success_checks": success,
                    "health_rate": rate,
                }
            )

        serializer = DailyHealthSummarySerializer(results, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class RequestLatencyLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = RequestLatencyLog.objects.all()
    serializer_class = RequestLatencyLogSerializer
    filterset_fields = ["method", "status_code"]
    search_fields = ["path"]
    ordering_fields = ["id", "duration_ms", "created_at"]


class DashboardView(TemplateView):
    template_name = "monitor/index.html"


class TriggerTokenRotationView(APIView):
    @extend_schema(
        summary="手动触发一次全量活跃服务 Token 加密轮换",
        request=None,
        responses={200: {"type": "object", "properties": {"rotated_count": {"type": "integer"}}}},
    )
    def post(self, request):
        rotated_count = rotate_service_tokens()
        return Response({"rotated_count": rotated_count}, status=status.HTTP_200_OK)


class TriggerDailyStatsView(APIView):
    @extend_schema(
        summary="手动触发一次近 24 小时健康率统计入库",
        request=None,
        responses={200: {"type": "object", "properties": {"written_count": {"type": "integer"}}}},
    )
    def post(self, request):
        written_count = compute_daily_health_stats()
        return Response({"written_count": written_count}, status=status.HTTP_200_OK)
