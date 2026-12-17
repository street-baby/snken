from django.contrib import admin

from apps.monitor.models import (
    DailyHealthStat,
    Environment,
    HealthCheckLog,
    RequestLatencyLog,
    Service,
    Team,
)


@admin.register(Environment)
class EnvironmentAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "description", "created_at")
    search_fields = ("name",)


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "owner", "contact_email", "created_at")
    search_fields = ("name", "owner")


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "environment",
        "team",
        "base_url",
        "health_check_path",
        "expected_status_code",
        "is_active",
        "token_updated_at",
    )
    list_filter = ("environment", "team", "is_active")
    search_fields = ("name", "base_url")
    readonly_fields = ("encrypted_token", "token_updated_at", "created_at", "updated_at")


@admin.register(HealthCheckLog)
class HealthCheckLogAdmin(admin.ModelAdmin):
    list_display = ("id", "service", "status_code", "is_healthy", "response_time_ms", "triggered_by", "checked_at")
    list_filter = ("is_healthy", "triggered_by", "service__environment", "service__team")


@admin.register(DailyHealthStat)
class DailyHealthStatAdmin(admin.ModelAdmin):
    list_display = ("id", "stat_date", "environment", "team", "service", "success_checks", "total_checks", "health_rate")
    list_filter = ("stat_date", "environment", "team")


@admin.register(RequestLatencyLog)
class RequestLatencyLogAdmin(admin.ModelAdmin):
    list_display = ("id", "method", "path", "status_code", "duration_ms", "created_at")
    list_filter = ("method", "status_code")
