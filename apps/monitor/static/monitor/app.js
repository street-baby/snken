const state = {
  activeTab: "services",
  environments: [],
  teams: [],
  services: [],
  logs: [],
  stats: [],
  statsSummary: [],
  latencies: [],
  latestCheckByService: {},
};

const TAB_META = {
  services: {
    title: "服务巡检",
    subtitle: "管理内网 HTTP 服务配置、加密巡检 Token 并按需发起实时状态探测",
  },
  topology: {
    title: "环境与团队",
    subtitle: "维护环境（dev / test / prod）与负责团队基础数据，受外键保护约束",
  },
  logs: {
    title: "巡检记录",
    subtitle: "查看每次手动或定时健康检查的 HTTP 状态码、响应耗时与错误诊断",
  },
  stats: {
    title: "每日健康率统计",
    subtitle: "每日 00:00 按环境 × 团队维度统计近 24 小时健康率（成功次数 / 总巡检次数）",
  },
  latencies: {
    title: "请求耗时监控",
    subtitle: "Django RequestTimingMiddleware 采集的每个接口请求耗时记录",
  },
};

function getCsrfToken() {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatTime(iso) {
  if (!iso) return "--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("zh-CN", { hour12: false });
}

function showToast(message, type = "ok") {
  const stack = document.getElementById("toast-stack");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 3600);
}

async function apiRequest(url, options = {}) {
  const headers = {
    Accept: "application/json",
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(options.method && options.method !== "GET" ? { "X-CSRFToken": getCsrfToken() } : {}),
    ...options.headers,
  };

  const resp = await fetch(url, { ...options, headers });
  const durationHeader = resp.headers.get("X-Request-Duration-Ms");
  if (durationHeader) {
    document.getElementById("live-latency").textContent = `${durationHeader} ms`;
  }

  if (resp.status === 204) return null;
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const detail =
      data.detail ||
      Object.entries(data)
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
        .join("；") ||
      `请求失败 (${resp.status})`;
    throw new Error(detail);
  }
  return data;
}

function envBadgeClass(name) {
  if (name === "prod") return "badge-env-prod";
  if (name === "test") return "badge-env-test";
  if (name === "dev") return "badge-env-dev";
  return "badge-env-other";
}

function populateSelectOptions() {
  const envOpts = ['<option value="">全部环境</option>']
    .concat(state.environments.map((e) => `<option value="${e.id}">${escapeHtml(e.name)}</option>`))
    .join("");
  const teamOpts = ['<option value="">全部团队</option>']
    .concat(state.teams.map((t) => `<option value="${t.id}">${escapeHtml(t.name)}</option>`))
    .join("");

  ["filter-service-env", "filter-stat-env"].forEach((id) => {
    const el = document.getElementById(id);
    const current = el.value;
    el.innerHTML = envOpts;
    el.value = current;
  });

  ["filter-service-team", "filter-stat-team"].forEach((id) => {
    const el = document.getElementById(id);
    const current = el.value;
    el.innerHTML = teamOpts;
    el.value = current;
  });
}

function renderKPIs() {
  const totalServices = state.services.length;
  const activeServices = state.services.filter((s) => s.is_active).length;
  document.getElementById("kpi-services").textContent = totalServices;
  document.getElementById("kpi-active-services").textContent = `活跃 ${activeServices} 个`;
  document.getElementById("kpi-env-team").textContent = `${state.environments.length} / ${state.teams.length}`;

  if (state.logs.length > 0) {
    const okCount = state.logs.filter((l) => l.is_healthy).length;
    const rate = ((okCount / state.logs.length) * 100).toFixed(1);
    document.getElementById("kpi-recent-rate").textContent = `${rate}%`;
    document.getElementById("kpi-recent-count").textContent = `最近 ${state.logs.length} 次巡检中 ${okCount} 次成功`;
  } else {
    document.getElementById("kpi-recent-rate").textContent = "--";
    document.getElementById("kpi-recent-count").textContent = "暂无巡检记录";
  }

  if (state.latencies.length > 0) {
    const avg =
      state.latencies.reduce((acc, item) => acc + Number(item.duration_ms || 0), 0) /
      state.latencies.length;
    document.getElementById("kpi-avg-latency").textContent = `${avg.toFixed(2)} ms`;
  } else {
    document.getElementById("kpi-avg-latency").textContent = "-- ms";
  }

  document.getElementById("nav-count-services").textContent = totalServices;
  document.getElementById("nav-count-teams").textContent = state.teams.length;
  document.getElementById("nav-count-logs").textContent = state.logs.length;
  document.getElementById("nav-count-stats").textContent = state.stats.length;
  document.getElementById("nav-count-latencies").textContent = state.latencies.length;
}

function renderServices() {
  const tbody = document.getElementById("tbody-services");
  if (!state.services.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">暂无内网服务，点击右上角「+ 新增服务」开始接入巡检。</td></tr>`;
    return;
  }

  tbody.innerHTML = state.services
    .map((svc) => {
      const latest = state.latestCheckByService[svc.id];
      let latestHtml = `<span class="sub-text">尚未巡检</span>`;
      if (latest) {
        const badge = latest.is_healthy
          ? `<span class="badge badge-ok">OK ${latest.status_code ?? ""}</span>`
          : `<span class="badge badge-err">FAIL ${latest.status_code ?? "ERR"}</span>`;
        latestHtml = `${badge}<div class="sub-text mono">${Number(latest.response_time_ms).toFixed(1)} ms</div>`;
      }

      const activeTag = svc.is_active
        ? ""
        : ` <span class="badge badge-warn">已停用</span>`;

      return `
        <tr>
          <td>
            <strong>${escapeHtml(svc.name)}</strong>${activeTag}
            <div class="sub-text mono">期望 HTTP ${svc.expected_status_code} · 超时 ${svc.timeout_seconds}s</div>
          </td>
          <td><span class="badge ${envBadgeClass(svc.environment_name)}">${escapeHtml(svc.environment_name)}</span></td>
          <td>${escapeHtml(svc.team_name)}</td>
          <td><span class="mono">${escapeHtml(svc.health_check_url)}</span></td>
          <td>
            <span class="badge badge-ok">Fernet 已加密</span>
            <div class="sub-text">${formatTime(svc.token_updated_at)}</div>
          </td>
          <td>${latestHtml}</td>
          <td class="col-actions">
            <div class="row-actions">
              <button class="btn btn-secondary btn-sm" data-action="probe-service" data-id="${svc.id}" type="button">立即巡检</button>
              <button class="btn btn-ghost btn-sm" data-action="edit-service" data-id="${svc.id}" type="button">编辑</button>
              <button class="btn btn-danger-ghost btn-sm" data-action="delete-service" data-id="${svc.id}" type="button">删除</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

function renderTopology() {
  const envBody = document.getElementById("tbody-environments");
  envBody.innerHTML = state.environments.length
    ? state.environments
        .map(
          (env) => `
        <tr>
          <td><span class="badge ${envBadgeClass(env.name)}">${escapeHtml(env.name)}</span></td>
          <td>${escapeHtml(env.description || "--")}</td>
          <td class="col-actions">
            <div class="row-actions">
              <button class="btn btn-ghost btn-sm" data-action="edit-env" data-id="${env.id}" type="button">编辑</button>
              <button class="btn btn-danger-ghost btn-sm" data-action="delete-env" data-id="${env.id}" type="button">删除</button>
            </div>
          </td>
        </tr>
      `
        )
        .join("")
    : `<tr><td colspan="3" class="empty-cell">暂无环境数据</td></tr>`;

  const teamBody = document.getElementById("tbody-teams");
  teamBody.innerHTML = state.teams.length
    ? state.teams
        .map(
          (team) => `
        <tr>
          <td><strong>${escapeHtml(team.name)}</strong></td>
          <td>${escapeHtml(team.owner)}</td>
          <td class="mono">${escapeHtml(team.contact_email || "--")}</td>
          <td class="col-actions">
            <div class="row-actions">
              <button class="btn btn-ghost btn-sm" data-action="edit-team" data-id="${team.id}" type="button">编辑</button>
              <button class="btn btn-danger-ghost btn-sm" data-action="delete-team" data-id="${team.id}" type="button">删除</button>
            </div>
          </td>
        </tr>
      `
        )
        .join("")
    : `<tr><td colspan="4" class="empty-cell">暂无团队，点击「+ 新增团队」创建负责团队。</td></tr>`;
}

function renderLogs() {
  const tbody = document.getElementById("tbody-logs");
  if (!state.logs.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty-cell">暂无巡检记录，可在「服务巡检」页点击「立即巡检」触发。</td></tr>`;
    return;
  }

  tbody.innerHTML = state.logs
    .map((log) => {
      const resultBadge = log.is_healthy
        ? `<span class="badge badge-ok">健康</span>`
        : `<span class="badge badge-err">异常</span>`;
      const triggerLabel = log.triggered_by === "manual" ? "手动触发" : "定时巡检";
      return `
        <tr>
          <td class="mono sub-text">${formatTime(log.checked_at)}</td>
          <td><strong>${escapeHtml(log.service_name)}</strong></td>
          <td>
            <span class="badge ${envBadgeClass(log.environment_name)}">${escapeHtml(log.environment_name)}</span>
            <span class="sub-text">${escapeHtml(log.team_name)}</span>
          </td>
          <td class="mono">${log.status_code ?? "--"}</td>
          <td>${resultBadge}</td>
          <td class="mono">${Number(log.response_time_ms).toFixed(2)} ms</td>
          <td>${triggerLabel}</td>
          <td class="sub-text">${escapeHtml(log.error_message || "正常")}</td>
        </tr>
      `;
    })
    .join("");
}

function renderStats() {
  const summaryGrid = document.getElementById("stats-summary-grid");
  if (!state.statsSummary.length) {
    summaryGrid.innerHTML = `<div class="summary-card"><div class="sub-text">暂无汇总统计数据，点击右上角「立即生成 24h 健康率统计」立即聚合入库。</div></div>`;
  } else {
    summaryGrid.innerHTML = state.statsSummary
      .map((item) => {
        const pct = (Number(item.health_rate) * 100).toFixed(2);
        const fillClass = pct >= 95 ? "" : pct >= 80 ? "warn" : "err";
        return `
          <article class="summary-card">
            <div class="summary-head">
              <div>
                <span class="badge ${envBadgeClass(item.environment_name)}">${escapeHtml(item.environment_name)}</span>
                <strong>${escapeHtml(item.team_name)}</strong>
              </div>
              <span class="sub-text mono">${escapeHtml(item.stat_date)}</span>
            </div>
            <div class="summary-rate mono">${pct}%</div>
            <div class="progress-track">
              <div class="progress-fill ${fillClass}" style="width: ${Math.min(100, Number(pct))}%"></div>
            </div>
            <div class="sub-text mono">
              服务 ${item.service_count} 个 · 成功 ${item.success_checks} / 总计 ${item.total_checks} 次
            </div>
          </article>
        `;
      })
      .join("");
  }

  const tbody = document.getElementById("tbody-stats");
  if (!state.stats.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">暂无服务级统计明细</td></tr>`;
    return;
  }

  tbody.innerHTML = state.stats
    .map((row) => {
      const pct = (Number(row.health_rate) * 100).toFixed(2);
      const badgeClass = pct >= 95 ? "badge-ok" : pct >= 80 ? "badge-warn" : "badge-err";
      return `
        <tr>
          <td class="mono">${escapeHtml(row.stat_date)}</td>
          <td><span class="badge ${envBadgeClass(row.environment_name)}">${escapeHtml(row.environment_name)}</span></td>
          <td>${escapeHtml(row.team_name)}</td>
          <td><strong>${escapeHtml(row.service_name)}</strong></td>
          <td class="mono">${row.success_checks} / ${row.total_checks}</td>
          <td><span class="badge ${badgeClass} mono">${pct}%</span></td>
        </tr>
      `;
    })
    .join("");
}

function renderLatencies() {
  const tbody = document.getElementById("tbody-latencies");
  if (!state.latencies.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="empty-cell">暂无请求耗时日志</td></tr>`;
    return;
  }

  const maxMs = Math.max(...state.latencies.map((l) => Number(l.duration_ms || 0)), 1);
  tbody.innerHTML = state.latencies
    .map((item) => {
      const ms = Number(item.duration_ms || 0);
      const widthPct = Math.max(4, Math.min(100, (ms / maxMs) * 100));
      const statusBadge =
        item.status_code < 400 ? "badge-ok" : item.status_code < 500 ? "badge-warn" : "badge-err";
      return `
        <tr>
          <td class="mono sub-text">${formatTime(item.created_at)}</td>
          <td><span class="badge badge-env-other mono">${escapeHtml(item.method)}</span></td>
          <td class="mono">${escapeHtml(item.path)}</td>
          <td><span class="badge ${statusBadge} mono">${item.status_code}</span></td>
          <td>
            <div class="latency-bar-wrap">
              <div class="latency-bar" style="width: ${widthPct}%"></div>
              <span class="mono">${ms.toFixed(2)} ms</span>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

/* 数据拉取 */
async function loadBaseMetadata() {
  const [envRes, teamRes] = await Promise.all([
    apiRequest("/api/environments/?page_size=100"),
    apiRequest("/api/teams/?page_size=100"),
  ]);
  state.environments = envRes.results || [];
  state.teams = teamRes.results || [];
  populateSelectOptions();
  renderTopology();
}

async function loadServices() {
  const params = new URLSearchParams();
  const env = document.getElementById("filter-service-env").value;
  const team = document.getElementById("filter-service-team").value;
  const search = document.getElementById("filter-service-search").value.trim();
  if (env) params.set("environment", env);
  if (team) params.set("team", team);
  if (search) params.set("search", search);

  const res = await apiRequest(`/api/services/?${params.toString()}`);
  state.services = res.results || [];
  renderServices();
}

async function loadLogs() {
  const params = new URLSearchParams();
  const healthy = document.getElementById("filter-log-healthy").value;
  if (healthy) params.set("is_healthy", healthy);

  const res = await apiRequest(`/api/health-check-logs/?${params.toString()}`);
  state.logs = res.results || [];
  state.latestCheckByService = {};
  for (const log of state.logs) {
    if (!state.latestCheckByService[log.service]) {
      state.latestCheckByService[log.service] = log;
    }
  }
  renderLogs();
  renderServices();
}

async function loadStats() {
  const params = new URLSearchParams();
  const statDate = document.getElementById("filter-stat-date").value;
  const env = document.getElementById("filter-stat-env").value;
  const team = document.getElementById("filter-stat-team").value;
  if (statDate) params.set("stat_date", statDate);
  if (env) params.set("environment", env);
  if (team) params.set("team", team);

  const query = params.toString();
  const [detailRes, summaryRes] = await Promise.all([
    apiRequest(`/api/daily-health-stats/?${query}`),
    apiRequest(`/api/daily-health-stats/summary/?${query}`),
  ]);
  state.stats = detailRes.results || [];
  state.statsSummary = Array.isArray(summaryRes) ? summaryRes : [];
  renderStats();
}

async function loadLatencies() {
  const params = new URLSearchParams();
  const method = document.getElementById("filter-latency-method").value;
  if (method) params.set("method", method);

  const res = await apiRequest(`/api/request-latencies/?${params.toString()}`);
  state.latencies = res.results || [];
  renderLatencies();
}

async function refreshAll() {
  try {
    await loadBaseMetadata();
    await Promise.all([loadServices(), loadLogs(), loadStats(), loadLatencies()]);
    renderKPIs();
  } catch (err) {
    showToast(err.message, "err");
  }
}

/* 弹窗管理 */
const modalBackdrop = document.getElementById("modal-backdrop");
const modalTitle = document.getElementById("modal-title");
const modalForm = document.getElementById("modal-form");

function closeModal() {
  modalBackdrop.classList.add("hidden");
  modalForm.innerHTML = "";
  modalForm.onsubmit = null;
}

function openModal(title, html, onSubmit) {
  modalTitle.textContent = title;
  modalForm.innerHTML = `
    ${html}
    <div class="modal-footer">
      <button class="btn btn-ghost" type="button" id="modal-cancel">取消</button>
      <button class="btn btn-primary" type="submit">保存</button>
    </div>
  `;
  modalBackdrop.classList.remove("hidden");
  document.getElementById("modal-cancel").addEventListener("click", closeModal);
  modalForm.onsubmit = async (e) => {
    e.preventDefault();
    try {
      await onSubmit(new FormData(modalForm));
      closeModal();
      await refreshAll();
    } catch (err) {
      showToast(err.message, "err");
    }
  };
}

function openServiceModal(existing = null) {
  if (!state.environments.length || !state.teams.length) {
    showToast("请先在「环境与团队」页面至少创建一个负责团队。", "err");
    return;
  }
  const envOptions = state.environments
    .map(
      (e) =>
        `<option value="${e.id}" ${existing && existing.environment === e.id ? "selected" : ""}>${escapeHtml(e.name)}</option>`
    )
    .join("");
  const teamOptions = state.teams
    .map(
      (t) =>
        `<option value="${t.id}" ${existing && existing.team === t.id ? "selected" : ""}>${escapeHtml(t.name)}</option>`
    )
    .join("");

  openModal(
    existing ? `编辑服务：${existing.name}` : "新增内网服务",
    `
      <div class="field">
        <label>服务名称</label>
        <input class="input" name="name" required value="${escapeHtml(existing?.name || "")}" placeholder="例如：user-service" />
      </div>
      <div class="field-row">
        <div class="field">
          <label>所属环境</label>
          <select class="input" name="environment" required>${envOptions}</select>
        </div>
        <div class="field">
          <label>负责团队</label>
          <select class="input" name="team" required>${teamOptions}</select>
        </div>
      </div>
      <div class="field">
        <label>基础地址 (Base URL)</label>
        <input class="input mono" name="base_url" type="url" required value="${escapeHtml(existing?.base_url || "http://127.0.0.1:8000")}" placeholder="http://10.0.1.10:8080" />
      </div>
      <div class="field">
        <label>健康检查路径</label>
        <input class="input mono" name="health_check_path" required value="${escapeHtml(existing?.health_check_path || "/api/environments/")}" placeholder="/health" />
      </div>
      <div class="field-row">
        <div class="field">
          <label>期望状态码</label>
          <input class="input mono" name="expected_status_code" type="number" min="100" max="599" required value="${existing?.expected_status_code ?? 200}" />
        </div>
        <div class="field">
          <label>超时时间 (秒)</label>
          <input class="input mono" name="timeout_seconds" type="number" step="0.5" min="0.5" max="60" required value="${existing?.timeout_seconds ?? 5}" />
        </div>
      </div>
      <label class="checkbox-row">
        <input type="checkbox" name="is_active" ${existing ? (existing.is_active ? "checked" : "") : "checked"} />
        <span>启用服务（参与定时 Token 轮换）</span>
      </label>
    `,
    async (fd) => {
      const payload = {
        name: fd.get("name").trim(),
        environment: Number(fd.get("environment")),
        team: Number(fd.get("team")),
        base_url: fd.get("base_url").trim(),
        health_check_path: fd.get("health_check_path").trim(),
        expected_status_code: Number(fd.get("expected_status_code")),
        timeout_seconds: Number(fd.get("timeout_seconds")),
        is_active: fd.get("is_active") === "on",
      };
      if (existing) {
        await apiRequest(`/api/services/${existing.id}/`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        showToast(`已更新服务 ${payload.name}`);
      } else {
        await apiRequest("/api/services/", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showToast(`已创建服务 ${payload.name} 并自动生成加密 Token`);
      }
    }
  );
}

function openEnvModal(existing = null) {
  openModal(
    existing ? `编辑环境：${existing.name}` : "新增环境",
    `
      <div class="field">
        <label>环境名称</label>
        <input class="input" name="name" required value="${escapeHtml(existing?.name || "")}" placeholder="例如：staging" />
      </div>
      <div class="field">
        <label>描述</label>
        <input class="input" name="description" value="${escapeHtml(existing?.description || "")}" placeholder="环境用途说明" />
      </div>
    `,
    async (fd) => {
      const payload = {
        name: fd.get("name").trim(),
        description: fd.get("description").trim(),
      };
      if (existing) {
        await apiRequest(`/api/environments/${existing.id}/`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        showToast(`已更新环境 ${payload.name}`);
      } else {
        await apiRequest("/api/environments/", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showToast(`已创建环境 ${payload.name}`);
      }
    }
  );
}

function openTeamModal(existing = null) {
  openModal(
    existing ? `编辑团队：${existing.name}` : "新增负责团队",
    `
      <div class="field">
        <label>团队名称</label>
        <input class="input" name="name" required value="${escapeHtml(existing?.name || "")}" placeholder="例如：基础架构组" />
      </div>
      <div class="field">
        <label>负责人</label>
        <input class="input" name="owner" required value="${escapeHtml(existing?.owner || "")}" placeholder="负责人姓名" />
      </div>
      <div class="field">
        <label>联系邮箱</label>
        <input class="input mono" name="contact_email" type="email" value="${escapeHtml(existing?.contact_email || "")}" placeholder="team@example.com" />
      </div>
      <div class="field">
        <label>描述</label>
        <input class="input" name="description" value="${escapeHtml(existing?.description || "")}" placeholder="负责业务域说明" />
      </div>
    `,
    async (fd) => {
      const payload = {
        name: fd.get("name").trim(),
        owner: fd.get("owner").trim(),
        contact_email: fd.get("contact_email").trim(),
        description: fd.get("description").trim(),
      };
      if (existing) {
        await apiRequest(`/api/teams/${existing.id}/`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        showToast(`已更新团队 ${payload.name}`);
      } else {
        await apiRequest("/api/teams/", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showToast(`已创建团队 ${payload.name}`);
      }
    }
  );
}

/* 事件绑定 */
function switchTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  });
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `panel-${tab}`);
  });
  document.getElementById("page-title").textContent = TAB_META[tab].title;
  document.getElementById("page-subtitle").textContent = TAB_META[tab].subtitle;
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

document.getElementById("modal-close").addEventListener("click", closeModal);
modalBackdrop.addEventListener("click", (e) => {
  if (e.target === modalBackdrop) closeModal();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !modalBackdrop.classList.contains("hidden")) closeModal();
});

document.getElementById("btn-refresh-all").addEventListener("click", () => {
  refreshAll().then(() => showToast("数据已刷新"));
});
document.getElementById("btn-new-service").addEventListener("click", () => openServiceModal());
document.getElementById("btn-new-env").addEventListener("click", () => openEnvModal());
document.getElementById("btn-new-team").addEventListener("click", () => openTeamModal());

document.getElementById("btn-rotate-tokens").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    const res = await apiRequest("/api/ops/rotate-tokens/", { method: "POST" });
    showToast(`已完成 ${res.rotated_count} 个活跃服务的巡检 Token 加密轮换`);
    await refreshAll();
  } catch (err) {
    showToast(err.message, "err");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("btn-run-aggregate").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    const res = await apiRequest("/api/ops/aggregate-stats/", { method: "POST" });
    showToast(`已统计并写入 ${res.written_count} 条每日健康率记录`);
    await refreshAll();
  } catch (err) {
    showToast(err.message, "err");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("filter-service-env").addEventListener("change", loadServices);
document.getElementById("filter-service-team").addEventListener("change", loadServices);
document.getElementById("filter-service-search").addEventListener("input", loadServices);
document.getElementById("filter-log-healthy").addEventListener("change", loadLogs);
document.getElementById("btn-refresh-logs").addEventListener("click", loadLogs);
document.getElementById("filter-stat-date").addEventListener("change", loadStats);
document.getElementById("filter-stat-env").addEventListener("change", loadStats);
document.getElementById("filter-stat-team").addEventListener("change", loadStats);
document.getElementById("filter-latency-method").addEventListener("change", loadLatencies);
document.getElementById("btn-refresh-latencies").addEventListener("click", loadLatencies);

/* 表格行内事件委托 */
document.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-action]");
  if (!btn) return;
  const action = btn.dataset.action;
  const id = Number(btn.dataset.id);

  try {
    if (action === "probe-service") {
      btn.disabled = true;
      btn.textContent = "探测中...";
      const log = await apiRequest(`/api/services/${id}/health-check/`, { method: "POST" });
      showToast(
        log.is_healthy
          ? `巡检通过：HTTP ${log.status_code} (${Number(log.response_time_ms).toFixed(1)} ms)`
          : `巡检异常：${log.error_message || `HTTP ${log.status_code}`}`,
        log.is_healthy ? "ok" : "err"
      );
      await refreshAll();
    } else if (action === "edit-service") {
      const svc = state.services.find((s) => s.id === id);
      if (svc) openServiceModal(svc);
    } else if (action === "delete-service") {
      if (!confirm("确认删除该服务及其历史巡检记录？")) return;
      await apiRequest(`/api/services/${id}/`, { method: "DELETE" });
      showToast("服务已删除");
      await refreshAll();
    } else if (action === "edit-env") {
      const env = state.environments.find((item) => item.id === id);
      if (env) openEnvModal(env);
    } else if (action === "delete-env") {
      if (!confirm("确认删除该环境？")) return;
      await apiRequest(`/api/environments/${id}/`, { method: "DELETE" });
      showToast("环境已删除");
      await refreshAll();
    } else if (action === "edit-team") {
      const team = state.teams.find((item) => item.id === id);
      if (team) openTeamModal(team);
    } else if (action === "delete-team") {
      if (!confirm("确认删除该团队？")) return;
      await apiRequest(`/api/teams/${id}/`, { method: "DELETE" });
      showToast("团队已删除");
      await refreshAll();
    }
  } catch (err) {
    showToast(err.message, "err");
  } finally {
    if (action === "probe-service") {
      btn.disabled = false;
      btn.textContent = "立即巡检";
    }
  }
});

refreshAll();
