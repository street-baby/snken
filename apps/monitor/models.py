from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.monitor.crypto import decrypt_token, encrypt_token, generate_token


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        abstract = True


class Environment(TimeStampedModel):
    name = models.CharField(max_length=32, unique=True, verbose_name="环境名称")
    description = models.CharField(max_length=255, blank=True, default="", verbose_name="环境描述")

    class Meta:
        db_table = "monitor_environment"
        ordering = ["id"]
        verbose_name = "环境"
        verbose_name_plural = "环境"

    def __str__(self) -> str:
        return self.name


class Team(TimeStampedModel):
    name = models.CharField(max_length=64, unique=True, verbose_name="团队名称")
    owner = models.CharField(max_length=64, verbose_name="负责人")
    contact_email = models.EmailField(blank=True, default="", verbose_name="联系邮箱")
    description = models.CharField(max_length=255, blank=True, default="", verbose_name="团队描述")

    class Meta:
        db_table = "monitor_team"
        ordering = ["id"]
        verbose_name = "负责团队"
        verbose_name_plural = "负责团队"

    def __str__(self) -> str:
        return self.name


class Service(TimeStampedModel):
    name = models.CharField(max_length=128, verbose_name="服务名称")
    environment = models.ForeignKey(
        Environment,
        on_delete=models.PROTECT,
        related_name="services",
        verbose_name="所属环境",
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        related_name="services",
        verbose_name="负责团队",
    )
    base_url = models.URLField(max_length=255, verbose_name="服务基础地址")
    health_check_path = models.CharField(
        max_length=255,
        default="/health",
        verbose_name="健康检查路径",
    )
    expected_status_code = models.PositiveSmallIntegerField(
        default=200,
        validators=[MinValueValidator(100), MaxValueValidator(599)],
        verbose_name="期望状态码",
    )
    timeout_seconds = models.FloatField(
        default=5.0,
        validators=[MinValueValidator(0.5), MaxValueValidator(60.0)],
        verbose_name="超时时间(秒)",
    )
    is_active = models.BooleanField(default=True, verbose_name="是否启用")
    encrypted_token = models.TextField(blank=True, default="", verbose_name="加密巡检Token")
    token_updated_at = models.DateTimeField(null=True, blank=True, verbose_name="Token最近轮换时间")

    class Meta:
        db_table = "monitor_service"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "environment"],
                name="uniq_service_name_per_environment",
            )
        ]
        verbose_name = "内网服务"
        verbose_name_plural = "内网服务"

    def __str__(self) -> str:
        return f"{self.name} ({self.environment.name})"

    @property
    def health_check_url(self) -> str:
        base = self.base_url.rstrip("/")
        path = self.health_check_path if self.health_check_path.startswith("/") else f"/{self.health_check_path}"
        return f"{base}{path}"

    def set_plain_token(self, plain_token: str) -> None:
        self.encrypted_token = encrypt_token(plain_token)
        self.token_updated_at = timezone.now()

    def get_plain_token(self) -> str:
        return decrypt_token(self.encrypted_token)

    def rotate_token(self, save: bool = True) -> str:
        """随机重置巡检 Token 并加密记录，返回新生成的明文 Token（仅用于内部测试/调用）。"""
        new_plain = generate_token()
        self.set_plain_token(new_plain)
        if save:
            self.save(update_fields=["encrypted_token", "token_updated_at", "updated_at"])
        return new_plain

    def save(self, *args, **kwargs):
        if not self.encrypted_token:
            self.set_plain_token(generate_token())
        super().save(*args, **kwargs)


class HealthCheckLog(models.Model):
    class TriggerSource(models.TextChoices):
        MANUAL = "manual", "手动触发"
        SCHEDULED = "scheduled", "定时巡检"

    service = models.ForeignKey(
        Service,
        on_delete=models.CASCADE,
        related_name="health_check_logs",
        verbose_name="关联服务",
    )
    status_code = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="HTTP状态码")
    is_healthy = models.BooleanField(default=False, verbose_name="是否健康")
    response_time_ms = models.FloatField(default=0.0, verbose_name="响应耗时(ms)")
    error_message = models.TextField(blank=True, default="", verbose_name="错误信息")
    triggered_by = models.CharField(
        max_length=16,
        choices=TriggerSource.choices,
        default=TriggerSource.MANUAL,
        verbose_name="触发方式",
    )
    checked_at = models.DateTimeField(default=timezone.now, db_index=True, verbose_name="巡检时间")

    class Meta:
        db_table = "monitor_health_check_log"
        ordering = ["-checked_at", "-id"]
        indexes = [
            models.Index(fields=["service", "checked_at"], name="idx_hclog_service_time"),
        ]
        verbose_name = "健康巡检记录"
        verbose_name_plural = "健康巡检记录"

    def __str__(self) -> str:
        status = "OK" if self.is_healthy else "FAIL"
        return f"{self.service.name} [{status}] @ {self.checked_at}"


class DailyHealthStat(TimeStampedModel):
    stat_date = models.DateField(db_index=True, verbose_name="统计日期")
    environment = models.ForeignKey(
        Environment,
        on_delete=models.PROTECT,
        related_name="daily_health_stats",
        verbose_name="环境",
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        related_name="daily_health_stats",
        verbose_name="负责团队",
    )
    service = models.ForeignKey(
        Service,
        on_delete=models.CASCADE,
        related_name="daily_health_stats",
        verbose_name="服务",
    )
    window_start = models.DateTimeField(verbose_name="统计窗口开始时间")
    window_end = models.DateTimeField(verbose_name="统计窗口结束时间")
    total_checks = models.PositiveIntegerField(default=0, verbose_name="总巡检次数")
    success_checks = models.PositiveIntegerField(default=0, verbose_name="成功次数")
    health_rate = models.DecimalField(
        max_digits=6,
        decimal_places=4,
        default=Decimal("0.0000"),
        verbose_name="健康率",
    )

    class Meta:
        db_table = "monitor_daily_health_stat"
        ordering = ["-stat_date", "environment_id", "team_id", "service_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["stat_date", "service"],
                name="uniq_daily_stat_date_service",
            )
        ]
        indexes = [
            models.Index(fields=["stat_date", "environment", "team"], name="idx_daily_stat_dim"),
        ]
        verbose_name = "每日健康率统计"
        verbose_name_plural = "每日健康率统计"

    def __str__(self) -> str:
        return f"{self.stat_date} {self.service.name} ({self.health_rate})"


class RequestLatencyLog(models.Model):
    method = models.CharField(max_length=16, verbose_name="请求方法")
    path = models.CharField(max_length=255, db_index=True, verbose_name="请求路径")
    status_code = models.PositiveSmallIntegerField(verbose_name="响应状态码")
    duration_ms = models.FloatField(verbose_name="请求耗时(ms)")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="记录时间")

    class Meta:
        db_table = "monitor_request_latency_log"
        ordering = ["-created_at", "-id"]
        verbose_name = "请求耗时日志"
        verbose_name_plural = "请求耗时日志"

    def __str__(self) -> str:
        return f"{self.method} {self.path} {self.status_code} ({self.duration_ms:.2f}ms)"
