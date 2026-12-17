# 企业内网服务健康巡检系统设计文档

## 1. 背景与目标
构建一个基于 **Python + Django + DRF + Celery** 的企业内网 HTTP 服务健康巡检系统，完整覆盖：
1. 多表模型与外键关联：`Environment`（dev/test/prod）、`Team`、`Service`、`HealthCheckLog`、`DailyHealthStat`、`RequestLatencyLog`。
2. RESTful CRUD 接口与按需主动 HTTP 健康检查 API。
3. 每个服务的巡检调用 Token 使用 Fernet 对称加密存储，并由 Celery Beat 每 8 小时自动随机轮换。
4. 每天 00:00 由 Celery Beat 按环境 × 团队维度统计每个服务近 24 小时的健康率并幂等写入数据库。
5. Django 中间件统计每个请求的耗时（响应头 + 结构化日志 + 数据库记录）。

## 2. 架构与数据流
- **Web API 层 (`Django + DRF + drf-spectacular`)**：提供标准 RESTful 接口、过滤查询与 OpenAPI/Swagger 文档。
- **业务服务层 (`apps/monitor/services.py`)**：封装主动 HTTP 健康检查与 24h 健康率聚合逻辑，供 API 与 Celery 任务复用。
- **加密模块 (`apps/monitor/crypto.py`)**：基于 `cryptography.fernet.Fernet` 实现 Token 加解密与随机生成。
- **异步与定时任务层 (`Celery + Redis`)**：
  - `rotate_service_tokens`：`crontab(minute=0, hour="*/8")`，每 8 小时重置所有活跃服务的巡检 Token 并加密写库。
  - `aggregate_daily_health_stats`：`crontab(minute=0, hour=0)`，每日 00:00 统计近 24 小时健康率并幂等落库。
- **中间件层 (`apps/monitor/middleware.py`)**：`RequestTimingMiddleware` 记录每个 HTTP 请求耗时。

## 3. 关键设计决策
- **独立 Environment 表**：将环境设计为独立模型并预置 `dev`/`test`/`prod`，通过 `ForeignKey(on_delete=PROTECT)` 与 `Service` 关联，符合多表外键设计要求。
- **Fernet 对称加密**：巡检时需在 HTTP 请求头 `X-Inspection-Token` 携带明文 Token，因此使用可逆对称加密而非单向哈希；所有 API 响应严禁返回明文 Token。
- **幂等统计入库**：`DailyHealthStat` 以 `(stat_date, service)` 建唯一约束，定时任务采用 `update_or_create`，支持重跑或补跑而不产生重复记录。
- **本地零依赖测试**：默认使用 SQLite，`pytest` 环境下启用 `CELERY_TASK_ALWAYS_EAGER=True`，不依赖外部 Redis 即可运行全量测试；生产/联调环境通过 `docker-compose.yml` 一键启动完整服务栈。
