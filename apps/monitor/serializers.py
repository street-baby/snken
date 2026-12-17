from rest_framework import serializers

from apps.monitor.models import (
    DailyHealthStat,
    Environment,
    HealthCheckLog,
    RequestLatencyLog,
    Service,
    Team,
)


class EnvironmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Environment
        fields = ["id", "name", "description", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ["id", "name", "owner", "contact_email", "description", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class ServiceSerializer(serializers.ModelSerializer):
    environment_name = serializers.CharField(source="environment.name", read_only=True)
    team_name = serializers.CharField(source="team.name", read_only=True)
    health_check_url = serializers.CharField(read_only=True)
    has_token = serializers.SerializerMethodField()

    class Meta:
        model = Service
        fields = [
            "id",
            "name",
            "environment",
            "environment_name",
            "team",
            "team_name",
            "base_url",
            "health_check_path",
            "health_check_url",
            "expected_status_code",
            "timeout_seconds",
            "is_active",
            "has_token",
            "token_updated_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "environment_name",
            "team_name",
            "health_check_url",
            "has_token",
            "token_updated_at",
            "created_at",
            "updated_at",
        ]

    def get_has_token(self, obj: Service) -> bool:
        return bool(obj.encrypted_token)


class HealthCheckLogSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source="service.name", read_only=True)
    environment_name = serializers.CharField(source="service.environment.name", read_only=True)
    team_name = serializers.CharField(source="service.team.name", read_only=True)

    class Meta:
        model = HealthCheckLog
        fields = [
            "id",
            "service",
            "service_name",
            "environment_name",
            "team_name",
            "status_code",
            "is_healthy",
            "response_time_ms",
            "error_message",
            "triggered_by",
            "checked_at",
        ]
        read_only_fields = fields


class DailyHealthStatSerializer(serializers.ModelSerializer):
    environment_name = serializers.CharField(source="environment.name", read_only=True)
    team_name = serializers.CharField(source="team.name", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)

    class Meta:
        model = DailyHealthStat
        fields = [
            "id",
            "stat_date",
            "environment",
            "environment_name",
            "team",
            "team_name",
            "service",
            "service_name",
            "window_start",
            "window_end",
            "total_checks",
            "success_checks",
            "health_rate",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DailyHealthSummarySerializer(serializers.Serializer):
    stat_date = serializers.DateField()
    environment_id = serializers.IntegerField()
    environment_name = serializers.CharField()
    team_id = serializers.IntegerField()
    team_name = serializers.CharField()
    service_count = serializers.IntegerField()
    total_checks = serializers.IntegerField()
    success_checks = serializers.IntegerField()
    health_rate = serializers.DecimalField(max_digits=6, decimal_places=4)


class RequestLatencyLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequestLatencyLog
        fields = ["id", "method", "path", "status_code", "duration_ms", "created_at"]
        read_only_fields = fields
