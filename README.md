# 企业内网服务健康巡检系统

基于 **Python 3.12 + Django 5 + Django REST Framework + Celery + Redis** 实现的企业内网 HTTP 服务健康巡检系统。

## 功能亮点与题目对照

| 笔试要求 | 实现方案 | 核心代码位置 |
| --- | --- | --- |
| 多表模型 + 外键（服务 / 环境 / 团队） | 独立建模 `Environment`（数据迁移预置 `dev`/`test`/`prod`）、`Team`、`Service`（`PROTECT` 外键 + `(name, environment)` 联合唯一）、`HealthCheckLog`、`DailyHealthStat`、`RequestLatencyLog` | `apps/monitor/models.py` |
| CRUD 接口 + 按需健康检查 API | 提供完整 RESTful CRUD、Swagger 文档，以及 `POST /api/services/{id}/health-check/` 主动 HTTP 探测（携带解密后的巡检 Token 校验状态码并容错记录超时/异常） | `apps/monitor/views.py`, `apps/monitor/services.py` |
| 巡检 Token 加密存储 & 每 8h 自动重置 | 采用 `cryptography.fernet.Fernet` 对称加密存储（API 响应严格脱敏），Celery Beat `crontab(minute=0, hour="*/8")` 批量轮换活跃服务 Token | `apps/monitor/crypto.py`, `apps/monitor/tasks.py` |
| 每日 00:00 环境 × 团队维度健康率统计入库 | Celery Beat `crontab(minute=0, hour=0)` 统计近 24 小时 `[T-24h, T)` 成功次数 / 总巡检次数，幂等写入 `DailyHealthStat`，支持按环境 × 团队汇总查询 | `apps/monitor/services.py`, `apps/monitor/tasks.py` |
| 请求耗时中间件 | `RequestTimingMiddleware` 使用 `time.perf_counter()` 统计耗时，写入响应头 `X-Request-Duration-Ms`、结构化日志及 `RequestLatencyLog` 表 | `apps/monitor/middleware.py` |

## API 接口与前端控制台

启动服务后可直接访问：
- **可视化巡检控制台（前端）**：`http://127.0.0.1:8000/`
- **Swagger 交互式接口文档**：`http://127.0.0.1:8000/api/docs/`

- **环境管理**：`GET/POST /api/environments/`、`GET/PUT/PATCH/DELETE /api/environments/{id}/`
- **团队管理**：`GET/POST /api/teams/`、`GET/PUT/PATCH/DELETE /api/teams/{id}/`
- **服务管理**：`GET/POST /api/services/`、`GET/PUT/PATCH/DELETE /api/services/{id}/`（支持按 `environment`、`team`、`is_active` 过滤）
- **按需健康检查**：`POST /api/services/{id}/health-check/`
- **巡检记录查询**：`GET /api/health-check-logs/`
- **每日健康率查询**：
  - `GET /api/daily-health-stats/`（服务级明细，支持按 `stat_date`、`environment`、`team`、`service` 过滤）
  - `GET /api/daily-health-stats/summary/`（按 **环境 × 团队** 维度聚合汇总）
- **请求耗时记录查询**：`GET /api/request-latencies/`

## 快速启动

### 方式一：本地开发运行（默认 SQLite，开箱即用）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python manage.py migrate
python manage.py runserver
```

如需本地联调 Celery 定时任务（需先启动 Redis）：

```bash
celery -A config worker -l info
celery -A config beat -l info
```

### 方式二：Docker Compose 一键启动（Web + Redis + Celery Worker + Beat）

```bash
docker compose up --build
```

## 运行单元测试

无需依赖外部 Redis，直接使用本地虚拟环境运行全量自动化测试：

```bash
pytest
```

测试覆盖：Fernet 加解密、多表外键与唯一约束、默认环境数据迁移、CRUD 与 Token 脱敏、外键保护删除（409）、Mock HTTP 健康检查（成功 / 状态码不符 / 超时异常）、每 8h Token 轮换任务、每日 00:00 健康率统计（窗口边界 / 0 巡检 / 幂等重跑）以及请求耗时中间件。
