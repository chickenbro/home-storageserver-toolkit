(function () {
  const bootEl = document.getElementById("initial-state");
  if (!bootEl) return;

  let S = JSON.parse(bootEl.textContent);
  const VIEWS = {
    dashboard: [
      "Dashboard",
      "System status, storage usage, and key services at a glance.",
    ],
    "guided-setup": [
      "Guided Setup",
      "Step-by-step server provisioning workflow for Ubuntu 24.04 LTS and Docker Lab.",
    ],
    "system-setup": [
      "System Setup & RBAC Policy",
      "Disk inventory, configuration verification, and canonical 7-role RBAC policy reference.",
    ],
    users: [
      "Users & Projects",
      "Manage SMB3 accounts, multi-role permissions, project assignments, and effective access.",
    ],
    shares: [
      "Storage & Shares",
      "Create and inspect standard project folders (PRJ*), FINANCE, and LIBRARY shares.",
    ],
    vpn: [
      "VPN (WireGuard)",
      "Split-tunnel WireGuard peer management (routes only 10.10.10.1/32 storage traffic).",
    ],
    backup: [
      "Backup & Restore",
      "Encrypted Restic repository initialization, backup execution, verification, and staged recovery.",
    ],
    snapshots: [
      "Snapshots",
      "Browse Restic backup points-in-time and trigger isolated staging restores.",
    ],
    health: [
      "System Health",
      "Live CPU, RAM, filesystem telemetry, active Samba SMB3 sessions, and ACL reconciliation.",
    ],
    logs: [
      "Logs & Background Jobs",
      "Monitor asynchronous operations and inspect /var/lib/toolkit/audit.log.",
    ],
    browser: [
      "File Browser",
      "Read-only share directory explorer and live POSIX ACL inspector.",
    ],
    cockpit: [
      "Cockpit Host Console",
      "Ubuntu 24.04 hardware and systemd administration interface integration.",
    ],
    "docker-lab": [
      "Docker Lab Environment",
      "Isolated Samba SMB3 & Restic container runtime details and client connection commands.",
    ],
  };

  let activeView = (location.hash || "#dashboard").replace("#", "") || "dashboard";
  if (!(activeView in VIEWS)) activeView = "dashboard";

  let userSearch = "";
  let shareSearch = "";
  let userStatusFilter = "all";
  let backupTarget = "local";
  let lastHealthOutput = "";
  let pollTimer = null;
  let browserShare = "";
  let browserSubpath = "";
  let browserData = null;

  const CHART_COLORS = ["#3b82f6", "#22c55e", "#f59e0b", "#8b5cf6", "#06b6d4", "#ec4899"];

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function escHtml(v) {
    const d = document.createElement("div");
    d.textContent = v == null ? "" : String(v);
    return d.innerHTML;
  }

  function copyText(str) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(str).catch(() => {});
      return;
    }
    const ta = document.createElement("textarea");
    ta.value = str;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
    } catch (_) {}
    ta.remove();
  }

  function fmtBytes(bytes) {
    const n = Number(bytes) || 0;
    if (n < 1024) return n + " B";
    const units = ["KB", "MB", "GB", "TB", "PB"];
    let val = n;
    let idx = -1;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx++;
    }
    return val.toFixed(val >= 10 || idx === 0 ? 1 : 1) + " " + units[idx];
  }

  function computeModeJS(roles, projects, disabled, projId) {
    if (disabled) return "none";
    if (roles.includes("Director")) return "rw";
    if (projId === "FINANCE") return roles.includes("Accountant") ? "rw" : "none";
    if (projId === "LIBRARY") {
      return roles.some((r) => ["Designer", "Viewer", "Project Manager"].includes(r))
        ? "ro"
        : "none";
    }
    if (!projects.includes(projId)) return "none";
    if (roles.some((r) => ["Designer", "Project Manager"].includes(r))) return "rw";
    if (roles.includes("Viewer")) return "ro";
    return "none";
  }

  function roleBadgeClass(role) {
    if (role === "Director") return "badge badge-role director";
    if (role === "Accountant") return "badge badge-role accountant";
    return "badge badge-role";
  }

  function permBadge(mode, disabled) {
    if (disabled) return '<span class="badge badge-disabled">DISABLED</span>';
    if (mode === "rw") return '<span class="badge badge-rw">RW</span>';
    if (mode === "ro") return '<span class="badge badge-ro">RO</span>';
    return '<span class="badge badge-none">NONE</span>';
  }

  /* Sonner-style Toasts */
  function toast(message, kind = "success") {
    const stack = $("#toast-stack");
    const el = document.createElement("div");
    el.className = "toast " + (kind === "error" ? "error" : kind === "info" ? "info" : "");
    el.innerHTML =
      "<span>" +
      escHtml(message) +
      '</span><button type="button" class="btn btn-ghost btn-sm" style="padding:0 5px;min-height:20px" aria-label="Dismiss">×</button>';
    stack.appendChild(el);
    requestAnimationFrame(() => el.classList.add("visible"));

    let remaining = kind === "error" ? 6000 : 3800;
    let started = Date.now();
    let timerId = null;

    const remove = () => {
      el.classList.remove("visible");
      setTimeout(() => el.remove(), 200);
    };
    const startTimer = () => {
      if (document.hidden) return;
      started = Date.now();
      timerId = setTimeout(remove, remaining);
    };
    const pauseTimer = () => {
      if (timerId) {
        clearTimeout(timerId);
        timerId = null;
        remaining -= Date.now() - started;
      }
    };

    el.addEventListener("mouseenter", pauseTimer);
    el.addEventListener("mouseleave", startTimer);
    el.querySelector("button").addEventListener("click", remove);
    startTimer();
  }

  function closeAllPopovers() {
    $$(".popover-menu.open").forEach((p) => p.classList.remove("open"));
  }

  async function apiAction(payload, btn = null) {
    if (btn) btn.disabled = true;
    closeAllPopovers();
    try {
      const res = await fetch("/api/action", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": S.csrf,
        },
        body: JSON.stringify(Object.assign({ csrf: S.csrf }, payload)),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Operation failed");
      }
      if (data.state) S = data.state;
      if (data.result && data.result.output && payload.action === "health") {
        lastHealthOutput = data.result.output;
      }
      renderAll();
      syncJobPoller();
      toast(
        data.message || "Operation completed",
        data.result && data.result.job_id ? "info" : "success"
      );
      return data;
    } catch (err) {
      toast(err.message || "Operation failed", "error");
      throw err;
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function refreshState(silent = false) {
    try {
      const res = await fetch("/api/state", { headers: { Accept: "application/json" } });
      if (!res.ok) throw new Error("Unable to refresh state");
      S = await res.json();
      renderAll();
      syncJobPoller();
      if (!silent) toast("Telemetry refreshed", "info");
    } catch (err) {
      if (!silent) toast(err.message, "error");
    }
  }

  function syncJobPoller() {
    if (S.has_active_job && !pollTimer) {
      pollTimer = setInterval(() => {
        if (!document.hidden) refreshState(true);
      }, 1400);
    } else if (!S.has_active_job && pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function navigate(view) {
    if (!(view in VIEWS)) return;
    activeView = view;
    closeAllPopovers();
    history.replaceState(null, "", "#" + view);
    $$(".nav-item").forEach((el) => el.classList.toggle("active", el.dataset.nav === view));
    $$(".view").forEach((el) => el.classList.toggle("active", el.id === "view-" + view));
    const [title, sub] = VIEWS[view];
    $("#page-title").textContent = title;
    $("#page-subtitle").textContent = sub;
    if (view === "browser") {
      ensureBrowserLoaded();
    }
  }

  /* SVG Helpers */
  function renderRingGauge(label, pct, color, subLabel) {
    const r = 42;
    const c = 2 * Math.PI * r;
    const clamped = Math.max(0, Math.min(100, Math.round(Number(pct) || 0)));
    const offset = c - (clamped / 100) * c;
    return `
      <div class="gauge-col">
        <div class="gauge-title">${escHtml(label)}</div>
        <div class="gauge-ring-wrap">
          <svg viewBox="0 0 104 104" aria-hidden="true">
            <circle class="gauge-bg" cx="52" cy="52" r="${r}"></circle>
            <circle class="gauge-fg" cx="52" cy="52" r="${r}" stroke="${color}" stroke-dasharray="${c.toFixed(2)}" stroke-dashoffset="${offset.toFixed(2)}"></circle>
          </svg>
          <div class="gauge-center">${clamped}%</div>
        </div>
        <div class="gauge-sub">${escHtml(subLabel || "")}</div>
      </div>
    `;
  }

  function renderProjectDonut(projects) {
    const r = 56;
    const c = 2 * Math.PI * r;
    const totalBytes = projects.reduce((acc, p) => acc + (p.total_bytes || 0), 0);

    if (projects.length === 0) {
      return `
        <div class="empty-state" style="padding:20px">
          No project shares provisioned yet. Create <strong>PRJ001</strong>, <strong>FINANCE</strong>, or <strong>LIBRARY</strong> to track per-project usage.
        </div>
      `;
    }

    let offsetAcc = 0;
    const useEqualVisual = totalBytes === 0;
    const circles = projects
      .map((p, idx) => {
        const frac = useEqualVisual ? 1 / projects.length : p.total_bytes / totalBytes;
        const segLen = Math.max(0, frac * c);
        const dashArray = `${segLen.toFixed(2)} ${(c - segLen).toFixed(2)}`;
        const dashOffset = (-offsetAcc).toFixed(2);
        offsetAcc += segLen;
        const color = CHART_COLORS[idx % CHART_COLORS.length];
        return `<circle cx="78" cy="78" r="${r}" fill="none" stroke="${color}" stroke-width="22" stroke-dasharray="${dashArray}" stroke-dashoffset="${dashOffset}" opacity="${useEqualVisual ? "0.35" : "1"}"></circle>`;
      })
      .join("");

    const rows = projects
      .map((p, idx) => {
        const pct = totalBytes > 0 ? ((p.total_bytes / totalBytes) * 100).toFixed(1) : "0.0";
        const color = CHART_COLORS[idx % CHART_COLORS.length];
        const titleLabel =
          p.name ||
          p.description ||
          (p.id === "FINANCE" ? "Finance" : p.id === "LIBRARY" ? "Library" : "Project");
        return `
          <div class="proj-break-row" data-browse-share="${escHtml(p.id)}" title="${escHtml(p.description || titleLabel)}">
            <div class="legend-left">
              <span class="swatch" style="background:${color}"></span>
              <span style="font-weight:550;color:#f1f5f9">${escHtml(p.id)} - ${escHtml(titleLabel)}</span>
            </div>
            <div style="color:var(--text-secondary)">${fmtBytes(p.total_bytes)} (${pct}%)</div>
          </div>
        `;
      })
      .join("");

    return `
      <div class="donut-layout">
        <div class="donut-wrap">
          <svg viewBox="0 0 156 156" aria-hidden="true">
            <circle cx="78" cy="78" r="${r}" fill="none" stroke="#223049" stroke-width="22"></circle>
            ${circles}
          </svg>
          <div class="donut-center">
            <span class="donut-center-val">${fmtBytes(totalBytes)}</span>
            <span class="donut-center-lbl">Used</span>
          </div>
        </div>
        <div class="proj-breakdown">${rows}</div>
      </div>
    `;
  }

  /* Render Topbar & Sidebar */
  function renderChrome() {
    const sys = S.system;
    const pill = $("#top-online-pill");
    pill.className = "online-pill" + (sys.smbd_running ? "" : " offline");
    $("#top-online-text").textContent = sys.smbd_running ? "Online" : "Degraded";
    $("#top-hostname").textContent = sys.hostname || "storage-server";
    $("#top-os").textContent = sys.os_pretty + (S.lab ? " (Docker Lab)" : "");

    $("#nav-badge-users").textContent = S.users.length;
    $("#nav-badge-shares").textContent = S.projects.length;
    const activeJobs = S.jobs.filter((j) => j.status === "Running" || j.status === "Queued");
    const failedJobs = S.jobs.filter((j) => j.status === "Failed");
    $("#nav-badge-jobs").textContent = activeJobs.length
      ? activeJobs.length + " run"
      : S.jobs.length;
    $("#notif-dot").classList.toggle("visible", activeJobs.length > 0 || failedJobs.length > 0);

    $("#notif-items-wrap").innerHTML =
      S.jobs.length === 0
        ? '<div style="padding:12px 10px;color:var(--text-muted);font-size:12.5px">No background job alerts in this session.</div>'
        : S.jobs
            .slice(0, 6)
            .map(
              (j) => `
              <button type="button" class="popover-item" data-nav="logs" style="justify-content:space-between">
                <span>${escHtml(j.label || j.action)}</span>
                <span class="badge ${j.status === "Completed" ? "badge-active" : j.status === "Failed" ? "badge-disabled" : "badge-warn"}">${escHtml(j.status)}</span>
              </button>
            `
            )
            .join("");
  }

  /* Render Dashboard (Matching Reference Image) */
  function renderDashboard() {
    const sys = S.system;
    const disk = sys.disk;
    const sysDisk = sys.root_disk || disk;
    const ram = sys.ram || { percent: 0, used: 0, total: 0 };
    const activeUsers = S.users.filter((u) => !u.disabled).length;
    const disabledUsers = S.users.length - activeUsers;

    const bkSt = S.backup.status || {};
    const snaps = S.backup.local_snapshots || [];
    const bkReady = S.lab ? bkSt.local_initialized || bkSt.drive_oauth_ready : bkSt.production_configured;
    const lastSnapLabel = snaps.length > 0 ? snaps[0].time : bkReady ? "Repo initialized" : "Not configured";

    const servicesHtml = (sys.services || [])
      .map((svc) => {
        const cls =
          svc.tone === "ok"
            ? ""
            : svc.tone === "info"
            ? " muted"
            : svc.tone === "warn"
            ? " warn"
            : " off";
        return `
          <div class="svc-row">
            <span class="svc-name">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="3" width="20" height="7" rx="2"></rect><rect x="2" y="14" width="20" height="7" rx="2"></rect><line x1="6" y1="6.5" x2="6.01" y2="6.5"></line><line x1="6" y1="17.5" x2="6.01" y2="17.5"></line></svg>
              <span>${escHtml(svc.name)}</span>
            </span>
            <span class="svc-state${cls}">● ${escHtml(svc.status)}</span>
          </div>
        `;
      })
      .join("");

    const activities = buildActivities(5);
    const activitiesHtml =
      activities.length === 0
        ? '<div class="empty-state" style="padding:18px">No recent administrative events yet.</div>'
        : activities
            .map(
              (a) => `
              <div class="activity-row">
                <div class="activity-left">
                  <span class="act-icon ${a.tone}">${a.icon}</span>
                  <span>${escHtml(a.text)}</span>
                </div>
                <span class="activity-time">${escHtml(a.time)}</span>
              </div>
            `
            )
            .join("");

    $("#dashboard-root").innerHTML = `
      <!-- Row 1: 5 KPI Summary Cards -->
      <div class="dash-kpi-row">
        <div class="kpi-box" data-nav="health">
          <div class="kpi-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="2" width="20" height="8" rx="2"></rect><rect x="2" y="14" width="20" height="8" rx="2"></rect><line x1="6" y1="6" x2="6.01" y2="6"></line><line x1="6" y1="18" x2="6.01" y2="18"></line></svg>
          </div>
          <div class="kpi-body">
            <div class="kpi-label">System</div>
            <div class="kpi-main ${sys.smbd_running ? "healthy" : "warn"}">${sys.smbd_running ? "Healthy" : "Check smbd"}</div>
            <div class="kpi-sub">Uptime: ${escHtml(sys.uptime_human || "N/A")}</div>
          </div>
        </div>

        <div class="kpi-box" data-nav="shares">
          <div class="kpi-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><ellipse cx="12" cy="5" rx="9" ry="3"></ellipse><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"></path><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"></path></svg>
          </div>
          <div class="kpi-body">
            <div class="kpi-label">${S.lab ? "Storage (Lab Pool)" : "Storage (ZFS)"}</div>
            <div class="kpi-main">${fmtBytes(disk.used)} <span class="muted-total">/ ${fmtBytes(disk.total)}</span></div>
            <div class="mini-bar-row">
              <div class="mini-track"><div class="mini-fill" style="width:${Math.max(3, Math.min(100, disk.percent))}%"></div></div>
              <span class="kpi-sub" style="color:#e2e8f0;font-weight:600">${Math.round(disk.percent)}%</span>
            </div>
          </div>
        </div>

        <div class="kpi-box" data-nav="users">
          <div class="kpi-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg>
          </div>
          <div class="kpi-body">
            <div class="kpi-label">Users</div>
            <div class="kpi-main">${S.users.length}</div>
            <div class="kpi-sub">${activeUsers} active • ${disabledUsers} disabled</div>
          </div>
        </div>

        <div class="kpi-box" data-nav="shares">
          <div class="kpi-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="12 2 2 7 12 12 22 7 12 2"></polygon><polyline points="2 17 12 22 22 17"></polyline><polyline points="2 12 12 17 22 12"></polyline></svg>
          </div>
          <div class="kpi-body">
            <div class="kpi-label">Projects</div>
            <div class="kpi-main">${S.projects.length}</div>
            <div class="kpi-sub">Active SMB shares</div>
          </div>
        </div>

        <div class="kpi-box" data-nav="backup">
          <div class="kpi-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z"></path></svg>
          </div>
          <div class="kpi-body">
            <div class="kpi-label">Backup</div>
            <div class="kpi-main ${bkReady ? "healthy" : "warn"}">${bkReady ? "✓ OK" : "Setup"}</div>
            <div class="kpi-sub">Last: ${escHtml(lastSnapLabel)}</div>
          </div>
        </div>
      </div>

      <!-- Row 2: System Resources + Storage Pool + Services Status -->
      <div class="dash-mid-row">
        <div class="card">
          <div class="card-title-row">
            <h2 class="card-title">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="20" x2="18" y2="10"></line><line x1="12" y1="20" x2="12" y2="4"></line><line x1="6" y1="20" x2="6" y2="14"></line></svg>
              <span>System Resources</span>
            </h2>
          </div>
          <div class="gauges-grid">
            ${renderRingGauge("CPU", sys.cpu_percent, "#22c55e", sys.cpu_cores ? sys.cpu_cores + " vCPU" : "")}
            ${renderRingGauge("RAM", ram.percent, "#3b82f6", fmtBytes(ram.used) + " / " + fmtBytes(ram.total))}
            ${renderRingGauge("Disk (System)", sysDisk.percent, "#8b5cf6", fmtBytes(sysDisk.used) + " / " + fmtBytes(sysDisk.total))}
          </div>
        </div>

        <div class="card">
          <div class="card-title-row">
            <h2 class="card-title">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><ellipse cx="12" cy="5" rx="9" ry="3"></ellipse><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"></path><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"></path></svg>
              <span>${S.lab ? "Storage Pool (Volume)" : "Storage Pool (ZFS)"}</span>
            </h2>
            <span class="card-meta-right">${escHtml(sys.pool_label || "/storage/projects")}</span>
          </div>
          <div class="pool-bar-track">
            <div class="pool-bar-fill" style="width:${Math.max(4, Math.min(100, disk.percent))}%"></div>
          </div>
          <div class="pool-legend">
            <div class="pool-legend-row">
              <span class="legend-left"><span class="swatch" style="background:#22c55e"></span>Used</span>
              <strong>${fmtBytes(disk.used)}</strong>
            </div>
            <div class="pool-legend-row">
              <span class="legend-left"><span class="swatch" style="background:#3b82f6"></span>Free</span>
              <strong>${fmtBytes(disk.free)}</strong>
            </div>
            <div class="pool-legend-row">
              <span class="legend-left"><span class="swatch" style="background:#334155"></span>Total</span>
              <strong>${fmtBytes(disk.total)}</strong>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-title-row">
            <h2 class="card-title">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="18" cy="5" r="3"></circle><circle cx="6" cy="12" r="3"></circle><circle cx="18" cy="19" r="3"></circle><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"></line><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"></line></svg>
              <span>Services Status</span>
            </h2>
          </div>
          <div class="svc-list">${servicesHtml}</div>
        </div>
      </div>

      <!-- Row 3: Storage Usage by Project + Recent Activities -->
      <div class="dash-bot-row">
        <div class="card">
          <div class="card-title-row">
            <h2 class="card-title">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path></svg>
              <span>Storage Usage by Project</span>
            </h2>
          </div>
          ${renderProjectDonut(S.projects)}
        </div>

        <div class="card">
          <div class="card-title-row">
            <h2 class="card-title">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="8" y1="6" x2="21" y2="6"></line><line x1="8" y1="12" x2="21" y2="12"></line><line x1="8" y1="18" x2="21" y2="18"></line><line x1="3" y1="6" x2="3.01" y2="6"></line><line x1="3" y1="12" x2="3.01" y2="12"></line><line x1="3" y1="18" x2="3.01" y2="18"></line></svg>
              <span>Recent Activities</span>
            </h2>
            <button type="button" class="link-btn" data-nav="logs">View All Logs →</button>
          </div>
          <div class="activity-list">${activitiesHtml}</div>
        </div>
      </div>
    `;
  }

  function buildActivities(limit) {
    const out = [];
    for (const j of S.jobs) {
      out.push({
        icon: j.status === "Completed" ? "✓" : j.status === "Failed" ? "!" : "⋯",
        tone: j.status === "Completed" ? "ok" : j.status === "Failed" ? "warn" : "info",
        text: `${j.label || j.action} (${j.status})`,
        time: j.time,
      });
    }
    for (const raw of S.audit_log || []) {
      const m = raw.match(/^\[([^\]]+)\]\s*(?:\[portal\]\s*)?(.*)$/);
      const tm = m ? m[1] : "";
      const msg = m ? m[2] : raw;
      const isOk = /created|ok|reconciled|backup/i.test(msg);
      out.push({
        icon: isOk ? "✓" : "i",
        tone: isOk ? "ok" : "info",
        text: msg,
        time: tm || "logged",
      });
    }
    return out.slice(0, limit);
  }

  /* Users & Projects View */
  function renderUsersAndMatrix() {
    const q = userSearch.trim().toLowerCase();
    const filtered = S.users.filter((u) => {
      if (userStatusFilter === "active" && u.disabled) return false;
      if (userStatusFilter === "disabled" && !u.disabled) return false;
      if (!q) return true;
      return [u.username, ...u.roles, ...u.projects].join(" ").toLowerCase().includes(q);
    });

    $("#users-table-body").innerHTML =
      filtered
        .map((u) => {
          const rolesHtml = u.roles
            .map((r) => `<span class="${roleBadgeClass(r)}">${escHtml(r)}</span>`)
            .join("");
          const projBadges = u.projects
            .map((pid) => {
              const pm = S.projects.find((x) => x.id === pid);
              const label = pm && pm.name ? `${pid} · ${pm.name}` : pid;
              return `<span class="badge badge-proj" title="${escHtml((pm && pm.description) || "")}">${escHtml(label)}</span>`;
            })
            .join("");
          const implicit = [];
          if (u.roles.includes("Director")) implicit.push('<span class="badge badge-rw">ALL SHARES</span>');
          else {
            if (u.roles.includes("Accountant")) implicit.push('<span class="badge badge-rw">FINANCE</span>');
            if (u.roles.some((r) => ["Designer", "Project Manager", "Viewer"].includes(r))) {
              implicit.push('<span class="badge badge-ro">LIBRARY</span>');
            }
          }
          return `
            <tr>
              <td>
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                  <span class="mono" style="font-weight:650;color:#ffffff">${escHtml(u.username)}</span>
                  ${u.has_vpn_peer ? '<span class="badge badge-info" title="WireGuard profile ' + escHtml(u.username) + '.conf ready">VPN</span>' : ""}
                </div>
                <div style="font-size:11.5px;color:var(--text-muted)">${u.rw_count} RW • ${u.ro_count} RO</div>
              </td>
              <td><div class="pill-list">${rolesHtml}</div></td>
              <td>
                <div class="pill-list">
                  ${projBadges || '<span style="color:var(--text-muted);font-size:12px">No PRJ assigned</span>'}
                  ${implicit.join("")}
                </div>
              </td>
              <td>${u.disabled ? '<span class="badge badge-disabled">Disabled</span>' : '<span class="badge badge-active">Active</span>'}</td>
              <td>
                <div class="row-actions">
                  ${!u.disabled ? `<button type="button" class="btn btn-sm" data-kit-user="${escHtml(u.username)}" title="Download VPN + 1-Click Mount ZIP for Windows &amp; macOS">📦 Client Kit</button>` : ""}
                  <button type="button" class="btn btn-secondary btn-sm" data-edit-user="${escHtml(u.username)}">Edit Access</button>
                  <button type="button" class="btn btn-secondary btn-sm" data-pw-user="${escHtml(u.username)}">Password</button>
                  <button type="button" class="btn ${u.disabled ? "btn-secondary" : "btn-danger"} btn-sm" data-toggle-user="${escHtml(u.username)}" data-disabled="${u.disabled ? "1" : "0"}">
                    ${u.disabled ? "Enable" : "Disable"}
                  </button>
                </div>
              </td>
            </tr>
          `;
        })
        .join("") ||
      `<tr><td colspan="5"><div class="empty-state">${
        S.users.length === 0
          ? "No SMB users exist yet. Click '+ Create User' to create your first account."
          : "No users match your filter."
      }</div></td></tr>`;

    $$("[data-user-filter]").forEach((b) =>
      b.classList.toggle("active", b.dataset.userFilter === userStatusFilter)
    );

    const projs = S.projects.map((p) => p.id);
    if (!S.users.length || !projs.length) {
      $("#live-matrix-wrap").innerHTML =
        '<div class="empty-state">Provision at least one User and one Share to display the live User × Share matrix.</div>';
      return;
    }
    const head =
      "<tr><th>User</th><th>Status</th>" +
      S.projects
        .map(
          (p) =>
            `<th title="${escHtml(p.description || p.name || "")}"><div class="mono">${escHtml(p.id)}</div>${p.name ? `<div style="font-size:10.5px;font-weight:500;color:var(--text-muted);text-transform:none;letter-spacing:0">${escHtml(p.name)}</div>` : ""}</th>`
        )
        .join("") +
      "<th></th></tr>";
    const rows = S.users
      .map(
        (u) => `
        <tr>
          <td class="mono" style="font-weight:600">${escHtml(u.username)}</td>
          <td>${u.disabled ? '<span class="badge badge-disabled">Disabled</span>' : '<span class="badge badge-active">Active</span>'}</td>
          ${projs.map((p) => `<td>${permBadge(u.permissions[p], u.disabled)}</td>`).join("")}
          <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm" data-edit-user="${escHtml(u.username)}">Edit</button></td>
        </tr>
      `
      )
      .join("");
    $("#live-matrix-wrap").innerHTML = `<div class="table-wrap"><table><thead>${head}</thead><tbody>${rows}</tbody></table></div>`;
  }

  /* Storage & Shares View */
  function renderShares() {
    if (!S.projects.length) {
      $("#projects-grid").innerHTML =
        '<div class="card"><div class="empty-state">No SMB project shares created yet. Click <strong>+ Create Project</strong> above to create your first share.</div></div>';
      return;
    }

    const q = shareSearch.trim().toLowerCase();
    const visibleProjects = S.projects.filter((p) => {
      if (!q) return true;
      return [p.id, p.name || "", p.description || "", p.kind || ""].join(" ").toLowerCase().includes(q);
    });

    if (!visibleProjects.length) {
      $("#projects-grid").innerHTML =
        '<div class="card"><div class="empty-state">No projects match your search filter.</div></div>';
      return;
    }

    const smbPrefix = S.lab ? "\\\\127.0.0.1\\" : "\\\\10.10.10.1\\";
    $("#projects-grid").innerHTML =
      '<div class="share-grid">' +
      visibleProjects
        .map((p) => {
          const unc = smbPrefix + p.id;
          return `
            <div class="share-card">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px">
                <div style="min-width:0">
                  <div style="display:flex;align-items:baseline;gap:8px;flex-wrap:wrap">
                    <span class="mono" style="font-size:17px;font-weight:700;color:#ffffff">${escHtml(p.id)}</span>
                    ${p.name ? `<span style="font-size:14.5px;font-weight:650;color:#38bdf8">${escHtml(p.name)}</span>` : ""}
                  </div>
                  <div style="font-size:12.5px;color:#cbd5e1;margin-top:3px">${escHtml(p.description || p.kind)}</div>
                  ${p.description ? `<div style="font-size:11px;color:var(--text-muted);margin-top:2px">${escHtml(p.kind)}</div>` : ""}
                </div>
                <span class="badge badge-info">${p.item_count} items • ${fmtBytes(p.total_bytes)}</span>
              </div>
              <div style="background:var(--bg-subtle);border:1px solid var(--border);border-radius:7px;padding:7px 10px;display:flex;justify-content:space-between;align-items:center;gap:8px">
                <span class="mono" style="font-size:12px;color:var(--text-secondary)">${escHtml(p.path)}</span>
                <button type="button" class="btn btn-ghost btn-sm" data-copy="${escHtml(unc)}">Copy UNC</button>
              </div>
              <div style="font-size:12.5px;display:flex;flex-direction:column;gap:5px">
                <div><strong>RW (${p.rw_users.length}):</strong> ${
                  p.rw_users.length
                    ? p.rw_users.map((u) => `<span class="badge badge-rw mono">${escHtml(u)}</span>`).join(" ")
                    : '<span style="color:var(--text-muted)">None</span>'
                }</div>
                <div><strong>RO (${p.ro_users.length}):</strong> ${
                  p.ro_users.length
                    ? p.ro_users.map((u) => `<span class="badge badge-ro mono">${escHtml(u)}</span>`).join(" ")
                    : '<span style="color:var(--text-muted)">None</span>'
                }</div>
              </div>
              <div style="margin-top:auto;display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap">
                <button type="button" class="btn btn-secondary btn-sm" data-fix-acl="${escHtml(p.id)}" title="Normalize recursive Read/Write permissions for imported files">🔧 Fix Permissions</button>
                <button type="button" class="btn btn-secondary btn-sm" data-edit-share="${escHtml(p.id)}">Edit</button>
                <button type="button" class="btn btn-secondary btn-sm" data-browse-share="${escHtml(p.id)}">Browse Files &amp; ACL</button>
                <button type="button" class="btn btn-danger btn-sm" data-delete-share="${escHtml(p.id)}" ${p.item_count > 0 ? 'disabled title="Share contains data — cannot delete non-empty project"' : 'title="Delete this empty project share"'}>Delete</button>
              </div>
            </div>
          `;
        })
        .join("") +
      "</div>";
  }

  /* Guided Setup & System Setup */
  function renderSetupViews() {
    const steps = [
      ["1. Packages", "packages", "Install Samba, ZFS, WireGuard, Restic, Rclone, Sanoid, NUT."],
      ["2. ZFS Storage Pool", null, "Create mirrored/RAIDZ1 ZFS pool on verified empty disks."],
      ["3. Firewall (nftables)", null, "Apply storage_guard rules blocking WAN SMB and VPN forwarding."],
      ["4. Samba SMB3", "samba", "Initialize state.json and enable standalone SMB3_00 server."],
      ["5. DuckDNS", null, "Configure dynamic DNS updater for WireGuard endpoint."],
      ["6. WireGuard VPN", "vpn-init", "Provision wg0 (10.10.10.1/24) split-tunnel VPN server."],
      ["7. ZFS Snapshots", "snapshot-setup", "Enable automated Sanoid snapshot retention policy."],
      ["8. Offsite Backup", null, "Connect rclone remote and initialize encrypted Restic repo."],
      ["9. Cockpit", "cockpit", "Enable Cockpit web console on port 9090."],
      ["10. Health Monitor", "monitor-setup", "Enable periodic verify.sh systemd monitoring timer."],
      ["11. XFCE Desktop", "desktop", "Optional lightweight local desktop."],
      ["12. TeamViewer Host", "teamviewer", "Optional administrator remote access. Business license and manual account assignment required."],
    ];

    $("#guided-setup-root").innerHTML = `
      <div class="card" style="margin-bottom:16px">
        <div class="card-title-row">
          <h2 class="card-title">Provisioning Checklist</h2>
          <span class="badge ${S.lab ? "badge-info" : "badge-active"}">${S.lab ? "Docker Lab Mode (Host Steps Locked Safely)" : "Production Host Mode"}</span>
        </div>
        <div class="step-list">
          ${steps
            .map(
              ([title, act, desc]) => `
              <div class="step-card">
                <div style="display:flex;justify-content:space-between;align-items:center">
                  <strong style="color:#ffffff">${escHtml(title)}</strong>
                  ${
                    !S.lab && act
                      ? `<button type="button" class="btn btn-secondary btn-sm" data-quick-action="${act}">Run</button>`
                      : `<span class="badge badge-none">${S.lab ? "Ubuntu Host" : "Configure Below"}</span>`
                  }
                </div>
                <div style="font-size:12.5px;color:var(--text-secondary)">${escHtml(desc)}</div>
              </div>
            `
            )
            .join("")}
        </div>
      </div>
    `;

    const refRows = S.rbac_reference
      .map(
        (r) => `
        <tr>
          <td><span class="${roleBadgeClass(r.role)}">${escHtml(r.role)}</span></td>
          <td>${permBadge(r.assigned, false)}</td>
          <td>${permBadge(r.unassigned, false)}</td>
          <td>${permBadge(r.finance, false)}</td>
          <td>${permBadge(r.library, false)}</td>
          <td style="color:var(--text-secondary)">${escHtml(r.note)}</td>
        </tr>
      `
      )
      .join("");

    $("#system-setup-root").innerHTML = `
      <div class="card" style="margin-bottom:16px">
        <div class="card-title-row">
          <h2 class="card-title">System Verification &amp; Maintenance</h2>
          <div class="toolbar-group">
            <button type="button" class="btn btn-secondary btn-sm" data-quick-action="reconcile">Reconcile Samba &amp; POSIX ACLs</button>
            ${!S.lab ? '<button type="button" class="btn btn-secondary btn-sm" data-quick-action="inventory">Disk Inventory</button><button type="button" class="btn btn-secondary btn-sm" data-quick-action="verify">Verify Host Config</button>' : ""}
          </div>
        </div>
        <p style="margin:0;color:var(--text-secondary)">
          Synchronizes <span class="mono">/var/lib/toolkit/state.json</span> with Linux groups (<span class="mono">st_*_rw</span> / <span class="mono">st_*_ro</span>), directory <span class="mono">2770</span> + default POSIX ACLs, and <span class="mono">/etc/samba/smb.conf</span>.
        </p>
      </div>

      <div class="card">
        <div class="card-title-row">
          <h2 class="card-title">Canonical 7-Role RBAC Policy Matrix</h2>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Role</th><th>Assigned PRJ*</th><th>Unassigned PRJ*</th><th>FINANCE</th><th>LIBRARY</th><th>Scope</th></tr>
            </thead>
            <tbody>${refRows}</tbody>
          </table>
        </div>
      </div>
    `;
  }

  /* VPN View */
  function renderVpn() {
    const vpn = S.vpn || { enabled: false, interface_up: false, peers: [] };
    if (S.lab && !vpn.enabled) {
      $("#vpn-root").innerHTML = `
        <div class="card">
          <div class="card-title-row">
            <h2 class="card-title">WireGuard Split-Tunnel VPN</h2>
            <span class="badge badge-info">Loopback Mode (Start with vpn-compose.yaml to enable wg0)</span>
          </div>
          <p style="color:var(--text-secondary);margin-top:0">
            Enable the real Docker WireGuard server + companion <span class="mono">vpn-client</span> container by starting with <span class="mono">docker-lab/vpn-compose.yaml</span>:
          </p>
          <pre class="console">PORTAL_PASSWORD='StorageLabPortal2026!' docker compose -p storage-lab -f compose.yaml -f docker-lab/portal-compose.yaml -f docker-lab/vpn-compose.yaml up -d --build</pre>
        </div>
      `;
      return;
    }

    const peersRows =
      vpn.peers.length === 0
        ? '<tr><td colspan="7"><div class="empty-state">No WireGuard peers provisioned yet. Use the form above to add a client peer.</div></td></tr>'
        : vpn.peers
            .map(
              (p) => `
              <tr>
                <td>
                  <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap">
                    <span class="mono" style="font-weight:650;color:#ffffff">${escHtml(p.name)}</span>
                    ${
                      p.scope === "lan"
                        ? '<span class="badge badge-warn">Admin LAN</span>'
                        : '<span class="badge badge-info">Storage Only</span>'
                    }
                    ${p.active_in_lab ? '<span class="badge badge-info">vpn-client</span>' : ""}
                  </div>
                </td>
                <td><span class="badge badge-proj">${escHtml(p.allowed_ips)}</span></td>
                <td class="mono" style="font-size:12px;color:var(--text-secondary)" title="${escHtml(p.public_key)}">${escHtml(p.public_key.slice(0, 14))}…</td>
                <td class="mono" style="font-size:12px;color:var(--text-secondary)">${escHtml(p.endpoint || "—")}</td>
                <td>
                  <span class="badge ${p.connected ? "badge-active" : "badge-none"}">
                    ${p.connected ? "● " + escHtml(p.handshake_age) : escHtml(p.handshake_age)}
                  </span>
                </td>
                <td style="font-size:12.5px;color:var(--text-secondary)">
                  ↓ ${fmtBytes(p.rx_bytes)} · ↑ ${fmtBytes(p.tx_bytes)}
                </td>
                <td>
                  <div class="row-actions">
                    ${
                      !S.lab && p.has_conf
                        ? `<button type="button" class="btn btn-secondary btn-sm" data-vpn-scope-peer="${escHtml(p.name)}" data-vpn-next-scope="${p.scope === "lan" ? "storage" : "lan"}">${p.scope === "lan" ? "Set Storage-Only" : "Grant LAN Access"}</button>`
                        : ""
                    }
                    ${
                      S.lab && p.has_conf && !p.active_in_lab
                        ? `<button type="button" class="btn btn-secondary btn-sm" data-vpn-switch="${escHtml(p.name)}">Connect Lab Client</button>`
                        : ""
                    }
                    ${
                      p.has_conf
                        ? `<button type="button" class="btn btn-secondary btn-sm" data-vpn-conf="${escHtml(p.name)}">📱 QR / View</button>
                           <a class="btn btn-secondary btn-sm" style="text-decoration:none" href="/api/vpn-config?peer=${encodeURIComponent(p.name)}&download=1" download="${escHtml(p.name)}.conf">⬇ .conf</a>
                           ${
                             S.users.some((u) => u.username === p.name && !u.disabled)
                               ? `<button type="button" class="btn btn-sm" data-kit-user="${escHtml(p.name)}" title="Download VPN + 1-Click Windows/macOS Mount ZIP">📦 Kit (.zip)</button>`
                               : ""
                           }`
                        : ""
                    }
                    <button type="button" class="btn btn-danger btn-sm" data-vpn-revoke="${escHtml(p.name)}">Revoke</button>
                  </div>
                </td>
              </tr>
            `
            )
            .join("");

    $("#vpn-root").innerHTML = `
      <div class="dash-kpi-row" style="grid-template-columns:repeat(auto-fit,minmax(210px,1fr));margin-bottom:16px">
        <div class="kpi-box">
          <div class="kpi-body">
            <div class="kpi-label">Interface wg0</div>
            <div class="kpi-main ${vpn.interface_up ? "healthy" : "warn"}">${vpn.interface_up ? "Running" : "Stopped"}</div>
            <div class="kpi-sub">UDP Port ${vpn.listen_port || 51820}</div>
          </div>
        </div>
        <div class="kpi-box">
          <div class="kpi-body">
            <div class="kpi-label">Tunnel Gateway</div>
            <div class="kpi-main mono" style="font-size:19px">${escHtml(vpn.server_ip || "10.10.10.1/24")}</div>
            <div class="kpi-sub">SMB3 target \\\\10.10.10.1\\&lt;SHARE&gt;</div>
          </div>
        </div>
        <div class="kpi-box">
          <div class="kpi-body">
            <div class="kpi-label">Connected Peers</div>
            <div class="kpi-main">${vpn.connected_count || 0} <span class="muted-total">/ ${vpn.peers.length}</span></div>
            <div class="kpi-sub">Active cryptographic handshakes</div>
          </div>
        </div>
        <div class="kpi-box">
          <div class="kpi-body">
            <div class="kpi-label">Split-Tunnel Policy</div>
            <div class="kpi-main mono" style="font-size:18px;color:#38bdf8">10.10.10.1/32</div>
            <div class="kpi-sub">Internet stays direct (0.0.0.0/0 blocked)</div>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px">
        <div class="card-title-row">
          <h2 class="card-title">Add WireGuard Client Peer</h2>
          <div class="toolbar-group">
            ${
              !vpn.interface_up && S.lab
                ? '<button type="button" class="btn btn-secondary btn-sm" data-quick-action="vpn-up">Start wg0</button>'
                : ""
            }
            <button type="button" class="btn btn-secondary btn-sm" id="btn-refresh-vpn">↻ Refresh Handshakes</button>
          </div>
        </div>
        <form id="vpn-add-form" class="toolbar-group">
          <input name="peer" placeholder="Peer name (e.g. laptop-thang)" required>
          <input name="octet" type="number" min="2" max="254" value="${vpn.next_octet || 3}" style="width:120px" title="10.10.10.X/32" required>
          <input name="hostname" value="${escHtml(vpn.default_endpoint || "")}" placeholder="${S.lab ? "Endpoint (e.g. 127.0.0.1)" : "office.duckdns.org"}" required>
          ${
            !S.lab
              ? `<select name="scope" title="VPN Access Mode">
                   <option value="storage">Storage Only (10.10.10.1:445 — Employee)</option>
                   <option value="lan">Admin Full LAN + Portal (192.168.1.0/24)</option>
                 </select>`
              : ""
          }
          <button type="submit" class="btn">+ Add Peer</button>
        </form>
      </div>

      <div class="card">
        <div class="card-title-row">
          <h2 class="card-title">Configured Peers &amp; Live Handshake Telemetry</h2>
          ${
            vpn.public_key
              ? `<span class="mono" style="font-size:12px;color:var(--text-secondary)">Server PubKey: ${escHtml(vpn.public_key)}</span>`
              : ""
          }
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Peer</th>
                <th>Tunnel IP</th>
                <th>Public Key</th>
                <th>Endpoint</th>
                <th>Handshake</th>
                <th>Traffic</th>
                <th style="text-align:right">Actions</th>
              </tr>
            </thead>
            <tbody>${peersRows}</tbody>
          </table>
        </div>
      </div>
    `;

    $("#vpn-add-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.currentTarget);
      const btn = e.currentTarget.querySelector("button[type='submit']");
      await apiAction(
        {
          action: "vpn-add",
          peer: String(fd.get("peer") || "").trim(),
          octet: String(fd.get("octet") || "").trim(),
          hostname: String(fd.get("hostname") || "").trim(),
          scope: String(fd.get("scope") || "storage").trim(),
        },
        btn
      );
    });
  }

  /* Backup & Snapshots Views */
  function renderBackupAndSnapshots() {
    const st = S.backup.status || {};
    const snaps = backupTarget === "local" ? S.backup.local_snapshots || [] : S._driveSnapshots || [];
    const restores = S.backup.restores || [];
    const isReady = S.lab
      ? backupTarget === "local"
        ? st.local_initialized
        : st.drive_oauth_ready
      : st.production_configured;

    const snapTableHtml =
      snaps.length === 0
        ? `<div class="empty-state">${
            isReady
              ? "No snapshots recorded yet. Click 'Run Backup Now' or 'Refresh Snapshots'."
              : "Initialize the repository first, then run your first encrypted backup."
          }</div>`
        : `
          <div class="table-wrap">
            <table>
              <thead><tr><th>Snapshot ID</th><th>Created</th><th>Host</th><th>Paths</th><th style="text-align:right">Action</th></tr></thead>
              <tbody>
                ${snaps
                  .map(
                    (s) => `
                  <tr>
                    <td><span class="badge badge-proj">${escHtml(s.short_id)}</span></td>
                    <td>${escHtml(s.time)}</td>
                    <td class="mono">${escHtml(s.hostname)}</td>
                    <td class="mono" style="font-size:12px;color:var(--text-secondary)">${escHtml((s.paths || []).join(", "))}</td>
                    <td style="text-align:right"><button type="button" class="btn btn-secondary btn-sm" data-restore-snap="${escHtml(s.short_id)}">Restore to Staging…</button></td>
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        `;

    $("#backup-root").innerHTML = `
      <div class="card" style="margin-bottom:16px">
        <div class="card-title-row">
          <h2 class="card-title">Repository Controls</h2>
          <span class="badge ${isReady ? "badge-active" : "badge-warn"}">${
            S.lab
              ? backupTarget === "local"
                ? st.local_initialized
                  ? "Initialized (/lab-backup/repository)"
                  : "Uninitialized (/lab-backup/repository)"
                : st.drive_oauth_ready
                ? "Google Drive Ready (storage-backup-lab)"
                : "Enroll OAuth in Lab Menu 9"
              : st.production_configured
              ? "Configured"
              : "Unconfigured"
          }</span>
        </div>
        <div class="toolbar">
          <div class="toolbar-group">
            ${
              S.lab
                ? `<div class="segmented">
                    <button type="button" class="seg-btn ${backupTarget === "local" ? "active" : ""}" data-backup-target="local">Local Repository</button>
                    <button type="button" class="seg-btn ${backupTarget === "drive" ? "active" : ""}" data-backup-target="drive">Google Drive (storage-backup-lab)</button>
                  </div>`
                : ""
            }
          </div>
          <div class="toolbar-group">
            ${
              S.lab
                ? `<button type="button" class="btn btn-secondary" id="btn-lab-init" ${backupTarget === "local" && st.local_initialized ? "disabled" : ""}>Initialize Repo…</button>
                   <button type="button" class="btn" data-quick-action="lab-backup">Run Backup Now</button>`
                : `<button type="button" class="btn" data-quick-action="backup">Start Backup Service</button>`
            }
            <button type="button" class="btn btn-secondary" id="btn-load-snapshots">Refresh Snapshots</button>
            <button type="button" class="btn btn-secondary" data-quick-action="check">Verify Integrity</button>
            <button type="button" class="btn btn-secondary" data-quick-action="drive-check">Drive Quota</button>
            <button type="button" class="btn btn-secondary" id="btn-restore-latest">Restore Latest…</button>
          </div>
        </div>
        ${snapTableHtml}
      </div>

      <div class="card">
        <div class="card-title-row">
          <h2 class="card-title">Staged Recovery Directories (${S.lab ? "/lab-restore" : "/var/tmp"})</h2>
        </div>
        ${
          restores.length === 0
            ? '<div class="empty-state">No staged restores created yet.</div>'
            : `<div class="table-wrap"><table><thead><tr><th>Directory</th><th>Timestamp</th><th>Recovered Files</th></tr></thead><tbody>${restores
                .map(
                  (r) =>
                    `<tr><td class="mono">${escHtml(r.path)}</td><td>${escHtml(r.modified)}</td><td>${r.file_count} files</td></tr>`
                )
                .join("")}</tbody></table></div>`
        }
      </div>
    `;

    $("#snapshots-root").innerHTML = `
      <div class="card">
        <div class="card-title-row">
          <h2 class="card-title">Point-in-Time Restic Snapshots</h2>
          <div class="toolbar-group">
            <button type="button" class="btn btn-secondary btn-sm" id="btn-load-snapshots-2">Refresh Snapshots</button>
            ${S.lab ? '<button type="button" class="btn btn-sm" data-quick-action="lab-backup">+ Create Snapshot Now</button>' : ""}
          </div>
        </div>
        ${snapTableHtml}
      </div>
    `;
  }

  /* System Health & Logs */
  function renderHealthAndLogs() {
    const sys = S.system;
    $("#health-root").innerHTML = `
      <div class="card" style="margin-bottom:16px">
        <div class="card-title-row">
          <h2 class="card-title">Live Samba SMB3 &amp; Filesystem Diagnostics</h2>
          <div class="toolbar-group">
            <button type="button" class="btn btn-secondary btn-sm" data-quick-action="health">Run Full Health Check (df + smbstatus)</button>
            <button type="button" class="btn btn-secondary btn-sm" data-quick-action="reconcile">Reconcile ACLs &amp; Samba</button>
          </div>
        </div>
        <pre class="console">${escHtml(
          lastHealthOutput ||
            (sys.smb_brief
              ? "=== Active Samba Sessions (smbstatus -b) ===\n" + sys.smb_brief
              : "Click 'Run Full Health Check' above to capture live df -h and smbstatus output.")
        )}</pre>
      </div>
    `;

    const jobsHtml =
      S.jobs.length === 0
        ? '<div class="empty-state">No background jobs triggered in this session.</div>'
        : S.jobs
            .map(
              (j) => `
              <div style="border:1px solid var(--border);border-radius:8px;padding:12px 14px;margin-bottom:10px;background:var(--bg-subtle)">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px">
                  <div>
                    <strong>${escHtml(j.label || j.action)}</strong>
                    <span class="mono" style="color:var(--text-muted);margin-left:8px">#${escHtml(j.id)} • ${escHtml(j.time)}${j.duration_s ? " (" + j.duration_s + "s)" : ""}</span>
                  </div>
                  <span class="badge ${j.status === "Completed" ? "badge-active" : j.status === "Failed" ? "badge-disabled" : "badge-warn"}">${escHtml(j.status)}</span>
                </div>
                <pre class="console" style="max-height:220px">${escHtml(j.output || (j.status === "Running" ? "Task running..." : "No output"))}</pre>
              </div>
            `
            )
            .join("");

    $("#logs-root").innerHTML = `
      <div class="card" style="margin-bottom:16px">
        <div class="card-title-row"><h2 class="card-title">Background Job Execution Logs</h2></div>
        ${jobsHtml}
      </div>
      <div class="card">
        <div class="card-title-row"><h2 class="card-title">Security &amp; Administration Audit Log (/var/lib/toolkit/audit.log)</h2></div>
        <pre class="console">${escHtml((S.audit_log || []).join("\n") || "No audit events recorded yet.")}</pre>
      </div>
    `;
  }

  /* Interactive File Browser */
  async function loadShareBrowser(shareId, subpath = "") {
    browserShare = shareId;
    browserSubpath = subpath;
    renderBrowserShell(true);
    try {
      const url =
        "/api/share?name=" +
        encodeURIComponent(shareId) +
        (subpath ? "&path=" + encodeURIComponent(subpath) : "");
      const res = await fetch(url);
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || "Unable to browse share");
      browserData = data.share;
      renderBrowserShell(false);
    } catch (err) {
      browserData = null;
      $("#browser-root").innerHTML = `<div class="banner error">${escHtml(err.message)}</div>`;
    }
  }

  function ensureBrowserLoaded() {
    if (!S.projects.length) {
      $("#browser-root").innerHTML =
        '<div class="card"><div class="empty-state">Create a project share first to browse files and POSIX ACLs.</div></div>';
      return;
    }
    if (!browserShare || !S.projects.some((p) => p.id === browserShare)) {
      loadShareBrowser(S.projects[0].id, "");
    } else if (!browserData) {
      loadShareBrowser(browserShare, browserSubpath);
    } else {
      renderBrowserShell(false);
    }
  }

  function renderBrowserShell(loading) {
    if (!S.projects.length) return;
    const shareTabs = S.projects
      .map(
        (p) =>
          `<button type="button" class="seg-btn ${p.id === browserShare ? "active" : ""}" data-select-browser-share="${escHtml(p.id)}">${escHtml(p.id)}</button>`
      )
      .join("");

    if (loading || !browserData) {
      $("#browser-root").innerHTML = `
        <div class="card">
          <div class="toolbar"><div class="segmented">${shareTabs}</div></div>
          <div class="empty-state">Loading share contents...</div>
        </div>
      `;
      return;
    }

    const parts = browserSubpath ? browserSubpath.split("/").filter(Boolean) : [];
    const upPath = parts.slice(0, -1).join("/");

    const rows =
      browserData.entries.length === 0
        ? '<tr><td colspan="4"><div class="empty-state">This folder is currently empty.</div></td></tr>'
        : browserData.entries
            .map((e) => {
              const nextRel = browserSubpath ? browserSubpath + "/" + e.name : e.name;
              return `
                <tr>
                  <td class="mono">
                    ${
                      e.type === "dir"
                        ? `<button type="button" class="link-btn mono" data-enter-sub="${escHtml(nextRel)}">📁 ${escHtml(e.name)}/</button>`
                        : `📄 ${escHtml(e.name)}`
                    }
                  </td>
                  <td class="mono">${escHtml(e.mode)}</td>
                  <td>${e.type === "dir" ? "Directory" : fmtBytes(e.size)}</td>
                  <td style="color:var(--text-secondary)">${escHtml(e.modified)}</td>
                </tr>
              `;
            })
            .join("");

    $("#browser-root").innerHTML = `
      <div class="card" style="margin-bottom:16px">
        <div class="toolbar">
          <div class="toolbar-group">
            <div class="segmented">${shareTabs}</div>
            ${
              browserSubpath
                ? `<button type="button" class="btn btn-secondary btn-sm" data-enter-sub="${escHtml(upPath)}">↑ Up One Level</button>`
                : ""
            }
          </div>
          <span class="mono" style="color:var(--text-secondary);font-size:12.5px">/storage/projects/${escHtml(browserShare)}${browserSubpath ? "/" + escHtml(browserSubpath) : ""}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Name</th><th>Permissions</th><th>Size</th><th>Modified</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      </div>
      <div class="card">
        <div class="card-title-row"><h2 class="card-title">POSIX Access Control List (getfacl)</h2></div>
        <pre class="console">${escHtml(browserData.acl || "getfacl output unavailable")}</pre>
      </div>
    `;
  }

  /* Cockpit & Docker Lab Views */
  function renderToolsViews() {
    $("#cockpit-root").innerHTML = `
      <div class="card">
        <div class="card-title-row">
          <h2 class="card-title">Cockpit Web Console (:9090)</h2>
          <span class="badge ${S.lab ? "badge-info" : "badge-active"}">${S.lab ? "Ubuntu Host Feature" : "Production"}</span>
        </div>
        <p style="color:var(--text-secondary);margin-top:0">
          Cockpit provides low-level SMART disk monitoring and systemd unit inspection on dedicated Ubuntu 24.04 servers (<span class="mono">https://127.0.0.1:9090</span>).
          All Samba RBAC, project share provisioning, and Restic recovery operations are managed directly inside this Storage Server Manager portal.
        </p>
        ${!S.lab ? '<button type="button" class="btn" data-quick-action="cockpit">Enable Cockpit Socket</button>' : ""}
      </div>
    `;

    $("#docker-lab-root").innerHTML = `
      <div class="card">
        <div class="card-title-row">
          <h2 class="card-title">Docker Lab Runtime &amp; Client Quick Reference</h2>
          <span class="badge ${S.lab ? "badge-active" : "badge-none"}">${S.lab ? "Active Container" : "Production Host"}</span>
        </div>
        <pre class="console"># Interactive CLI Admin Menu (shares lock &amp; state.json with Web Portal)
docker compose -p storage-lab exec storage storage-admin

# Test SMB3 Share Access from Host / Container
docker compose -p storage-lab exec storage smbclient //127.0.0.1/PRJ001 -U designer01

# Isolated Persistent Volumes
/storage/projects    -> Live SMB3 shares + POSIX ACLs
/var/lib/toolkit     -> state.json + audit.log + admin lock
/lab-backup          -> Encrypted Restic repository &amp; keyfile
/lab-restore         -> Isolated 0700 staging directories</pre>
      </div>
    `;
  }

  function renderAll() {
    renderChrome();
    renderDashboard();
    renderSetupViews();
    renderUsersAndMatrix();
    renderShares();
    renderVpn();
    renderBackupAndSnapshots();
    renderHealthAndLogs();
    renderToolsViews();
    if (activeView === "browser" && browserData) renderBrowserShell(false);
  }

  /* Modals */
  const backdrop = $("#modal-backdrop");
  const modalTitle = $("#modal-title");
  const modalBody = $("#modal-body");
  const modalFooter = $("#modal-footer");

  function openModal(title, bodyHtml, footerHtml, onMount) {
    closeAllPopovers();
    modalTitle.textContent = title;
    modalBody.innerHTML = bodyHtml;
    modalFooter.innerHTML = footerHtml;
    backdrop.classList.add("open");
    if (onMount) onMount(modalBody, modalFooter);
    const first = modalBody.querySelector("input:not([type='checkbox']), button");
    if (first) first.focus();
  }

  function closeModal() {
    backdrop.classList.remove("open");
  }

  function generateStrongPassword() {
    const chars = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%^&*-_=+";
    const arr = new Uint32Array(20);
    crypto.getRandomValues(arr);
    return Array.from(arr, (n) => chars[n % chars.length]).join("");
  }

  function renderCheckTiles(name, items, selectedSet) {
    if (!items.length) {
      return '<div style="font-size:12.5px;color:var(--text-muted)">No standard PRJ shares exist yet.</div>';
    }
    return (
      '<div class="check-grid">' +
      items
        .map((it) => {
          const checked = selectedSet.has(it);
          const pMeta = name === "projects" ? S.projects.find((x) => x.id === it) : null;
          return `
            <label class="check-tile ${checked ? "checked" : ""}" title="${escHtml((pMeta && pMeta.description) || "")}">
              <input type="checkbox" name="${escHtml(name)}" value="${escHtml(it)}" ${checked ? "checked" : ""}>
              <div style="min-width:0">
                <div>${escHtml(it)}</div>
                ${pMeta && (pMeta.name || pMeta.description) ? `<div style="font-size:11px;color:var(--text-secondary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${escHtml(pMeta.name || pMeta.description)}</div>` : ""}
              </div>
            </label>
          `;
        })
        .join("") +
      "</div>"
    );
  }

  function bindAccessPreview(container) {
    const update = () => {
      container.querySelectorAll(".check-tile").forEach((t) => {
        const cb = t.querySelector("input[type='checkbox']");
        t.classList.toggle("checked", Boolean(cb && cb.checked));
      });
      const roles = $$("input[name='roles']:checked", container).map((i) => i.value);
      const projs = $$("input[name='projects']:checked", container).map((i) => i.value);
      const box = container.querySelector("[data-access-preview]");
      if (!box) return;
      if (!S.projects.length) {
        box.innerHTML = '<span style="color:var(--text-muted);font-size:12px">Create shares to preview effective access.</span>';
        return;
      }
      box.innerHTML = S.projects
        .map((p) => {
          const m = computeModeJS(roles, projs, false, p.id);
          return `<span class="badge ${m === "rw" ? "badge-rw" : m === "ro" ? "badge-ro" : "badge-none"} mono">${escHtml(p.id)}: ${m.toUpperCase()}</span>`;
        })
        .join(" ");
    };
    container.addEventListener("change", update);
    update();
  }

  function showCreateUserModal() {
    const stdProjects = S.projects.map((p) => p.id).filter((id) => id !== "FINANCE" && id !== "LIBRARY");
    const vpn = S.vpn || { enabled: false, next_octet: 3, default_endpoint: "" };
    const vpnSectionHtml = vpn.enabled
      ? `
        <div class="preview-box" style="margin-top:4px">
          <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:600;color:#ffffff">
            <input type="checkbox" id="cu-vpn" checked>
            <span>Auto-create WireGuard VPN &amp; Client Onboarding Kit (.zip)</span>
          </label>
          <div id="cu-vpn-opts" style="display:grid;grid-template-columns:1fr auto;gap:8px;margin-top:10px">
            <input id="cu-vpn-host" value="${escHtml(vpn.default_endpoint || "")}" placeholder="${S.lab ? "127.0.0.1" : "office.duckdns.org"}">
            <input id="cu-vpn-octet" type="number" min="2" max="254" value="${vpn.next_octet || 3}" style="width:92px" title="Tunnel IP 10.10.10.X">
            ${
              !S.lab
                ? `<select id="cu-vpn-scope" style="grid-column:1 / -1">
                     <option value="storage">VPN Mode: Storage Only (10.10.10.1:445 — Employee)</option>
                     <option value="lan">VPN Mode: Admin Full LAN + Portal (192.168.1.0/24)</option>
                   </select>`
                : ""
            }
          </div>
        </div>
      `
      : "";
    openModal(
      "Create SMB User",
      `
        <div class="field">
          <label for="cu-user">Username</label>
          <input id="cu-user" placeholder="e.g. designer01" autocomplete="off" required>
          <span class="field-hint">Lowercase a–z, digits, underscore (max 24 chars).</span>
        </div>
        <div class="field">
          <label for="cu-pw">SMB Password (12–128 characters)</label>
          <div style="display:flex;gap:6px">
            <input id="cu-pw" type="password" style="flex:1" placeholder="Minimum 12 characters" autocomplete="new-password" required>
            <button type="button" class="btn btn-secondary btn-sm" id="cu-show">Show</button>
            <button type="button" class="btn btn-secondary btn-sm" id="cu-gen">Generate</button>
          </div>
          <span class="field-hint" id="cu-len">0 / 12+ characters</span>
        </div>
        <div class="field">
          <label>Roles</label>
          ${renderCheckTiles("roles", S.roles_catalog, new Set(["Designer"]))}
        </div>
        <div class="field">
          <label>Assigned Projects</label>
          ${renderCheckTiles("projects", stdProjects, new Set())}
        </div>
        <div class="preview-box">
          <div style="font-size:11px;font-weight:650;color:var(--text-secondary);margin-bottom:6px;text-transform:uppercase">Effective Access Preview</div>
          <div class="pill-list" data-access-preview></div>
        </div>
        ${vpnSectionHtml}
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn" id="cu-save">Create User &amp; Build Kit</button>
      `,
      (body, footer) => {
        bindAccessPreview(body);
        const pw = $("#cu-pw", body);
        const hint = $("#cu-len", body);
        const vpnCb = $("#cu-vpn", body);
        const vpnOpts = $("#cu-vpn-opts", body);
        const vpnScopeSel = $("#cu-vpn-scope", body);
        let scopeManuallyChanged = false;
        if (vpnScopeSel) {
          vpnScopeSel.addEventListener("change", () => {
            scopeManuallyChanged = true;
          });
          body.addEventListener("change", (ev) => {
            if (ev.target && ev.target.name === "roles" && !scopeManuallyChanged) {
              const checkedRoles = $$("input[name='roles']:checked", body).map((i) => i.value);
              vpnScopeSel.value = checkedRoles.some((r) => r === "System Admin" || r === "Director")
                ? "lan"
                : "storage";
            }
          });
        }
        if (vpnCb && vpnOpts) {
          vpnCb.addEventListener("change", () => {
            vpnOpts.style.display = vpnCb.checked ? "grid" : "none";
          });
        }
        const upd = () => {
          hint.textContent = pw.value.length + " chars " + (pw.value.length >= 12 ? "✓ Valid" : "(min 12)");
          hint.style.color = pw.value.length >= 12 ? "var(--green)" : "var(--text-muted)";
        };
        pw.addEventListener("input", upd);
        $("#cu-show", body).addEventListener("click", (e) => {
          const s = pw.type === "password";
          pw.type = s ? "text" : "password";
          e.currentTarget.textContent = s ? "Hide" : "Show";
        });
        $("#cu-gen", body).addEventListener("click", () => {
          pw.value = generateStrongPassword();
          pw.type = "text";
          $("#cu-show", body).textContent = "Hide";
          upd();
          copyText(pw.value);
          toast("Generated 20-char password (copied)", "info");
        });
        $("#cu-save", footer).addEventListener("click", async (e) => {
          const user = $("#cu-user", body).value.trim();
          const createdPw = pw.value;
          const roles = $$("input[name='roles']:checked", body).map((i) => i.value);
          const projects = $$("input[name='projects']:checked", body).map((i) => i.value);
          const payload = { action: "create-user", user, password: createdPw, roles, projects };
          if (vpnCb && vpnCb.checked) {
            payload.create_vpn = "1";
            payload.vpn_hostname = ($("#cu-vpn-host", body)?.value || "").trim();
            payload.vpn_octet = ($("#cu-vpn-octet", body)?.value || "").trim();
            payload.vpn_scope = ($("#cu-vpn-scope", body)?.value || "storage").trim();
          }
          await apiAction(payload, e.currentTarget);
          showClientKitModal(user, createdPw);
        });
      }
    );
  }

  function showClientKitModal(username, newlySetPassword = "") {
    const u = S.users.find((x) => x.username === username);
    if (!u) return;
    const vpn = S.vpn || { enabled: false, peers: [], next_octet: 3, default_endpoint: "" };
    const availPeers = (vpn.peers || []).filter((p) => p.has_conf);
    const matchingPeer = availPeers.find((p) => p.name === username);
    const selectedDefaultPeer = matchingPeer ? matchingPeer.name : "";
    const hasPw = Boolean(u.has_saved_password || newlySetPassword);

    const shareBadges = S.projects
      .map((p) => {
        const m = u.permissions[p.id];
        if (m !== "rw" && m !== "ro") return "";
        return `<span class="badge ${m === "rw" ? "badge-rw" : "badge-ro"} mono">${escHtml(p.id)}: ${m.toUpperCase()}</span>`;
      })
      .filter(Boolean)
      .join(" ");

    const credBanner = newlySetPassword
      ? `
        <div class="banner" style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
          <div>
            <strong>✅ User <span class="mono">${escHtml(username)}</span> is ready!</strong><br>
            <span style="font-size:12.5px">SMB password is saved inside the mount scripts — client only needs to import VPN &amp; double-click!</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" id="ck-copy-creds">📋 Copy Credentials</button>
        </div>
      `
      : "";

    const missingPwBox = !hasPw
      ? `
        <div class="banner error" style="margin-bottom:10px">
          <div style="margin-bottom:8px"><strong>Set SMB Password Once:</strong> Account <span class="mono">${escHtml(username)}</span> was created before auto-script credentials were enabled. Enter/generate its SMB password below so the mount script includes it:</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <input id="ck-pw-in" type="text" style="flex:1;min-width:180px" placeholder="12–128 char SMB password">
            <button type="button" class="btn btn-secondary btn-sm" id="ck-pw-gen">Generate</button>
            <button type="button" class="btn btn-sm" id="ck-pw-save">Save Password</button>
          </div>
        </div>
      `
      : "";

    const peerOptions = [
      ...(matchingPeer
        ? []
        : ['<option value="__none__">— Mount Scripts Only (No VPN .conf yet) —</option>']),
      ...availPeers.map(
        (p) =>
          `<option value="${escHtml(p.name)}" ${p.name === selectedDefaultPeer ? "selected" : ""}>${escHtml(p.name)}.conf (${escHtml(p.allowed_ips)} — ${p.scope === "lan" ? "Admin LAN" : "Storage Only"})</option>`
      ),
      ...(matchingPeer
        ? ['<option value="__none__">— Mount Scripts Only (Exclude VPN .conf) —</option>']
        : []),
    ].join("");

    const quickCreateVpnHtml =
      !matchingPeer && vpn.enabled
        ? `
          <div style="margin-top:8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <span style="font-size:12px;color:var(--amber)">No <span class="mono">${escHtml(username)}.conf</span> tunnel exists yet.</span>
            <button type="button" class="btn btn-secondary btn-sm" id="ck-gen-vpn">⚡ Auto-Create ${escHtml(username)}.conf Now</button>
          </div>
        `
        : "";

    openModal(
      "Client Onboarding Kit (.zip) — " + username,
      `
        ${credBanner}
        ${missingPwBox}
        <div class="field">
          <label for="ck-peer">Bundled WireGuard VPN Profile</label>
          <select id="ck-peer">${peerOptions}</select>
          ${quickCreateVpnHtml}
        </div>
        <div class="preview-box">
          <div style="font-size:11px;font-weight:650;color:var(--text-secondary);margin-bottom:6px;text-transform:uppercase">Folders Visible Inside Virtual Drive Z:\ (STORAGE)</div>
          <div class="pill-list">${shareBadges || '<span style="font-size:12.5px;color:var(--text-muted)">No folders visible yet — grant projects anytime and press F5 in Z:\\ to see them immediately!</span>'}</div>
        </div>
        <div class="preview-box" style="font-size:12.5px;color:var(--text-secondary);line-height:1.65">
          <div style="font-size:11px;font-weight:650;color:#ffffff;margin-bottom:4px;text-transform:uppercase">Included in <span class="mono">${escHtml(username)}-storage-kit.zip</span></div>
          <div>• <span class="mono">Mount-LAN-Windows.bat</span> &amp; <span class="mono">Mount-LAN-macOS.inetloc / .command</span> — Mounts 1 single virtual drive <span class="mono">Z:\</span> (<span class="mono">STORAGE</span>) over LAN without VPN</div>
          <div>• <span class="mono">Mount-VPN-Windows.bat</span> &amp; <span class="mono">Mount-VPN-macOS.inetloc / .command</span> — Mounts 1 single virtual drive <span class="mono">Z:\</span> (<span class="mono">STORAGE</span>) over VPN (<span class="mono">10.10.10.1</span>)</div>
          <div>• <span class="mono">${escHtml(selectedDefaultPeer || username)}.conf</span> (+ QR <span class="mono">.svg</span>) — WireGuard VPN config</div>
        </div>
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Close</button>
        ${
          hasPw
            ? `<a class="btn" id="ck-download-link" style="text-decoration:none" href="/api/client-kit?user=${encodeURIComponent(username)}${selectedDefaultPeer ? "&peer=" + encodeURIComponent(selectedDefaultPeer) : "&peer=__none__"}" download="${escHtml(username)}-storage-kit.zip">⬇ Download ${escHtml(username)}-storage-kit.zip</a>`
            : `<button type="button" class="btn" disabled title="Save SMB password above first">⬇ Download ${escHtml(username)}-storage-kit.zip</button>`
        }
      `,
      (body, footer) => {
        const peerSel = $("#ck-peer", body);
        const dlLink = $("#ck-download-link", footer);
        const syncHref = () => {
          if (!dlLink) return;
          const val = peerSel.value;
          dlLink.href =
            "/api/client-kit?user=" +
            encodeURIComponent(username) +
            "&peer=" +
            encodeURIComponent(val);
        };
        peerSel.addEventListener("change", syncHref);
        syncHref();

        $("#ck-pw-gen", body)?.addEventListener("click", () => {
          const inp = $("#ck-pw-in", body);
          if (inp) {
            inp.value = generateStrongPassword();
            copyText(inp.value);
            toast("Generated 20-char password (copied)", "info");
          }
        });
        $("#ck-pw-save", body)?.addEventListener("click", async (ev) => {
          const val = ($("#ck-pw-in", body)?.value || "").trim();
          await apiAction({ action: "password", user: username, password: val }, ev.currentTarget);
          showClientKitModal(username, val);
        });

        $("#ck-copy-creds", body)?.addEventListener("click", () => {
          const srv = S.lab && !vpn.enabled ? "127.0.0.1" : "10.10.10.1";
          const txt = `Storage Server: \\\\${srv}\nUsername: ${username}\nSMB Password: ${newlySetPassword}`;
          copyText(txt);
          toast("Copied credentials summary to clipboard", "info");
        });

        $("#ck-gen-vpn", body)?.addEventListener("click", async (ev) => {
          await apiAction(
            {
              action: "vpn-add",
              peer: username,
              octet: String(vpn.next_octet || 3),
              hostname: vpn.default_endpoint || (S.lab ? "127.0.0.1" : ""),
              scope: "storage",
            },
            ev.currentTarget
          );
          showClientKitModal(username, newlySetPassword);
        });
      }
    );
  }

  function showEditUserModal(username) {
    const u = S.users.find((x) => x.username === username);
    if (!u) return;
    const stdProjects = S.projects.map((p) => p.id).filter((id) => id !== "FINANCE" && id !== "LIBRARY");
    openModal(
      "Edit Access — " + u.username,
      `
        <div class="field">
          <label>Roles</label>
          ${renderCheckTiles("roles", S.roles_catalog, new Set(u.roles))}
        </div>
        <div class="field">
          <label>Assigned Standard Projects</label>
          ${renderCheckTiles("projects", stdProjects, new Set(u.projects))}
        </div>
        <div class="preview-box">
          <div style="font-size:11px;font-weight:650;color:var(--text-secondary);margin-bottom:6px;text-transform:uppercase">Effective Access After Save</div>
          <div class="pill-list" data-access-preview></div>
        </div>
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn" id="eu-save">Save Changes</button>
      `,
      (body, footer) => {
        bindAccessPreview(body);
        $("#eu-save", footer).addEventListener("click", async (e) => {
          const roles = $$("input[name='roles']:checked", body).map((i) => i.value);
          const projects = $$("input[name='projects']:checked", body).map((i) => i.value);
          await apiAction({ action: "update-user", user: u.username, roles, projects }, e.currentTarget);
          closeModal();
        });
      }
    );
  }

  function showPasswordModal(username) {
    openModal(
      "Reset SMB Password — " + username,
      `
        <div class="field">
          <label for="rp-pw">New SMB Password (12–128 characters)</label>
          <div style="display:flex;gap:6px">
            <input id="rp-pw" type="password" style="flex:1" placeholder="Enter strong password" required>
            <button type="button" class="btn btn-secondary btn-sm" id="rp-gen">Generate</button>
          </div>
        </div>
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn" id="rp-save">Update Password</button>
      `,
      (body, footer) => {
        const pw = $("#rp-pw", body);
        $("#rp-gen", body).addEventListener("click", () => {
          pw.value = generateStrongPassword();
          pw.type = "text";
          copyText(pw.value);
          toast("Generated password (copied)", "info");
        });
        $("#rp-save", footer).addEventListener("click", async (e) => {
          await apiAction({ action: "password", user: username, password: pw.value }, e.currentTarget);
          closeModal();
        });
      }
    );
  }

  function slugifyProject(str) {
    return String(str || "")
      .replace(/[đĐ]/g, "d")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .replace(/-{2,}/g, "-")
      .slice(0, 26)
      .replace(/-+$/g, "");
  }

  function showCreateProjectModal() {
    const existing = new Set(S.projects.map((p) => p.id));
    openModal(
      "Create Project Share",
      `
        <div class="field">
          <label for="cp-type">Share Type</label>
          <select id="cp-type">
            <option value="standard">Standard Project (Slug ID, e.g. nam-an)</option>
            <option value="FINANCE" ${existing.has("FINANCE") ? "disabled" : ""}>FINANCE — Accounting &amp; Director Share ${existing.has("FINANCE") ? "(Already exists)" : ""}</option>
            <option value="LIBRARY" ${existing.has("LIBRARY") ? "disabled" : ""}>LIBRARY — Shared Read-Only Reference ${existing.has("LIBRARY") ? "(Already exists)" : ""}</option>
          </select>
        </div>
        <div class="field">
          <label for="cp-name">Project Name</label>
          <input id="cp-name" maxlength="80" placeholder="e.g. Nam An, Biệt thự Thảo Điền" required>
        </div>
        <div class="field" id="cp-id-wrap">
          <label for="cp-id">Project ID (Slug)</label>
          <input id="cp-id" class="mono" placeholder="Auto-generated from name (e.g. nam-an)" required>
          <span class="field-hint">Folder name inside <span class="mono">Z:\</span> (<span class="mono">2–26</span> chars: <span class="mono">a-z</span>, <span class="mono">0-9</span>, <span class="mono">-</span>).</span>
        </div>
        <div class="field">
          <label for="cp-desc">Description</label>
          <input id="cp-desc" maxlength="160" placeholder="e.g. Chủ đầu tư Anh Nam — Thiết kế kiến trúc &amp; Kết cấu">
          <span class="field-hint">Displayed on Share Cards, Dashboard, User Matrix, and SMB comments.</span>
        </div>
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn" id="cp-save">Create Project</button>
      `,
      (body, footer) => {
        const typeSel = $("#cp-type", body);
        const idWrap = $("#cp-id-wrap", body);
        const idInput = $("#cp-id", body);
        const nameInput = $("#cp-name", body);
        const descInput = $("#cp-desc", body);
        let customSlugEdited = false;

        idInput.addEventListener("input", () => {
          customSlugEdited = idInput.value.trim().length > 0;
        });

        nameInput.addEventListener("input", () => {
          if (typeSel.value === "standard" && !customSlugEdited) {
            idInput.value = slugifyProject(nameInput.value);
          }
        });

        typeSel.addEventListener("change", () => {
          if (typeSel.value === "standard") {
            idWrap.style.display = "flex";
            if (!customSlugEdited) {
              idInput.value = slugifyProject(nameInput.value);
            }
          } else {
            idWrap.style.display = "none";
            idInput.value = typeSel.value;
            if (!nameInput.value) {
              nameInput.value = typeSel.value === "FINANCE" ? "Kế toán & Tài chính" : "Thư viện Dùng chung";
            }
            if (!descInput.value) {
              descInput.value =
                typeSel.value === "FINANCE"
                  ? "Hồ sơ tài chính, hợp đồng & chứng từ nội bộ"
                  : "Tài liệu tham khảo, vật liệu & model 3D dùng chung";
            }
          }
        });
        $("#cp-save", footer).addEventListener("click", async (e) => {
          const name = nameInput.value.trim();
          const project =
            typeSel.value === "standard"
              ? idInput.value.trim() || slugifyProject(name)
              : typeSel.value;
          const description = descInput.value.trim();
          await apiAction({ action: "project", project, name, description }, e.currentTarget);
          closeModal();
        });
      }
    );
  }

  function showEditProjectModal(shareId) {
    const p = S.projects.find((x) => x.id === shareId);
    if (!p) return;
    openModal(
      "Edit Project — " + p.id,
      `
        <div class="field">
          <label for="ep-name">Project Name</label>
          <input id="ep-name" maxlength="80" value="${escHtml(p.name || "")}" placeholder="e.g. Biệt thự Thảo Điền">
        </div>
        <div class="field">
          <label for="ep-desc">Description</label>
          <input id="ep-desc" maxlength="160" value="${escHtml(p.description || "")}" placeholder="e.g. Chủ đầu tư Anh Nam — Thiết kế kiến trúc &amp; Kết cấu">
        </div>
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn" id="ep-save">Save Changes</button>
      `,
      (body, footer) => {
        const nameInput = $("#ep-name", body);
        const descInput = $("#ep-desc", body);
        $("#ep-save", footer).addEventListener("click", async (e) => {
          await apiAction(
            {
              action: "update-project",
              project: p.id,
              name: nameInput.value.trim(),
              description: descInput.value.trim(),
            },
            e.currentTarget
          );
          closeModal();
        });
      }
    );
  }

  function showDeleteProjectModal(shareId) {
    openModal(
      "Delete Empty Project — " + shareId,
      `
        <div class="banner error">
          Confirm deleting empty share <strong class="mono">${escHtml(shareId)}</strong> (<span class="mono">0 items</span>).
          This removes <span class="mono">/storage/projects/${escHtml(shareId)}</span>, its Samba share definition, and unassigns it from users. Non-empty shares are strictly blocked from deletion.
        </div>
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn btn-danger" id="dp-save">Delete Empty Share</button>
      `,
      (_body, footer) => {
        $("#dp-save", footer).addEventListener("click", async (e) => {
          await apiAction({ action: "delete-project", project: shareId, confirm: shareId }, e.currentTarget);
          closeModal();
        });
      }
    );
  }

  function showInitRepoModal() {
    openModal(
      "Initialize Encrypted Restic Repository",
      `
        <div class="banner">Target: <strong class="mono">${backupTarget === "drive" ? "rclone:labdrive:storage-backup-lab" : "/lab-backup/repository"}</strong></div>
        <div class="field">
          <label for="ir-c">Type <span class="mono">INIT</span> to confirm</label>
          <input id="ir-c" placeholder="INIT" autocomplete="off" required>
        </div>
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn" id="ir-save">Initialize</button>
      `,
      (body, footer) => {
        $("#ir-save", footer).addEventListener("click", async (e) => {
          await apiAction({ action: "lab-init", target: backupTarget, confirm: $("#ir-c", body).value.trim() }, e.currentTarget);
          closeModal();
        });
      }
    );
  }

  function showRestoreModal(snapId) {
    openModal(
      "Staged Snapshot Restore",
      `
        <div class="banner">Files are restored safely into an isolated <span class="mono">0700</span> directory under <span class="mono">${S.lab ? "/lab-restore" : "/var/tmp"}</span> without overwriting live shares.</div>
        <div class="field">
          <label for="rs-id">Snapshot ID</label>
          <input id="rs-id" class="mono" value="${escHtml(snapId || "latest")}" required>
        </div>
        <div class="field">
          <label for="rs-c">Type <span class="mono">RESTORE</span> to confirm</label>
          <input id="rs-c" placeholder="RESTORE" autocomplete="off" required>
        </div>
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn" id="rs-save">Start Restore</button>
      `,
      (body, footer) => {
        $("#rs-save", footer).addEventListener("click", async (e) => {
          await apiAction(
            {
              action: "restore",
              target: S.lab ? backupTarget : "",
              snapshot: $("#rs-id", body).value.trim(),
              confirm: $("#rs-c", body).value.trim(),
            },
            e.currentTarget
          );
          closeModal();
        });
      }
    );
  }

  function showDisableModal(username) {
    openModal(
      "Disable User — " + username,
      `<div class="banner error">Disabling <strong>${escHtml(username)}</strong> locks their Samba credentials, removes share group access, and terminates active SMB sessions immediately.</div>`,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn btn-danger" id="du-save">Disable User</button>
      `,
      (_b, footer) => {
        $("#du-save", footer).addEventListener("click", async (e) => {
          await apiAction({ action: "status", user: username, change: "Disable" }, e.currentTarget);
          closeModal();
        });
      }
    );
  }

  async function showVpnConfigModal(peerName, scopeChanged = false) {
    openModal(
      "WireGuard Client Config — " + peerName,
      '<div class="empty-state">Loading client tunnel configuration...</div>',
      '<button type="button" class="btn btn-secondary" data-close-modal>Close</button>'
    );
    try {
      const res = await fetch("/api/vpn-config?peer=" + encodeURIComponent(peerName));
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || "Unable to read config");
      const qrBlock = data.qr_data_uri
        ? `<div style="display:flex;flex-direction:column;align-items:center;gap:8px;padding:14px;background:#ffffff;border-radius:10px;align-self:center">
             <img src="${escHtml(data.qr_data_uri)}" alt="WireGuard QR Code" style="width:220px;height:220px;display:block">
             <span style="font-size:12px;font-weight:600;color:#0f172a">Scan in WireGuard Mobile App (iOS / Android)</span>
           </div>`
        : "";
      const allowedMatch = data.config.match(/^AllowedIPs\s*=\s*(.+)$/m);
      const allowedText = allowedMatch ? allowedMatch[1].trim() : "10.10.10.1/32";
      const rescanWarn = scopeChanged
        ? `<div class="banner error" style="margin-bottom:10px">
             <strong>⚠️ Bắt buộc cập nhật trên thiết bị Client:</strong> WireGuard không tự đồng bộ <span class="mono">AllowedIPs</span> từ server về máy khách. Hãy <strong>xoá tunnel cũ và Quét lại mã QR (hoặc tải lại file <span class="mono">${escHtml(peerName)}.conf</span>)</strong> để thiết bị định tuyến <span class="mono">${escHtml(allowedText)}</span>!
           </div>`
        : "";
      modalBody.innerHTML = `
        ${rescanWarn}
        <div class="banner">
          Split-tunnel profile (<span class="mono">AllowedIPs = ${escHtml(allowedText)}</span>). Scan the QR code on mobile or download <span class="mono">${escHtml(peerName)}.conf</span> for PC/Mac.
        </div>
        ${qrBlock}
        <pre class="console" id="vpn-conf-pre">${escHtml(data.config)}</pre>
      `;
      modalFooter.innerHTML = `
        <button type="button" class="btn btn-secondary" data-close-modal>Close</button>
        <button type="button" class="btn btn-secondary" id="vpn-copy-conf">Copy .conf</button>
        <a class="btn" style="text-decoration:none" href="/api/vpn-config?peer=${encodeURIComponent(peerName)}&download=1" download="${escHtml(peerName)}.conf">⬇ Download .conf</a>
      `;
      $("#vpn-copy-conf", modalFooter).addEventListener("click", () => {
        copyText(data.config);
        toast("Copied WireGuard config to clipboard", "info");
      });
    } catch (err) {
      modalBody.innerHTML = `<div class="banner error">${escHtml(err.message)}</div>`;
    }
  }

  function showRevokePeerModal(peerName) {
    openModal(
      "Revoke WireGuard Peer — " + peerName,
      `
        <div class="banner error">
          Revoking <strong>${escHtml(peerName)}</strong> immediately removes its public key from <span class="mono">wg0</span> and deletes <span class="mono">${escHtml(peerName)}.conf</span>.
        </div>
        <div class="field">
          <label for="rv-c">Type <span class="mono">REVOKE</span> to confirm</label>
          <input id="rv-c" placeholder="REVOKE" autocomplete="off" required>
        </div>
      `,
      `
        <button type="button" class="btn btn-secondary" data-close-modal>Cancel</button>
        <button type="button" class="btn btn-danger" id="rv-save">Revoke Peer</button>
      `,
      (body, footer) => {
        $("#rv-save", footer).addEventListener("click", async (e) => {
          await apiAction(
            { action: "vpn-revoke", peer: peerName, confirm: $("#rv-c", body).value.trim() },
            e.currentTarget
          );
          closeModal();
        });
      }
    );
  }

  /* Global Click & Keyboard Delegation */
  document.addEventListener("click", async (ev) => {
    const popBtn = ev.target.closest("#btn-actions-menu, #btn-notifications, #btn-profile-menu");
    if (popBtn) {
      const map = {
        "btn-actions-menu": "#popover-actions",
        "btn-notifications": "#popover-notifications",
        "btn-profile-menu": "#popover-profile",
      };
      const targetPop = $(map[popBtn.id]);
      const wasOpen = targetPop.classList.contains("open");
      closeAllPopovers();
      if (!wasOpen) targetPop.classList.add("open");
      return;
    }

    if (!ev.target.closest(".popover-menu")) {
      closeAllPopovers();
    }

    if (ev.target === backdrop) {
      closeModal();
      return;
    }

    const el = ev.target.closest(
      "button, [data-nav], [data-browse-share], [data-open-modal], [data-quick-action]"
    );
    if (!el) return;

    if (el.hasAttribute("data-close-modal")) {
      closeModal();
      return;
    }
    if (el.dataset.browseShare) {
      navigate("browser");
      loadShareBrowser(el.dataset.browseShare, "");
      return;
    }
    if (el.dataset.selectBrowserShare) {
      loadShareBrowser(el.dataset.selectBrowserShare, "");
      return;
    }
    if (el.dataset.enterSub !== undefined) {
      loadShareBrowser(browserShare, el.dataset.enterSub);
      return;
    }
    if (el.dataset.nav) {
      navigate(el.dataset.nav);
      return;
    }
    if (el.dataset.openModal === "create-user") {
      showCreateUserModal();
      return;
    }
    if (el.dataset.openModal === "create-project") {
      showCreateProjectModal();
      return;
    }
    if (el.dataset.kitUser) {
      showClientKitModal(el.dataset.kitUser);
      return;
    }
    if (el.dataset.editUser) {
      showEditUserModal(el.dataset.editUser);
      return;
    }
    if (el.dataset.pwUser) {
      showPasswordModal(el.dataset.pwUser);
      return;
    }
    if (el.dataset.toggleUser) {
      if (el.dataset.disabled === "1") {
        await apiAction({ action: "status", user: el.dataset.toggleUser, change: "Enable" }, el);
      } else {
        showDisableModal(el.dataset.toggleUser);
      }
      return;
    }
    if (el.dataset.fixAcl) {
      await apiAction({ action: "fix-permissions", project: el.dataset.fixAcl }, el);
      return;
    }
    if (el.dataset.editShare) {
      showEditProjectModal(el.dataset.editShare);
      return;
    }
    if (el.dataset.deleteShare) {
      showDeleteProjectModal(el.dataset.deleteShare);
      return;
    }
    if (el.dataset.copy) {
      copyText(el.dataset.copy);
      toast("Copied: " + el.dataset.copy, "info");
      return;
    }
    if (el.dataset.userFilter) {
      userStatusFilter = el.dataset.userFilter;
      renderUsersAndMatrix();
      return;
    }
    if (el.dataset.backupTarget) {
      backupTarget = el.dataset.backupTarget;
      renderBackupAndSnapshots();
      return;
    }
    if (el.dataset.restoreSnap) {
      showRestoreModal(el.dataset.restoreSnap);
      return;
    }
    if (el.id === "btn-lab-init") {
      showInitRepoModal();
      return;
    }
    if (el.id === "btn-restore-latest") {
      showRestoreModal("latest");
      return;
    }
    if (el.id === "act-backup-now") {
      if (S.lab) {
        const st = S.backup.status || {};
        if (!st.local_initialized && backupTarget === "local") {
          navigate("backup");
          showInitRepoModal();
          return;
        }
        await apiAction({ action: "lab-backup", target: backupTarget });
      } else {
        await apiAction({ action: "backup" });
      }
      return;
    }
    if (el.id === "btn-load-snapshots" || el.id === "btn-load-snapshots-2") {
      el.disabled = true;
      try {
        const res = await fetch("/api/snapshots?target=" + encodeURIComponent(S.lab ? backupTarget : "local"));
        const data = await res.json();
        if (!res.ok || !data.ok) throw new Error(data.error || "Unable to load snapshots");
        if (backupTarget === "local") S.backup.local_snapshots = data.snapshots;
        else S._driveSnapshots = data.snapshots;
        renderBackupAndSnapshots();
        toast("Loaded " + data.snapshots.length + " snapshot(s)", "info");
      } catch (err) {
        toast(err.message, "error");
      } finally {
        el.disabled = false;
      }
      return;
    }
    if (el.id === "menu-refresh-telemetry" || el.id === "btn-refresh-vpn") {
      await refreshState(false);
      return;
    }
    if (el.dataset.vpnConf) {
      showVpnConfigModal(el.dataset.vpnConf);
      return;
    }
    if (el.dataset.vpnRevoke) {
      showRevokePeerModal(el.dataset.vpnRevoke);
      return;
    }
    if (el.dataset.vpnSwitch) {
      await apiAction({ action: "vpn-activate-client", peer: el.dataset.vpnSwitch }, el);
      setTimeout(() => refreshState(true), 2200);
      return;
    }
    if (el.dataset.vpnScopePeer) {
      const peer = el.dataset.vpnScopePeer;
      await apiAction(
        {
          action: "vpn-set-scope",
          peer,
          scope: el.dataset.vpnNextScope,
        },
        el
      );
      showVpnConfigModal(peer, true);
      return;
    }
    if (el.dataset.quickAction) {
      const act = el.dataset.quickAction;
      const payload = { action: act };
      if (act === "teamviewer") {
        if (!window.confirm("Install TeamViewer Host for remote administration? Business use requires a commercial license. Continue?")) return;
        payload.confirm = "INSTALL";
      }
      if (["lab-backup", "check", "snapshots"].includes(act) && S.lab) {
        payload.target = backupTarget;
      }
      if (act === "health") navigate("health");
      await apiAction(payload, el);
    }
  });

  $("#user-search-input")?.addEventListener("input", (e) => {
    userSearch = e.target.value;
    renderUsersAndMatrix();
  });

  $("#share-search-input")?.addEventListener("input", (e) => {
    shareSearch = e.target.value;
    renderShares();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeAllPopovers();
      if (backdrop.classList.contains("open")) closeModal();
      return;
    }
    const tag = (document.activeElement && document.activeElement.tagName) || "";
    if (["INPUT", "SELECT", "TEXTAREA"].includes(tag)) return;
    if (e.key === "/" && activeView === "users") {
      e.preventDefault();
      $("#user-search-input")?.focus();
    } else if (e.key === "r" || e.key === "R") {
      refreshState(false);
    }
  });

  navigate(activeView);
  renderAll();
  syncJobPoller();
})();
