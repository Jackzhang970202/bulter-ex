/* KnowLens digital-employee workbench: tasks, skills, connectors, automation. */
(function () {
  "use strict";

  const API = "/api/orchestrator";
  const USER = "u_admin";
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));

  const state = {
    page: "tasks",
    project: "",
    projects: [],
    tickets: [],
    ticketSig: "",
    current: null,
    detail: null,
    detailSig: "",
    loadingTicket: "",
    filter: "",
    search: "",
    counts: {},
    skills: [],
    selectedSkills: new Set(),
    attachments: [],
    workspace: "",
    workspaces: [],
    spaces: [],
    agents: [],
    experts: [],
    connectors: [],
    triggers: [],
    models: [],
    mode: "craft",
    model: "",
    agent: "",
    space: "",
    approval: "auto",
    resultTab: "artifacts",
    preview: null,
    previewText: "",
    files: [],
    pendingGoal: null,
    pendingReply: null,
    sending: false,
    waitDrafts: {},
    settledWaits: new Set(),
    seenWaits: {},
    knownArtifacts: {},
    runOpen: {},
    openTools: new Set(),
    activeSince: 0,
    lastDetailAt: 0,
    lastListAt: 0,
    timer: null,
    ticking: false,
    paletteItems: [],
    paletteIndex: 0,
    dialogResolve: null,
    uploadCount: 0,
  };

  const STATUS = {
    queued: "排队中", working: "进行中", waiting: "等待你",
    review: "待验收", done: "已完成", failed: "失败", cancelled: "已停止",
  };
  const ACTIVE = ["queued", "working", "waiting"];
  const TODO = ["waiting", "review"];
  const MODE_DESC = {
    ask: "只读问答，不改文件",
    craft: "直接执行并交付结果",
    plan: "先给计划，确认后执行",
  };
  const TOOL_LABELS = {
    file_read: "读取文件", file_write: "写入文件", file_edit: "修改文件",
    glob: "查找文件", grep: "搜索内容", artifact_write: "保存产物",
    office_write: "生成文档", knowledge_read: "检索资料", excel_ask: "Excel 问数",
    model_probe: "探测模型", agents_list: "查看智能体",
    schedules_list: "查看计划", schedule_create: "创建计划",
    workflow_run: "运行工作流", ask_user: "询问你", plan_write: "提交计划",
    skill: "加载技能", session_events: "读取事件", web_fetch: "抓取网页",
    web_search: "搜索网页", python: "运行代码", calculator: "计算器",
    office_read: "读取办公文档", image_read: "读取图片", http_request: "请求接口",
    current_time: "获取时间", read_file: "读取文件", write_file: "写入文件",
    list_files: "列出文件", shell: "执行命令", bash: "执行命令",
    todo_write: "更新待办", knowledge_search: "检索资料", call_agent: "调用智能体",
    file_edit: "修改文件", artifact_write: "保存产物",
  };

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  async function api(path, opts) {
    const res = await fetch(path, Object.assign({
      headers: { "Content-Type": "application/json", "X-User-Id": USER },
    }, opts || {}));
    if (!res.ok) {
      let msg = "HTTP " + res.status;
      try { const body = await res.json(); msg = body.detail || msg; } catch (e) {}
      throw new Error(msg);
    }
    return res.json();
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function statusLabel(s) { return STATUS[s] || s || "未知"; }
  function fmtMs(ms) {
    const value = Number(ms) || 0;
    if (value < 1000) return Math.round(value) + " ms";
    if (value < 60000) return (value / 1000).toFixed(1) + " s";
    return (value / 60000).toFixed(1) + " min";
  }
  function fmtDur(ms) {
    const value = Math.max(0, Number(ms) || 0);
    if (value < 60000) return Math.round(value / 1000) + "s";
    const m = Math.floor(value / 60000);
    return m + "m " + String(Math.round((value % 60000) / 1000)).padStart(2, "0") + "s";
  }
  function fmtBytes(bytes) {
    const n = Number(bytes) || 0;
    if (n < 1024) return n + " B";
    if (n < 1024 * 1024) return Math.max(1, Math.round(n / 1024)) + " KB";
    return (n / 1024 / 1024).toFixed(1) + " MB";
  }
  function parseTime(value) {
    if (!value) return null;
    const text = String(value);
    const date = new Date(text.includes("T") ? text : text.replace(" ", "T"));
    return isNaN(date.getTime()) ? null : date;
  }
  function shortTime(value) {
    const date = parseTime(value);
    if (!date) return "";
    return String(date.getHours()).padStart(2, "0") + ":" +
      String(date.getMinutes()).padStart(2, "0");
  }
  function relativeTime(value) {
    const date = parseTime(value);
    if (!date) return "";
    const diff = Date.now() - date.getTime();
    if (diff < 60000) return "刚刚";
    if (diff < 3600000) return Math.floor(diff / 60000) + " 分钟前";
    const today = new Date();
    const sameDay = date.toDateString() === today.toDateString();
    if (sameDay) return shortTime(value);
    const yesterday = new Date(today.getTime() - 86400000);
    if (date.toDateString() === yesterday.toDateString()) return "昨天";
    return (date.getMonth() + 1) + "/" + date.getDate();
  }
  function dayGroup(value) {
    const date = parseTime(value);
    if (!date) return "更早";
    const today = new Date();
    if (date.toDateString() === today.toDateString()) return "今天";
    const yesterday = new Date(today.getTime() - 86400000);
    if (date.toDateString() === yesterday.toDateString()) return "昨天";
    return "更早";
  }
  function toolLabel(name) { return TOOL_LABELS[name] || name || "工具"; }

  function fileExt(name) {
    const value = String(name || "").split("?").pop();
    const idx = value.lastIndexOf(".");
    return idx < 0 ? "" : value.slice(idx + 1).toLowerCase();
  }
  function fileGlyph(name, kind) {
    const ext = fileExt(name) || String(kind || "").toLowerCase();
    if (["docx", "doc"].includes(ext)) return "W";
    if (["xlsx", "xls", "csv"].includes(ext)) return "X";
    if (["pptx", "ppt"].includes(ext)) return "P";
    if (ext === "pdf") return "P";
    if (["md", "markdown"].includes(ext)) return "M";
    if (["png", "jpg", "jpeg", "webp", "gif", "svg"].includes(ext)) return "I";
    if (["zip", "rar", "7z"].includes(ext)) return "Z";
    if (["json", "js", "py", "ts", "html", "css", "sh", "yaml", "yml"].includes(ext)) return "‹›";
    return "T";
  }
  function isImage(name, kind) {
    return ["png", "jpg", "jpeg", "webp", "gif", "svg"]
      .includes(fileExt(name) || String(kind || "").toLowerCase());
  }

  /* ── feedback ── */
  function toast(message, type, actionText, actionFn) {
    const wrap = $("#toasts");
    if (!wrap) return;
    const kind = type || "info";
    const node = el("div", "toast " + kind);
    const icon = el("span", "ti", kind === "ok" ? "✓" : kind === "err" ? "!" : "·");
    node.appendChild(icon);
    const text = el("div", "tx", message);
    node.appendChild(text);
    if (actionText && actionFn) {
      const act = el("button", "toast-act", actionText);
      act.onclick = () => { actionFn(); dismiss(); };
      node.appendChild(act);
    }
    const close = el("button", "tc", "×");
    node.appendChild(close);
    const bar = el("span", "bar");
    const duration = kind === "err" ? 6000 : 3400;
    bar.style.animationDuration = duration + "ms";
    node.appendChild(bar);
    wrap.appendChild(node);
    let gone = false;
    const dismiss = () => {
      if (gone) return;
      gone = true;
      node.classList.add("leaving");
      setTimeout(() => node.remove(), 200);
    };
    close.onclick = dismiss;
    setTimeout(dismiss, duration);
  }

  function confirmDialog(opts) {
    const options = opts || {};
    return new Promise((resolve) => {
      const root = $("#dialog");
      $("#dialog-title").textContent = options.title || "确认操作";
      $("#dialog-body").textContent = options.body || "";
      const ok = $("#dialog-ok");
      const cancel = $("#dialog-cancel");
      ok.textContent = options.ok || "确定";
      ok.classList.toggle("danger", !!options.danger);
      ok.classList.toggle("primary", !options.danger);
      root.classList.remove("hidden");
      if (state.dialogResolve) state.dialogResolve(false);
      state.dialogResolve = resolve;
      const finish = (value) => {
        root.classList.add("hidden");
        document.removeEventListener("keydown", onKey);
        const fn = state.dialogResolve;
        state.dialogResolve = null;
        if (fn) fn(value);
      };
      const onKey = (event) => {
        if (event.key === "Escape") { event.preventDefault(); finish(false); }
        if (event.key === "Enter") { event.preventDefault(); finish(true); }
      };
      ok.onclick = () => finish(true);
      cancel.onclick = () => finish(false);
      root.onclick = (event) => { if (event.target === root) finish(false); };
      document.addEventListener("keydown", onKey);
      setTimeout(() => ok.focus(), 30);
    });
  }

  async function busy(button, fn) {
    if (!button) return fn();
    button.classList.add("loading");
    button.disabled = true;
    try { return await fn(); }
    finally {
      button.classList.remove("loading");
      button.disabled = false;
    }
  }

  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); return true; }
    catch (e) {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.cssText = "position:fixed;opacity:0";
      document.body.appendChild(area);
      area.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (err) {}
      area.remove();
      return ok;
    }
  }

  function setText(selector, text) {
    const node = $(selector);
    if (node) node.textContent = text;
  }

  /* ── markdown ── */
  const MD_TAGS = new Set(["P", "BR", "STRONG", "EM", "DEL", "CODE", "PRE",
    "UL", "OL", "LI", "H1", "H2", "H3", "H4", "BLOCKQUOTE", "HR", "A",
    "TABLE", "THEAD", "TBODY", "TR", "TH", "TD", "SPAN"]);

  function sanitizeHtml(html) {
    const template = document.createElement("template");
    template.innerHTML = html;
    const walk = (node) => {
      Array.from(node.childNodes).forEach((child) => {
        if (child.nodeType === 3) return;
        if (child.nodeType !== 1) { child.remove(); return; }
        if (!MD_TAGS.has(child.tagName)) {
          while (child.firstChild) node.insertBefore(child.firstChild, child);
          child.remove();
          return;
        }
        Array.from(child.attributes).forEach((attr) => {
          const safeHref = child.tagName === "A" && attr.name === "href" &&
            /^https?:\/\//i.test(attr.value);
          if (!safeHref) child.removeAttribute(attr.name);
        });
        if (child.tagName === "A") {
          child.target = "_blank";
          child.rel = "noopener noreferrer";
        }
        walk(child);
      });
    };
    walk(template.content);
    return template.content;
  }

  function renderMarkdown(container, text) {
    container.innerHTML = "";
    if (window.marked) {
      container.appendChild(sanitizeHtml(window.marked.parse(text || "", {
        gfm: true, breaks: true,
      })));
    } else {
      container.textContent = text || "";
    }
  }

  /* ── tickets list ── */
  async function loadTickets(silent) {
    try {
      const out = await api(API + "/tickets?limit=100" +
        (state.project ? "&project_id=" + encodeURIComponent(state.project) : ""));
      const items = out.items || [];
      const sig = items.map((t) => [t.id, t.status, t.title, t.progress,
        t.updated_at].join("~")).join("|") + "::" + JSON.stringify(out.counts || {});
      state.tickets = items;
      state.counts = out.counts || {};
      state.lastListAt = Date.now();
      if (sig !== state.ticketSig) {
        state.ticketSig = sig;
        renderTickets();
      }
    } catch (err) {
      if (!silent) toast("加载任务失败：" + err.message, "err");
    }
  }

  function filteredTickets() {
    const query = state.search.trim().toLowerCase();
    return state.tickets.filter((ticket) => {
      if (state.filter === "todo" && !TODO.includes(ticket.status)) return false;
      if (state.filter === "active" && !ACTIVE.includes(ticket.status)) return false;
      if (state.filter === "done" && ticket.status !== "done") return false;
      if (state.filter === "failed" && !["failed", "cancelled"].includes(ticket.status)) return false;
      if (query) {
        const hay = [ticket.title, ticket.goal, ticket.progress].join(" ").toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }

  function renderTicketSkeleton() {
    const box = $("#ticket-list");
    box.innerHTML = "";
    for (let i = 0; i < 5; i += 1) {
      const row = el("div", "ticket sk-row");
      row.appendChild(el("div", "sk sk-line", ""));
      row.firstChild.style.width = (62 + i * 7) + "%";
      row.appendChild(el("div", "sk sk-line", ""));
      row.lastChild.style.width = "38%";
      row.lastChild.style.height = "8px";
      row.lastChild.style.marginTop = "3px";
      box.appendChild(row);
    }
  }

  function renderTickets() {
    const project = state.projects.find((row) => row.id === state.project);
    setText("#task-side .side-label", project ? "项目 · " + project.name : "最近任务");
    $("#project-clear").classList.toggle("hidden", !state.project);
    const box = $("#ticket-list");
    const scrollTop = box.scrollTop;
    box.innerHTML = "";
    const rows = filteredTickets();
    if (!rows.length) {
      const empty = el("div", "ticket-empty");
      if (state.search || state.filter) {
        empty.appendChild(el("b", "", "没有匹配的任务"));
        empty.appendChild(document.createTextNode("换个关键词或筛选条件"));
      } else {
        empty.appendChild(el("b", "", "还没有任务"));
        empty.appendChild(document.createTextNode("在下面描述你要交付的结果"));
      }
      box.appendChild(empty);
    } else {
      const groups = { "今天": [], "昨天": [], "更早": [] };
      rows.forEach((ticket) => {
        groups[dayGroup(ticket.updated_at || ticket.created_at)].push(ticket);
      });
      ["今天", "昨天", "更早"].forEach((label) => {
        if (!groups[label].length) return;
        box.appendChild(el("div", "ticket-group", label));
        groups[label].forEach((ticket) => box.appendChild(ticketRow(ticket)));
      });
    }
    box.scrollTop = scrollTop;
    const counts = state.counts || {};
    const map = {
      "": counts.total,
      todo: (counts.waiting || 0) + (counts.review || 0),
      active: (counts.queued || 0) + (counts.working || 0),
      done: counts.done || 0,
      failed: (counts.failed || 0) + (counts.cancelled || 0),
    };
    $$('#filters .filter[data-status]').forEach((node) => {
      const n = node.querySelector(".n") || node.appendChild(el("span", "n"));
      n.textContent = map[node.dataset.status] || "";
    });
  }

  function ticketRow(ticket) {
    const button = el("button", "ticket" +
      (state.current && state.current.id === ticket.id ? " active" : ""));
    button.title = ticket.title || ticket.goal || "";
    button.appendChild(el("div", "t", ticket.title || ticket.goal));
    const meta = el("div", "m");
    meta.appendChild(el("span", "dot " + (ticket.status || "")));
    meta.appendChild(el("span", "", statusLabel(ticket.status)));
    if (TODO.includes(ticket.status)) meta.appendChild(el("span", "flag", "待你处理"));
    meta.appendChild(el("span", "ago", relativeTime(ticket.updated_at || ticket.created_at)));
    button.appendChild(meta);
    button.onclick = () => {
      $("#app").classList.remove("mobile-board");
      switchPage("tasks");
      openTicket(ticket.id);
    };
    return button;
  }

  /* ── ticket detail ── */
  function detailSignature(detail) {
    if (!detail) return "";
    const ticket = detail.ticket || {};
    return [ticket.status, ticket.output, ticket.error, ticket.updated_at,
      ticket.attempts, (detail.harness_events || []).length,
      (detail.artifacts || []).length, (detail.workspace || []).length,
      (detail.changes || []).length].join("|");
  }

  function showDetailSkeleton() {
    const box = $("#detail");
    box.innerHTML = "";
    const wrap = el("div", "detail-skeleton");
    wrap.appendChild(el("div", "sk sk-bubble"));
    for (let i = 0; i < 2; i += 1) wrap.appendChild(el("div", "sk sk-card"));
    wrap.appendChild(el("div", "sk sk-text"));
    wrap.lastChild.style.width = "64%";
    box.appendChild(wrap);
  }

  async function openTicket(id) {
    if (!id) return;
    if (state.loadingTicket === id) return;
    state.loadingTicket = id;
    closeMenus();
    const slow = setTimeout(() => {
      if (state.loadingTicket === id) showDetailSkeleton();
    }, 180);
    try {
      const detail = await api(API + "/tickets/" + id);
      clearTimeout(slow);
      if (state.loadingTicket !== id) return;
      state.loadingTicket = "";
      state.current = detail.ticket;
      state.detail = detail;
      state.detailSig = detailSignature(detail);
      state.lastDetailAt = Date.now();
      state.mode = detail.ticket.mode || "craft";
      state.approval = detail.ticket.approval_mode || "auto";
      state.model = detail.ticket.model || "";
      state.agent = detail.ticket.agent_id || "";
      state.space = detail.ticket.space_id || "";
      state.selectedSkills = new Set(detail.ticket.skill_ids || []);
      state.attachments = [];
      state.workspace = detail.ticket.workspace || "";
      state.preview = null;
      state.previewText = "";
      state.settledWaits = new Set();
      state.activeSince = ACTIVE.includes(detail.ticket.status) ? Date.now() : 0;
      state.knownArtifacts[id] = new Set((detail.artifacts || []).map((a) => a.id));
      state.seenWaits[id] = new Set(pendingWaits(detail.harness_events || [])
        .map((wait) => wait.kind + ":" + (wait.approval_id || wait.question_id)));
      resetPreviewBox();
      renderDetail({ stick: true });
      renderFiles(detail);
      renderTickets();
      syncComposer();
      updateActions();
      setResultTab("artifacts");
      if (detail.ticket.status === "waiting") {
        requestAnimationFrame(() => {
          const target = $(".plan-card") || $(".wait-card");
          if (target) target.scrollIntoView({ block: "center", behavior: "smooth" });
        });
      }
    } catch (err) {
      clearTimeout(slow);
      state.loadingTicket = "";
      toast("打开任务失败：" + err.message, "err");
    }
  }

  function updateActions() {
    const status = state.current ? state.current.status : "";
    const readOnly = isReadOnly();
    const accept = $("#btn-accept");
    accept.classList.toggle("hidden", readOnly || status !== "review");
    accept.classList.toggle("primary", !readOnly && status === "review");
    $("#btn-retry").classList.toggle("hidden",
      readOnly || !["failed", "cancelled"].includes(status));
    $("#btn-stop").classList.toggle("hidden",
      readOnly || !ACTIVE.includes(status));
  }

  function renderDetail(opts) {
    const options = opts || {};
    const box = $("#detail");
    if (!state.current) {
      if (state.pendingGoal) renderPending();
      else renderWelcome();
      return;
    }
    const ticket = state.current;
    const detail = state.detail || {};
    const events = detail.harness_events || [];
    const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 130;
    const previousTop = box.scrollTop;
    const stick = options.stick || nearBottom;

    setText("#ticket-title", ticket.title || "未命名任务");
    const status = $("#ticket-status");
    status.className = "status-text " + (ticket.status || "");
    status.textContent = statusLabel(ticket.status);
    renderTicketMeta(ticket);

    box.innerHTML = "";
    const turns = splitTurns(events, ticket);
    let hasSteps = false;
    turns.forEach((turn, index) => {
      const last = index === turns.length - 1;
      box.appendChild(userTurn(turn.text || ticket.goal || "", turn.at, false));
      const waits = pendingWaits(turn.events);
      const plan = extractPlan(turn.events);
      const planWait = plan ? findPlanQuestion(waits) : null;
      if (plan) box.appendChild(planCard(plan, ticket, planWait));
      waits.forEach((wait) => {
        if (planWait && wait.question_id === planWait.question_id) return;
        box.appendChild(waitCard(wait));
      });
      const steps = buildSteps(turn.events);
      if (steps.length) hasSteps = true;
      const live = last && ACTIVE.includes(ticket.status);
      const runMode = live ? "live"
        : (last && ticket.status === "failed" ? "failed" : "done");
      if (steps.length) {
        box.appendChild(runTimeline(ticket, steps, turn.events, !!plan, runMode,
          ticket.id + ":" + index));
      }
      if (last && (ticket.status === "queued" || ticket.status === "working")) {
        box.appendChild(typingRow(ticket, turn.events));
      }
      if (turn.output) box.appendChild(assistantTurn(ticket, turn, detail, last));
      if (turn.error) {
        box.appendChild(errorCard(ticket, turn.error));
      }
    });
    if (state.pendingReply) {
      box.appendChild(userTurn(state.pendingReply.text, new Date().toISOString(), true));
    }

    if (ticket.output || ticket.error || hasSteps) {
      const stats = el("div", "muted");
      stats.style.cssText = "font-size:9.5px;padding:2px 0 10px;font-family:var(--mono)";
      const parts = ["尝试 " + (ticket.attempts || 0) + " 次"];
      if (ticket.tokens_in || ticket.tokens_out) {
        parts.push((ticket.tokens_in || 0) + " / " + (ticket.tokens_out || 0) + " tokens");
      }
      if (ticket.ms) parts.push(fmtMs(ticket.ms));
      stats.textContent = parts.join(" · ");
      box.appendChild(stats);
    }

    if (stick) {
      requestAnimationFrame(() => { box.scrollTop = box.scrollHeight; });
    } else {
      box.scrollTop = previousTop;
    }
  }

  function renderTicketMeta(ticket) {
    const meta = $("#ticket-meta");
    meta.innerHTML = "";
    const mode = el("span", "crumb", (ticket.mode || "craft").toUpperCase());
    meta.appendChild(mode);
    if (ticket.model) meta.appendChild(el("span", "crumb", ticket.model));
    else if (ticket.profile) meta.appendChild(el("span", "crumb", ticket.profile));
    if (ticket.ms) meta.appendChild(el("span", "crumb", fmtMs(ticket.ms)));
    if (ticket.updated_at) meta.appendChild(el("span", "", relativeTime(ticket.updated_at)));
  }

  function renderPending() {
    setText("#ticket-title", state.pendingGoal.text.slice(0, 60));
    const status = $("#ticket-status");
    status.className = "status-text working";
    status.textContent = "创建中";
    setText("#ticket-meta", "正在建立会话与工作区");
    const box = $("#detail");
    box.innerHTML = "";
    box.appendChild(userTurn(state.pendingGoal.text, new Date().toISOString(), true));
    const row = el("div", "typing");
    const dots = el("span", "dots");
    dots.innerHTML = "<i></i><i></i><i></i>";
    row.appendChild(dots);
    row.appendChild(el("span", "", "正在创建任务…"));
    row.appendChild(el("span", "elapsed", ""));
    box.appendChild(row);
    box.scrollTop = box.scrollHeight;
  }

  function userTurn(text, createdAt, pending) {
    const wrap = el("div", "turn-user");
    const bubble = el("div", "bubble" + (pending ? " pending" : ""), text);
    wrap.appendChild(bubble);
    if (createdAt) wrap.appendChild(el("span", "stamp", shortTime(createdAt) +
      (pending ? " · 发送中" : "")));
    return wrap;
  }

  function typingRow(ticket, events) {
    const row = el("div", "typing");
    const dots = el("span", "dots");
    dots.innerHTML = "<i></i><i></i><i></i>";
    row.appendChild(dots);
    const phase = ticket.status === "queued" ? "排队中，马上开始" :
      (ticket.status === "waiting" ? "等你确认后继续" : phaseOf(events));
    row.appendChild(el("span", "", phase));
    const elapsed = el("span", "elapsed");
    elapsed.dataset.start = state.activeSince || Date.now();
    elapsed.textContent = state.activeSince ? fmtDur(Date.now() - state.activeSince) : "0s";
    row.appendChild(elapsed);
    return row;
  }

  function phaseOf(events) {
    for (let i = events.length - 1; i >= 0; i -= 1) {
      const event = events[i];
      if (event.type === "tool/call") {
        const name = (event.payload || {}).name || "";
        const summary = toolSummary((event.payload || {}).arguments || {});
        return summary ? toolLabel(name) + " · " + summary : toolLabel(name);
      }
      if (event.type === "assistant/message") return "正在整理回复";
    }
    return "正在理解你的目标";
  }

  function splitTurns(events, ticket) {
    const turns = [];
    let current = null;
    (events || []).forEach((event) => {
      if (event.type === "user/message") {
        current = {
          text: (event.payload || {}).text || "",
          at: event.created_at || "",
          events: [],
          output: "",
          error: "",
        };
        turns.push(current);
        return;
      }
      if (!current) return;
      current.events.push(event);
      if (event.type === "assistant/message") {
        current.output = (event.payload || {}).output || "";
      } else if (event.type === "error") {
        current.error = (event.payload || {}).message || "运行错误";
      }
    });
    if (!turns.length) {
      turns.push({
        text: ticket.goal || "", at: ticket.created_at || "",
        events: events || [], output: ticket.output || "",
        error: ticket.error || "",
      });
    }
    if (turns.length === 1) {
      const last = turns[0];
      if (!last.output && ticket.output) last.output = ticket.output;
      if (!last.error && ticket.error) last.error = ticket.error;
    }
    return turns;
  }

  function pendingWaits(events) {
    const decided = new Set();
    const answered = new Set();
    events.forEach((event) => {
      const payload = event.payload || {};
      if (event.type === "approval/decided") decided.add(payload.approval_id);
      if (event.type === "question/answered") answered.add(payload.question_id);
    });
    const out = [];
    events.forEach((event) => {
      const payload = event.payload || {};
      if (event.type === "approval/required" && !decided.has(payload.approval_id)) {
        out.push(Object.assign({ kind: "approval" }, payload));
      }
      if (event.type === "question/required" && !answered.has(payload.question_id)) {
        out.push(Object.assign({ kind: "question" }, payload));
      }
    });
    return out;
  }

  /* ── steps ── */
  function buildSteps(events) {
    const steps = [];
    let current = null;
    events.forEach((event) => {
      const payload = event.payload || {};
      if (event.type === "step/start") {
        current = {
          n: payload.step || event.step || steps.length + 1,
          tools: [], modelMs: null, ms: null, ended: false,
          startedAt: event.created_at || "",
        };
        steps.push(current);
      } else if (event.type === "tool/call" && current) {
        current.tools.push({
          name: payload.name, args: payload.arguments || {},
          risk: payload.risk, result: null, ms: null, ok: null,
          startedAt: event.created_at || "",
        });
      } else if (event.type === "tool/result" && current) {
        for (let i = current.tools.length - 1; i >= 0; i -= 1) {
          const tool = current.tools[i];
          if (tool.name === payload.name && tool.result === null) {
            tool.result = payload.result !== undefined ? payload.result
              : payload.preview;
            tool.ms = payload.ms;
            tool.ok = payload.ok;
            break;
          }
        }
      } else if (event.type === "step/end" && current) {
        current.modelMs = payload.model_ms;
        current.ms = payload.ms;
        current.ended = true;
      } else if (event.type === "error") {
        steps.push({ error: payload.message || "运行错误", tools: [] });
        current = null;
      }
    });
    return steps;
  }

  function extractPlan(events) {
    let plan = "";
    events.forEach((event) => {
      if (event.type !== "tool/result") return;
      const payload = event.payload || {};
      if (payload.name !== "plan_write") return;
      let result = payload.result !== undefined ? payload.result : payload.preview;
      if (typeof result === "string") {
        try { result = JSON.parse(result); } catch (e) { plan = result; return; }
      }
      if (result && typeof result === "object") plan = result.plan || "";
    });
    return plan;
  }

  function toolSummary(args) {
    const value = args || {};
    const raw = value.path || value.query || value.name || value.url ||
      value.goal || value.title || value.text || "";
    const text = String(raw || "").replace(/\s+/g, " ").trim();
    if (!text) return "";
    return text.length > 54 ? text.slice(0, 54) + "…" : text;
  }

  function resultText(result) {
    if (result == null) return "";
    if (typeof result === "string") return result;
    try { return JSON.stringify(result, null, 2); } catch (e) { return String(result); }
  }

  function runTimeline(ticket, steps, events, hasPlan, runMode, runKey) {
    const card = el("div", "run");
    const live = runMode === "live";
    const open = Object.prototype.hasOwnProperty.call(state.runOpen, runKey)
      ? state.runOpen[runKey]
      : (live && (ticket.status === "queued" || ticket.status === "working" ||
        (ticket.status === "waiting" && !hasPlan)));
    if (!open) card.classList.add("collapsed");

    const head = el("div", "run-head" + (live ? ""
      : runMode === "failed" ? " failed" : " done"));
    head.appendChild(el("span", "live"));
    head.appendChild(el("b", "", live && ticket.status === "waiting" ? "等待你确认"
      : live && ticket.status === "queued" ? "排队中"
        : live ? "正在执行"
          : runMode === "failed" ? "执行中断" : "执行过程"));
    const total = steps.reduce((sum, step) => sum + (Number(step.modelMs) || 0) +
      (step.tools || []).reduce((inner, tool) => inner + (Number(tool.ms) || 0), 0), 0);
    const phase = live && ticket.status === "queued" ? "等待开始"
      : live && ticket.status === "waiting" ? steps.length + " 步已完成"
        : live ? phaseOf(events)
          : steps.length + " 个步骤";
    head.appendChild(el("span", "phase", phase));
    const time = el("span", "time");
    if (live && ticket.status !== "waiting") {
      time.dataset.start = state.activeSince || Date.now();
      time.textContent = state.activeSince ? fmtDur(Date.now() - state.activeSince) : "";
    } else if (!live) {
      time.textContent = total ? fmtMs(total) : "";
    }
    head.appendChild(time);
    head.appendChild(el("span", "chev", "⌄"));
    card.appendChild(head);

    const body = el("div", "run-body");
    steps.forEach((step, index) => {
      if (step.error) {
        const row = el("div", "exec error");
        row.textContent = step.error;
        body.appendChild(row);
        return;
      }
      const running = !step.ended && live && index === steps.length - 1;
      const bad = step.tools.some((tool) => tool.ok === false);
      const row = el("div", "run-step " + (running ? "running" : bad ? "error" : "done"));
      row.appendChild(el("span", "rs-icon", running ? "" : bad ? "!" : "✓"));
      const main = el("div", "rs-main");
      const title = el("div", "rs-title");
      title.appendChild(el("b", "", running ? "第 " + step.n + " 步 · 进行中" : "第 " + step.n + " 步"));
      if (step.modelMs != null) {
        title.appendChild(el("span", "sub", "模型 " + fmtMs(step.modelMs)));
      }
      const total = (Number(step.modelMs) || 0) +
        step.tools.reduce((sum, tool) => sum + (Number(tool.ms) || 0), 0);
      if (total) title.appendChild(el("span", "right", fmtMs(total)));
      main.appendChild(title);

      if (step.tools.length) {
        const chips = el("div", "tool-chips");
        step.tools.forEach((tool, toolIndex) => {
          chips.appendChild(toolChip(tool, ticket.id, step.n, toolIndex, runKey));
        });
        main.appendChild(chips);
      } else if (running) {
        main.appendChild(el("div", "muted", "模型正在思考…"));
      }
      row.appendChild(main);
      body.appendChild(row);
    });
    if (!steps.length) body.appendChild(el("div", "muted", "正在准备工具…"));
    card.appendChild(body);

    head.onclick = () => {
      const collapsed = card.classList.toggle("collapsed");
      state.runOpen[runKey] = !collapsed;
    };
    if (live) {
      const stop = el("button", "btn sm danger", "停止");
      stop.style.cssText = "margin:2px 6px 6px 33px;align-self:flex-start";
      stop.onclick = (event) => {
        event.stopPropagation();
        act("stop", stop);
      };
      body.appendChild(stop);
    }
    return card;
  }

  function toolChip(tool, ticketId, stepN, toolIndex, runKey) {
    const key = runKey + ":" + stepN + ":" + toolIndex;
    const chip = el("button", "tool-chip" + (tool.ok === false ? " err" : ""));
    chip.appendChild(el("span", "ico", TOOL_LABELS[tool.name] ? "◆" : "◇"));
    chip.appendChild(el("span", "tn", toolLabel(tool.name)));
    const summary = toolSummary(tool.args);
    if (summary) chip.appendChild(el("span", "ta", summary));
    if (tool.ms) chip.appendChild(el("span", "tms", fmtMs(tool.ms)));
    chip.title = "查看参数与结果";
    const detail = el("div", "tool-detail hidden");
    let built = false;
    const build = () => {
      if (built) return;
      built = true;
      const argsNode = el("span");
      argsNode.appendChild(el("span", "k", "参数 "));
      argsNode.appendChild(document.createTextNode(JSON.stringify(tool.args || {}, null, 2)));
      detail.appendChild(argsNode);
      if (tool.result !== null) {
        detail.appendChild(document.createElement("br"));
        const resultNode = el("span");
        resultNode.appendChild(el("span", "k", "结果 "));
        resultNode.appendChild(document.createTextNode(resultText(tool.result)));
        detail.appendChild(resultNode);
      }
    };
    if (state.openTools.has(key)) {
      build();
      detail.classList.remove("hidden");
      chip.setAttribute("aria-expanded", "true");
    }
    chip.onclick = () => {
      build();
      detail.classList.toggle("hidden");
      const open = !detail.classList.contains("hidden");
      chip.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) state.openTools.add(key);
      else state.openTools.delete(key);
    };
    const wrap = el("div", "tool-wrap");
    wrap.appendChild(chip);
    wrap.appendChild(detail);
    return wrap;
  }

  function findPlanQuestion(waits) {
    return waits.find((wait) => wait.kind === "question" &&
      ((wait.options || []).some((option) => /开始|执行|调整/.test(option)) ||
        (/确认/.test(wait.question || "") && /计划/.test(wait.question || "")))) || null;
  }

  function planCard(plan, ticket, question) {
    const card = el("div", "plan-card");
    const top = el("div", "plan-top");
    top.appendChild(el("div", "plan-kicker", "执行计划"));
    if (!question) {
      card.classList.add("collapsed");
      const toggle = el("button", "plan-toggle", "查看计划 ⌄");
      toggle.onclick = () => {
        const collapsed = card.classList.toggle("collapsed");
        toggle.textContent = collapsed ? "查看计划 ⌄" : "收起计划 ⌃";
      };
      top.appendChild(toggle);
    }
    card.appendChild(top);
    const body = el("div", "plan-md");
    renderMarkdown(body, plan);
    card.appendChild(body);
    const actions = el("div", "plan-actions");
    if (question) {
      const start = el("button", "btn primary sm", "开始执行");
      start.onclick = () => actAnswer(question, "开始执行", start);
      actions.appendChild(start);
      const adjust = el("button", "btn sm", "调整计划");
      const adjustBox = el("div", "plan-adjust hidden");
      adjustBox.style.cssText = "margin-top:9px;display:flex;gap:6px";
      const input = el("input");
      input.placeholder = "说明需要调整的地方…";
      input.style.cssText = "flex:1;border:1px solid var(--line);border-radius:999px;padding:6px 11px;font-size:11.5px;outline:none";
      const submit = el("button", "btn primary sm", "提交调整");
      submit.onclick = () => {
        const text = input.value.trim();
        if (text) actAnswer(question, text, submit);
      };
      input.onkeydown = (event) => {
        if (event.isComposing) return;
        if (event.key === "Enter") { event.preventDefault(); submit.click(); }
      };
      adjust.onclick = () => {
        adjustBox.classList.toggle("hidden");
        if (!adjustBox.classList.contains("hidden")) input.focus();
      };
      actions.appendChild(adjust);
      actions.appendChild(el("span", "hint", "确认后才会开始改动文件"));
      card.appendChild(actions);
      adjustBox.appendChild(input);
      adjustBox.appendChild(submit);
      card.appendChild(adjustBox);
    } else {
      actions.appendChild(el("span", "badge ok", "计划已确认"));
      actions.appendChild(el("span", "hint", "执行中仍可在下方补充要求"));
      card.appendChild(actions);
    }
    return card;
  }

  function waitCard(wait) {
    const card = el("div", "wait-card");
    if (state.settledWaits.has(wait.approval_id || wait.question_id)) {
      card.appendChild(el("div", "title", wait.kind === "approval" ? "已处理" : "已回答"));
      const settled = el("div", "settled", "✓ 已提交，正在继续");
      card.appendChild(settled);
      return card;
    }
    if (wait.kind === "approval") {
      card.appendChild(el("div", "title", "需要你批准 · " + toolLabel(wait.tool)));
      if (wait.risk) {
        const hint = el("div", "muted", wait.risk === "write" ? "这个操作会写入文件"
          : wait.risk === "external" ? "这个操作会调用外部服务" : "请确认参数");
        hint.style.fontSize = "10.5px";
        card.appendChild(hint);
      }
      card.appendChild(el("pre", "", JSON.stringify(wait.args || {}, null, 2)));
      const actions = el("div", "actions");
      const approve = el("button", "btn primary sm", "允许");
      const reject = el("button", "btn danger sm", "拒绝");
      approve.onclick = () => decideApproval(wait, true, approve);
      reject.onclick = () => decideApproval(wait, false, reject);
      actions.appendChild(approve);
      actions.appendChild(reject);
      actions.appendChild(el("span", "muted", "批准后立即继续执行"));
      card.appendChild(actions);
    } else {
      card.appendChild(el("div", "title", "需要你的确认"));
      card.appendChild(el("div", "q", wait.question || ""));
      const actions = el("div", "actions");
      (wait.options || []).forEach((option) => {
        const chip = el("button", "btn sm", option);
        chip.onclick = () => actAnswer(wait, option, chip);
        actions.appendChild(chip);
      });
      const draftKey = wait.question_id || "q";
      const input = el("input");
      input.placeholder = "输入回答，Enter 提交…";
      input.value = state.waitDrafts[draftKey] || "";
      input.oninput = () => { state.waitDrafts[draftKey] = input.value; };
      const send = el("button", "btn primary sm", "回答");
      send.onclick = () => {
        const text = input.value.trim();
        if (text) actAnswer(wait, text, send);
      };
      input.onkeydown = (event) => {
        if (event.isComposing) return;
        if (event.key === "Enter" && !event.shiftKey) {
          event.preventDefault();
          send.click();
        }
      };
      actions.appendChild(input);
      actions.appendChild(send);
      card.appendChild(actions);
    }
    return card;
  }

  async function decideApproval(wait, approved, button) {
    const id = wait.approval_id;
    await busy(button, async () => {
      try {
        await api("/api/harness/approvals/" + id, {
          method: "POST", body: JSON.stringify({ approved }),
        });
        state.settledWaits.add(id);
        toast(approved ? "已允许，继续执行" : "已拒绝", approved ? "ok" : "info");
        renderDetail();
        await refreshDetail();
      } catch (err) { toast("审批失败：" + err.message, "err"); }
    });
  }

  async function actAnswer(wait, answer, button) {
    await busy(button, async () => {
      try {
        await api("/api/harness/questions/" + wait.question_id, {
          method: "POST", body: JSON.stringify({ answer }),
        });
        state.settledWaits.add(wait.question_id);
        delete state.waitDrafts[wait.question_id];
        toast("已提交", "ok");
        renderDetail();
        await refreshDetail();
      } catch (err) { toast("回答失败：" + err.message, "err"); }
    });
  }

  function assistantTurn(ticket, turn, detail, isLast) {
    const ai = el("div", "turn-ai");
    const label = el("div", "label");
    label.appendChild(el("span", "mark", "✳"));
    label.appendChild(el("b", "", "KnowLens"));
    if (isLast && ticket.status === "done") label.appendChild(el("span", "badge ok", "已交付"));
    if (isLast && ticket.status === "review") label.appendChild(el("span", "badge warn", "待验收"));
    ai.appendChild(label);
    const body = el("div", "answer-body");
    renderMarkdown(body, turn.output);
    ai.appendChild(body);

    const actions = el("div", "msg-actions");
    const copy = el("button", "msg-act", "⧉ 复制");
    copy.onclick = async () => {
      const ok = await copyText(turn.output);
      copy.textContent = ok ? "✓ 已复制" : "复制失败";
      copy.classList.toggle("done", ok);
      setTimeout(() => { copy.textContent = "⧉ 复制"; copy.classList.remove("done"); }, 1800);
    };
    actions.appendChild(copy);
    if (isLast) {
      const artifacts = (detail.artifacts || []).length;
      if (artifacts) {
        const view = el("button", "msg-act", "▤ 查看产物 " + artifacts);
        view.onclick = () => {
          showResultPanel();
          setResultTab("artifacts");
        };
        actions.appendChild(view);
      }
      if (ticket.status === "done" || ticket.status === "review") {
        const retry = el("button", "msg-act", "↻ 重新执行");
        retry.onclick = () => act("retry", retry);
        actions.appendChild(retry);
      }
    }
    ai.appendChild(actions);

    if (isLast && ["done", "review"].includes(ticket.status)) {
      const followups = el("div", "followups");
      [
        ["补充细节", "在上面的结果基础上再补充细节，并更新产物。"],
        ["导出为 Word", "把上面的结果整理成一份 Word 文档并保存为产物。"],
        ["整理成表格", "把关键结论整理成表格，保存为一份文件。"],
      ].forEach(([text, prompt]) => {
        const chip = el("button", "followup", text);
        chip.onclick = () => {
          $("#goal").value = prompt;
          autosize();
          updateSendState();
          $("#goal").focus();
        };
        followups.appendChild(chip);
      });
      ai.appendChild(followups);
    }
    return ai;
  }

  function errorCard(ticket, message) {
    const error = el("div", "wait-card");
    error.style.background = "var(--err-soft)";
    error.style.borderColor = "#e6c3b8";
    error.appendChild(el("div", "title", "失败原因"));
    error.appendChild(el("div", "q", message || ticket.error || "运行错误"));
    const actions = el("div", "actions");
    const retry = el("button", "btn danger sm", "重试");
    retry.onclick = () => act("retry", retry);
    actions.appendChild(retry);
    error.appendChild(actions);
    return error;
  }

  function renderWelcome() {
    setText("#ticket-title", "今天想做什么？");
    const status = $("#ticket-status");
    status.className = "status-text";
    status.textContent = "空闲";
    setText("#ticket-meta", "选择一个任务，或直接描述你要交付的结果");
    $("#detail").innerHTML =
      '<div class="empty"><div class="empty-eyebrow">数字员工</div>' +
      '<h2>你说话，它干活，交结果</h2>' +
      '<p>描述目标，选择 Ask / Craft / Plan 模式。执行步骤、审批和生成的文件都会留在右侧。</p>' +
      '<div class="examples">' +
      '<button class="example" data-goal="检索本空间关于报销流程的规定，整理成 markdown 报告并保存为产物。">整理制度报告</button>' +
      '<button class="example" data-goal="把最近入库的文档做一次摘要，列出待补充的资料清单。">盘点知识缺口</button>' +
      '<button class="example" data-goal="生成一份 Word 周报，包含本周进展、风险和下周计划。">生成 Word 周报</button>' +
      '</div></div>';
    $$(".example").forEach((node) => {
      node.onclick = () => {
        $("#goal").value = node.dataset.goal;
        autosize();
        updateSendState();
        $("#goal").focus();
      };
    });
  }

  /* ── files & result panel ── */
  const fileKey = (file) => file.type + ":" + (file.id || file.path);

  function renderFiles(detail) {
    state.files = [];
    const ticket = detail.ticket || {};
    (detail.artifacts || []).forEach((artifact) => {
      state.files.push({ type: "artifact", id: artifact.id,
        name: artifact.name || artifact.id, kind: artifact.kind || "text",
        bytes: artifact.bytes || 0, ticketId: ticket.id });
    });
    (detail.workspace || []).forEach((file) => {
      state.files.push({ type: "workspace", path: file.path,
        name: file.path.split("/").pop(), kind: fileExt(file.path),
        bytes: file.bytes || 0, sessionId: ticket.session_id,
        ticketId: ticket.id });
    });
    const artifacts = state.files.filter((file) => file.type === "artifact");
    const workspaces = state.files.filter((file) => file.type === "workspace");
    const changes = detail.changes || [];
    setText("#n-artifacts", artifacts.length || "");
    setText("#n-files", workspaces.length || "");
    setText("#n-diff", changes.length || "");
    renderFileRail();
    renderArtifactList();
    renderWorkspaceList();
    renderChanges(changes);
  }

  function renderFileRail() {
    const box = $("#file-rail");
    box.innerHTML = "";
    const rows = state.files.filter((file) => file.type === "artifact");
    if (!rows.length) {
      box.appendChild(el("span", "muted", "还没有产物"));
      return;
    }
    rows.forEach((file) => {
      const button = el("button", "file-mini" +
        (state.preview && state.preview.key === fileKey(file) ? " active" : ""));
      button.appendChild(el("span", "glyph", fileGlyph(file.name, file.kind)));
      button.appendChild(el("span", "n", file.name));
      button.appendChild(el("span", "k", (file.kind || "").toUpperCase()));
      button.onclick = () => previewFile(file);
      box.appendChild(button);
    });
  }

  function renderArtifactList() {
    const box = $("#artifact-list");
    box.innerHTML = "";
    const rows = state.files.filter((file) => file.type === "artifact");
    if (!rows.length) {
      const empty = el("div", "pg-empty");
      empty.appendChild(el("b", "", "本次任务还没有产物"));
      empty.appendChild(document.createTextNode("执行完成后，生成的文件会出现在这里"));
      box.appendChild(empty);
      return;
    }
    rows.forEach((file) => box.appendChild(fileRow(file)));
  }

  function renderWorkspaceList() {
    const box = $("#workspace-list");
    box.innerHTML = "";
    const rows = state.files.filter((file) => file.type === "workspace");
    if (!rows.length) {
      const empty = el("div", "pg-empty");
      empty.appendChild(el("b", "", "工作区还是空的"));
      empty.appendChild(document.createTextNode("任务写入的文件会显示在这里"));
      box.appendChild(empty);
      return;
    }
    rows.forEach((file) => box.appendChild(fileRow(file)));
  }

  function fileRow(file) {
    const row = el("button", "file-row" +
      (state.preview && state.preview.key === fileKey(file) ? " active" : ""));
    row.title = file.path || file.name;
    row.appendChild(el("span", "glyph", fileGlyph(file.name, file.kind)));
    const name = el("span", "n", file.name || file.path);
    row.appendChild(name);
    const k = el("span", "k");
    k.appendChild(document.createTextNode((file.kind || "").toUpperCase()));
    k.appendChild(el("span", "k2", fmtBytes(file.bytes)));
    row.appendChild(k);
    row.onclick = () => previewFile(file);
    return row;
  }

  function renderChanges(changes) {
    const box = $("#diff-list");
    box.innerHTML = "";
    if (!changes.length) {
      box.appendChild(el("div", "pg-empty", "本任务没有记录文件变更"));
      return;
    }
    changes.slice(0, 20).forEach((change) => {
      const card = el("div", "change-card");
      const head = el("div", "path");
      head.appendChild(el("span", "", change.path));
      const diff = change.diff || [];
      const adds = diff.filter((line) => line.type === "add").length;
      const dels = diff.filter((line) => line.type === "del").length;
      const stat = el("span", "stat");
      stat.appendChild(el("span", "plus", "+" + adds + " "));
      stat.appendChild(el("span", "minus", "-" + dels));
      head.appendChild(stat);
      card.appendChild(head);
      const pre = el("pre", "diff");
      diff.forEach((line) => {
        const cls = line.type === "add" ? "diff-line add"
          : line.type === "del" ? "diff-line del"
            : line.type === "meta" ? "diff-line meta" : "diff-line";
        pre.appendChild(el("div", cls, line.text));
      });
      if (!diff.length) {
        pre.appendChild(el("div", "diff-line meta", "（二进制或生成文件，无行级差异）"));
      }
      card.appendChild(pre);
      box.appendChild(card);
    });
  }

  function resetPreviewBox() {
    const box = $("#preview-box");
    box.className = "preview-box";
    box.innerHTML = '<div class="preview-empty"><span>▤</span><p>点击左侧产物或文件查看内容</p></div>';
    setText("#preview-name", "预览");
    setText("#preview-meta", "");
    $("#preview-copy").classList.add("hidden");
    $("#preview-download").classList.add("hidden");
    $("#preview-edit").classList.add("hidden");
  }

  async function previewFile(file, opts) {
    if (!file) return;
    showResultPanel();
    setResultTab("preview");
    setText("#preview-name", file.name || file.path || "预览");
    setText("#preview-meta", "");
    $("#preview-copy").classList.add("hidden");
    const download = $("#preview-download");
    download.classList.add("hidden");
    download.href = "";
    $("#preview-edit").classList.add("hidden");
    const box = $("#preview-box");
    box.className = "preview-box";
    box.innerHTML = '<div class="preview-skeleton">' +
      '<div class="sk sk-line" style="width:72%"></div>' +
      '<div class="sk sk-line" style="width:94%"></div>' +
      '<div class="sk sk-line" style="width:86%"></div>' +
      '<div class="sk sk-line" style="width:58%"></div></div>';
    let row;
    try {
      if (file.type === "artifact") {
        row = await api("/api/harness/artifacts/" + file.id + "/preview");
      } else {
        row = await api("/api/harness/sessions/" +
          encodeURIComponent(file.sessionId || (state.current && state.current.session_id)) +
          "/workspace/preview?path=" + encodeURIComponent(file.path));
      }
    } catch (err) {
      box.innerHTML = "";
      box.appendChild(el("div", "pg-empty", "预览失败：" + err.message));
      toast("预览失败：" + err.message, "err");
      return;
    }
    state.preview = Object.assign({}, file, { key: fileKey(file), row });
    state.previewText = row.preview || "";
    const ext = fileExt(row.name || file.name) || String(row.kind || file.kind || "").toLowerCase();
    setText("#preview-name", row.name || file.name);
    setText("#preview-meta", [
      (row.kind || file.kind || ext || "").toUpperCase(),
      row.bytes ? fmtBytes(row.bytes) : "",
    ].filter(Boolean).join(" · "));
    const inlineUrl = row.download ? row.download +
      (row.download.includes("?") ? "&" : "?") + "inline=1" : "";
    download.href = row.download || "";
    download.classList.toggle("hidden", !row.download);
    const editButton = $("#preview-edit");
    editButton.classList.toggle("hidden", !row.download);
    editButton.onclick = () => {
      const name = row.name || file.name;
      const target = file.ticketId || (state.preview && state.preview.ticketId);
      switchPage("tasks");
      if (window.innerWidth <= 820) $("#app").classList.remove("mobile-result");
      else if (window.innerWidth <= 1080) $("#app").classList.remove("side-result");
      if (target && (!state.current || state.current.id !== target)) {
        openTicket(target);
      }
      const prefill = () => {
        $("#goal").value = "基于文件 " + name + " 继续修改：";
        autosize();
        updateSendState();
        $("#goal").focus();
      };
      prefill();
      setTimeout(prefill, 260);
      toast("在下面的输入框补充修改要求", "info");
    };
    box.className = "preview-box";
    box.innerHTML = "";

    if (row.download && isImage(row.name || file.name, row.kind || file.kind)) {
      const img = document.createElement("img");
      img.className = "preview-img";
      img.src = inlineUrl;
      img.alt = row.name || file.name;
      img.onerror = () => {
        box.innerHTML = "";
        box.appendChild(el("div", "pg-empty", "图片无法在页面内显示，请下载查看"));
      };
      box.appendChild(img);
      box.classList.add("md");
      $("#preview-copy").classList.add("hidden");
    } else if (row.download && ext === "pdf") {
      const frame = document.createElement("iframe");
      frame.className = "preview-pdf";
      frame.src = inlineUrl;
      frame.title = row.name || file.name;
      box.appendChild(frame);
      box.classList.add("md");
    } else if (["md", "markdown"].includes(ext)) {
      box.classList.add("md");
      renderMarkdown(box, row.preview || "");
      $("#preview-copy").classList.remove("hidden");
    } else if (["csv", "tsv"].includes(ext)) {
      box.classList.add("md");
      box.appendChild(csvTable(row.preview || "", ext === "tsv" ? "\t" : ","));
      $("#preview-copy").classList.remove("hidden");
    } else if (["json"].includes(ext)) {
      let pretty = row.preview || "";
      try { pretty = JSON.stringify(JSON.parse(pretty), null, 2); } catch (e) {}
      const pre = el("pre", "preview-code", pretty);
      box.appendChild(pre);
      $("#preview-copy").classList.remove("hidden");
    } else if (row.preview) {
      box.textContent = row.preview;
      $("#preview-copy").classList.remove("hidden");
    } else {
      box.appendChild(el("div", "pg-empty", "没有可预览的文本，请下载查看"));
    }
    if (row.truncated) {
      box.appendChild(el("div", "muted", "（内容已截断，下载查看完整文件）"));
    }
    renderFileRail();
    renderArtifactList();
    renderWorkspaceList();
    if (!opts || !opts.silent) setResultTab("preview");
  }

  function csvTable(text, sep) {
    const lines = String(text || "").split(/\r?\n/).filter((line) => line.length);
    const rows = lines.slice(0, 200).map((line) => line.split(sep));
    const table = el("table");
    const head = el("thead");
    const headRow = el("tr");
    (rows[0] || []).forEach((cell) => headRow.appendChild(el("th", "", cell)));
    head.appendChild(headRow);
    table.appendChild(head);
    const body = el("tbody");
    rows.slice(1).forEach((cells) => {
      const tr = el("tr");
      cells.forEach((cell) => tr.appendChild(el("td", "", cell)));
      body.appendChild(tr);
    });
    table.appendChild(body);
    return table;
  }

  function showResultPanel() {
    $("#app").classList.remove("result-hidden");
    if (window.innerWidth <= 820) $("#app").classList.add("mobile-result");
    else if (window.innerWidth <= 1080) $("#app").classList.add("side-result");
  }

  function setResultTab(tab) {
    state.resultTab = tab;
    $$("#result-tabs button").forEach((node) =>
      node.classList.toggle("active", node.dataset.rtab === tab));
    $$(".rpanel").forEach((panel) =>
      panel.classList.toggle("hidden", panel.dataset.rpanel !== tab));
  }

  /* ── composer ── */
  function hasTicket() { return !!state.current; }
  function isReadOnly() {
    const projectId = hasTicket() ? (state.current.project_id || state.project)
      : state.project;
    if (!projectId) return false;
    const project = state.projects.find((row) => row.id === projectId);
    return !!(project && project.my_role === "viewer");
  }

  function modelValue(model) {
    return model.model_name || model.model || "";
  }
  function modelLabel() {
    if (!state.model) return "默认模型";
    const model = state.models.find((row) => modelValue(row) === state.model);
    return model ? model.name : state.model;
  }
  function agentLabel() {
    if (!state.agent) return "默认数字员工";
    const agent = state.agents.find((row) => row.id === state.agent);
    if (agent) return agent.name;
    const expert = state.experts.find((row) => row.agent_id === state.agent);
    return expert ? "专家 · " + expert.name : "数字员工";
  }
  function spaceLabel() {
    if (!state.space) return "未绑定资料库";
    const space = state.spaces.find((row) => row.id === state.space);
    return space ? space.name : state.space;
  }

  function syncComposer() {
    const ticket = state.current;
    const locked = !!ticket;
    $$("#mode-seg button").forEach((node) => {
      node.classList.toggle("on", node.dataset.mode === state.mode);
      node.disabled = locked;
    });
    moveSegThumb();
    setText("#model-label", modelLabel());
    setText("#agent-label", agentLabel());
    $("#c-model").disabled = locked;
    $("#c-agent").disabled = locked;
    $("#c-model").title = locked ? "任务创建后不能更换模型" : "选择模型";
    $("#c-agent").title = locked ? "任务创建后不能更换数字员工" : "选择数字员工";
    renderCtxChips();
    updatePlusHints();
    updateSendState();
    updateHint();
    autosize();
  }

  function moveSegThumb() {
    const thumb = $("#seg-thumb");
    const active = $("#mode-seg button.on");
    if (!thumb || !active) return;
    thumb.style.left = active.offsetLeft + "px";
    thumb.style.width = active.offsetWidth + "px";
  }

  function renderCtxChips() {
    const box = $("#ctx-chips");
    box.innerHTML = "";
    const locked = !!state.current;
    if (state.workspace) {
      box.appendChild(ctxChip("▢", "目录 " + state.workspace, locked ? null : () => {
        state.workspace = "";
        syncComposer();
      }));
    }
    if (state.space) {
      box.appendChild(ctxChip("▤", spaceLabel(), locked ? null : () => {
        state.space = "";
        syncComposer();
      }));
    }
    state.selectedSkills.forEach((id) => {
      const skill = state.skills.find((item) => item.id === id);
      box.appendChild(ctxChip("✦", skill ? (skill.name || skill.title) : id, locked ? null : () => {
        state.selectedSkills.delete(id);
        renderSkillPicker();
        syncComposer();
      }));
    });
    state.attachments.forEach((file, index) => {
      const chip = ctxChip("⧉", (file.name || file.id) +
        (file.uploading ? " · 上传中" : file.bytes ? " · " + fmtBytes(file.bytes) : ""),
        locked ? null : () => {
          state.attachments.splice(index, 1);
          syncComposer();
        });
      if (file.uploading) chip.classList.add("uploading");
      box.appendChild(chip);
    });
  }

  function ctxChip(icon, text, onRemove) {
    const chip = el("span", "chip-user");
    chip.appendChild(el("span", "ico", icon));
    chip.appendChild(el("span", "", text));
    if (onRemove) {
      const x = el("button", "x", "×");
      x.onclick = onRemove;
      chip.appendChild(x);
    }
    return chip;
  }

  function updatePlusHints() {
    setText("#plus-skills-hint", state.selectedSkills.size
      ? "已选 " + state.selectedSkills.size + " 个" : "不选则按目标自动匹配");
    setText("#plus-ws-hint", state.workspace || "每个任务独立目录");
    setText("#plus-space-hint", spaceLabel());
    setText("#plus-approval-hint", state.approval === "confirm" ? "写入前确认" : "自动执行");
    $$("#approval-menu [data-approval]").forEach((node) =>
      node.classList.toggle("picked", node.dataset.approval === state.approval));
  }

  function updateHint() {
    const ticket = state.current;
    const hint = $("#goal-hint");
    const foot = $("#goal-foot");
    const input = $("#goal");
    if (state.pendingGoal) {
      hint.textContent = "正在创建任务…";
      foot.textContent = "正在建立会话";
      input.placeholder = "正在创建任务…";
      return;
    }
    if (!ticket) {
      if (isReadOnly()) {
        hint.textContent = "只读成员不能新建任务";
      } else {
        hint.textContent = MODE_DESC[state.mode];
      }
      foot.textContent = "Enter 发送 · Shift+Enter 换行 · ⌘K 命令";
      input.placeholder = isReadOnly() ? "只读成员不能新建任务" : "描述你要交付的结果";
      return;
    }
    if (isReadOnly()) {
      hint.textContent = "只读成员只能查看这个任务";
      input.placeholder = "只读";
      return;
    }
    const waits = pendingWaits((state.detail && state.detail.harness_events) || []);
    const question = waits.find((wait) => wait.kind === "question");
    const approval = waits.find((wait) => wait.kind === "approval");
    if (question) hint.textContent = "等待你的回答，也可以直接在这里回复";
    else if (approval) hint.textContent = "等待你的批准";
    else if (ticket.status === "working") hint.textContent = "正在执行 · 可以补充要求，会排队";
    else if (ticket.status === "queued") hint.textContent = "排队中 · 可以补充要求";
    else if (["done", "review"].includes(ticket.status)) hint.textContent = "已交付 · 可以继续追问或调整";
    else if (["failed", "cancelled"].includes(ticket.status)) hint.textContent = "已停止 · 可以重试或继续";
    else hint.textContent = "继续这个任务";
    foot.textContent = "回复会进入同一会话 · Enter 发送";
    input.placeholder = "补充要求，或继续追问…";
  }

  function autosize() {
    const input = $("#goal");
    if (!input) return;
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 190) + "px";
  }

  function updateSendState() {
    const send = $("#btn-send");
    if (!send) return;
    const text = ($("#goal").value || "").trim();
    send.disabled = state.sending || isReadOnly() || !text;
    send.classList.toggle("loading", state.sending);
    send.title = state.sending ? "正在发送" : "发送（Enter）";
    const goal = $("#goal");
    if (goal) goal.disabled = isReadOnly();
  }

  function pendingQuestion() {
    return pendingWaits((state.detail && state.detail.harness_events) || [])
      .find((wait) => wait.kind === "question") || null;
  }

  async function send() {
    if (state.sending) return;
    const input = $("#goal");
    const text = input.value.trim();
    if (!text) return;
    if (isReadOnly()) { toast("只读成员不能新建任务", "err"); return; }

    if (state.current) {
      const question = pendingQuestion();
      input.value = "";
      autosize();
      updateSendState();
      if (question) {
        await actAnswer(question, text, $("#btn-send"));
        updateSendState();
        return;
      }
      state.sending = true;
      state.pendingReply = { text, at: Date.now() };
      updateSendState();
      renderDetail({ stick: true });
      try {
        await api(API + "/tickets/" + state.current.id + "/reply", {
          method: "POST", body: JSON.stringify({ message: text }),
        });
        toast(ACTIVE.includes(state.current.status)
          ? "已排队，当前步骤结束后继续" : "已发送", "ok");
        await refreshDetail(true);
      } catch (err) {
        input.value = text;
        autosize();
        toast("发送失败：" + err.message, "err");
      } finally {
        state.sending = false;
        state.pendingReply = null;
        updateSendState();
        renderDetail({ stick: true });
        input.focus();
      }
      return;
    }

    const body = {
      title: text.slice(0, 60),
      goal: text,
      mode: state.mode,
      model: state.model,
      agent_id: state.agent,
      space_id: state.space,
      project_id: state.project,
      profile: state.mode === "ask" ? "kb" : "worker",
      approval_mode: state.approval,
      skill_ids: Array.from(state.selectedSkills),
      file_ids: state.attachments.filter((file) => !file.uploading).map((file) => file.id),
      workspace: state.workspace,
    };
    input.value = "";
    autosize();
    state.pendingGoal = { text, mode: state.mode, at: Date.now() };
    state.sending = true;
    updateSendState();
    renderDetail();
    try {
      const ticket = await api(API + "/tickets", {
        method: "POST", body: JSON.stringify(body),
      });
      state.pendingGoal = null;
      state.selectedSkills.clear();
      state.attachments = [];
      await loadTickets(true);
      await openTicket(ticket.id);
    } catch (err) {
      state.pendingGoal = null;
      input.value = text;
      autosize();
      renderWelcome();
      toast("创建失败：" + err.message, "err");
    } finally {
      state.sending = false;
      updateSendState();
      syncComposer();
      input.focus();
    }
  }

  async function uploadAttachments(fileList) {
    if (state.current) {
      toast("继续对话时暂不支持添加附件", "info");
      return;
    }
    const files = Array.from(fileList || []).slice(0, 10);
    if (!files.length) return;
    const temp = files.map((file) => ({
      name: file.name, bytes: file.size, uploading: true,
      tempKey: "tmp-" + Math.random().toString(36).slice(2),
    }));
    state.attachments.push(...temp);
    syncComposer();
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    try {
      const res = await fetch("/api/platform/files", {
        method: "POST",
        headers: { "X-User-Id": USER },
        body: form,
      });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const out = await res.json();
      const keys = new Set(temp.map((item) => item.tempKey));
      state.attachments = state.attachments.filter((item) => !keys.has(item.tempKey));
      let added = 0;
      (out.items || []).forEach((item) => {
        if (item.error) toast(item.name + "：" + item.error, "err");
        else { state.attachments.push(item); added += 1; }
      });
      if (added) toast("已添加 " + added + " 个附件", "ok");
      syncComposer();
    } catch (err) {
      const keys = new Set(temp.map((item) => item.tempKey));
      state.attachments = state.attachments.filter((item) => !keys.has(item.tempKey));
      syncComposer();
      toast("上传附件失败：" + err.message, "err");
    }
  }

  async function loadWorkspaces() {
    try {
      const out = await api("/api/harness/workspaces");
      state.workspaces = out.items || [];
    } catch (err) { /* quiet */ }
  }

  function renderWorkspacePicker() {
    const box = $("#ws-list");
    box.innerHTML = "";
    const auto = el("button", "file-mini" + (state.workspace ? "" : " active"));
    auto.appendChild(el("span", "glyph", "◇"));
    auto.appendChild(el("span", "n", "自动（每个任务独立目录）"));
    auto.onclick = () => {
      state.workspace = "";
      syncComposer();
      renderWorkspacePicker();
    };
    box.appendChild(auto);
    state.workspaces.forEach((workspace) => {
      const row = el("button", "file-mini" +
        (state.workspace === workspace.name ? " active" : ""));
      row.appendChild(el("span", "glyph", "▢"));
      row.appendChild(el("span", "n", workspace.name));
      row.appendChild(el("span", "k", workspace.files + " 文件 · " +
        fmtBytes(workspace.bytes || 0)));
      row.onclick = () => {
        state.workspace = workspace.name;
        syncComposer();
        renderWorkspacePicker();
      };
      box.appendChild(row);
    });
    if (!state.workspaces.length) {
      box.appendChild(el("div", "muted", "还没有共享工作区"));
    }
  }

  async function importWorkspace(files) {
    if (!files || !files.length) return;
    let name = state.workspace;
    if (!name) {
      name = "import-" + new Date().toLocaleDateString("zh-CN")
        .replace(/\//g, "") + "-" + Math.floor(Math.random() * 900 + 100);
    }
    const button = $("#ws-import");
    await busy(button, async () => {
      try {
        await api("/api/harness/workspaces", {
          method: "POST", body: JSON.stringify({ name }),
        });
        const form = new FormData();
        Array.from(files).slice(0, 50).forEach((file) => {
          form.append("files", file);
          form.append("paths", file.webkitRelativePath || file.name);
        });
        const res = await fetch("/api/harness/workspaces/" +
          encodeURIComponent(name) + "/upload", {
          method: "POST",
          headers: { "X-User-Id": USER },
          body: form,
        });
        if (!res.ok) throw new Error("HTTP " + res.status);
        const out = await res.json();
        state.workspace = name;
        await loadWorkspaces();
        syncComposer();
        renderWorkspacePicker();
        toast("已导入 " + (out.items || []).length + " 个文件到 " + name, "ok");
      } catch (err) { toast("导入失败：" + err.message, "err"); }
    });
  }

  function renderSkillPicker() {
    const box = $("#skill-picker");
    if (!box) return;
    const query = ($("#skill-search").value || "").trim().toLowerCase();
    box.innerHTML = "";
    const rows = state.skills.filter((skill) => !query ||
      [skill.name, skill.title, skill.description]
        .some((value) => String(value || "").toLowerCase().includes(query)))
      .slice(0, 120);
    if (!rows.length) box.appendChild(el("div", "muted", "没有匹配的已安装技能"));
    rows.forEach((skill) => {
      const label = el("label");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.checked = state.selectedSkills.has(skill.id);
      input.disabled = !!state.current;
      input.onchange = () => {
        if (input.checked) state.selectedSkills.add(skill.id);
        else state.selectedSkills.delete(skill.id);
        renderCtxChips();
        updatePlusHints();
        setText("#skill-count-text", state.selectedSkills.size + " 已选");
      };
      label.appendChild(input);
      label.appendChild(el("span", "", skill.name || skill.title || skill.id));
      if (skill.description) label.appendChild(el("span", "desc", skill.description));
      box.appendChild(label);
    });
    setText("#skill-count-text", state.selectedSkills.size + " 已选");
  }

  /* menus */
  function closeMenus(except) {
    const anchors = {
      "#plus-menu": "#c-plus", "#model-menu": "#c-model",
      "#agent-menu": "#c-agent", "#space-menu": "#c-space",
      "#approval-menu": "#c-plus",
    };
    Object.keys(anchors).forEach((id) => {
      const node = $(id);
      if (!node || id === except) return;
      node.classList.add("hidden");
      const anchor = $(anchors[id]);
      if (anchor) anchor.setAttribute("aria-expanded", "false");
    });
    if (except !== "#skill-pop") $("#skill-pop").classList.add("hidden");
    if (except !== "#ws-pop") $("#ws-pop").classList.add("hidden");
  }

  function positionPop(pop, anchor) {
    if (!pop || !anchor) return;
    const box = $("#composer-box").getBoundingClientRect();
    const rect = anchor.getBoundingClientRect();
    let left = rect.left - box.left;
    pop.style.left = left + "px";
    pop.style.right = "auto";
    requestAnimationFrame(() => {
      const width = pop.offsetWidth || 240;
      const maxLeft = Math.max(8, box.width - width - 8);
      if (left > maxLeft) pop.style.left = maxLeft + "px";
    });
  }

  function toggleMenu(id, anchor) {
    const pop = $(id);
    if (!pop) return;
    const willOpen = pop.classList.contains("hidden");
    closeMenus(willOpen ? id : null);
    pop.classList.toggle("hidden", !willOpen);
    anchor.setAttribute("aria-expanded", willOpen ? "true" : "false");
    if (willOpen) positionPop(pop, anchor);
  }

  function menuItem(icon, title, subtitle, picked, onclick) {
    const item = el("button", "menu-item" + (picked ? " picked" : ""));
    item.appendChild(el("span", "mi-ico", icon));
    const text = el("span");
    text.appendChild(el("b", "", title));
    if (subtitle) text.appendChild(el("small", "", subtitle));
    item.appendChild(text);
    item.onclick = () => { closeMenus(); onclick(); };
    return item;
  }

  function renderModelMenu() {
    const menu = $("#model-menu");
    menu.innerHTML = "";
    menu.appendChild(menuItem("◇", "默认模型", "使用系统默认配置", !state.model, () => {
      state.model = ""; syncComposer();
    }));
    state.models.forEach((model) => {
      const value = modelValue(model);
      if (!value) return;
      menu.appendChild(menuItem("◇", model.name || value,
        [value, model.provider, model.kind].filter(Boolean).join(" · "),
        state.model === value, () => { state.model = value; syncComposer(); }));
    });
    if (!state.models.length) menu.appendChild(el("div", "menu-head", "还没有可用模型"));
  }

  function renderAgentMenu() {
    const menu = $("#agent-menu");
    menu.innerHTML = "";
    menu.appendChild(menuItem("✳", "默认数字员工", "按任务自动匹配技能", !state.agent, () => {
      state.agent = ""; syncComposer();
    }));
    state.agents.forEach((agent) => {
      menu.appendChild(menuItem("✳", agent.name || agent.id,
        (agent.description || "数字员工").slice(0, 60),
        state.agent === agent.id, () => { state.agent = agent.id; syncComposer(); }));
    });
    state.experts.forEach((expert) => {
      if (!expert.agent_id) return;
      if (state.agents.some((agent) => agent.id === expert.agent_id)) return;
      menu.appendChild(menuItem("✧", "专家 · " + (expert.name || expert.agent_id),
        (expert.description || "专家").slice(0, 60),
        state.agent === expert.agent_id, () => {
          state.agent = expert.agent_id; syncComposer();
        }));
    });
    if (!state.agents.length && !state.experts.length) {
      menu.appendChild(el("div", "menu-head", "还没有数字员工"));
    }
  }

  function renderSpaceMenu() {
    const menu = $("#space-menu");
    menu.innerHTML = "";
    menu.appendChild(menuItem("▤", "不绑定资料库", "按任务目标检索", !state.space, () => {
      state.space = ""; syncComposer();
    }));
    state.spaces.forEach((space) => {
      menu.appendChild(menuItem("▤", space.name || space.id,
        (space.description || "知识空间").slice(0, 60),
        state.space === space.id, () => { state.space = space.id; syncComposer(); }));
    });
    if (!state.spaces.length) menu.appendChild(el("div", "menu-head", "还没有资料库"));
  }

  /* ── actions ── */
  function newTask() {
    state.current = null;
    state.detail = null;
    state.pendingGoal = null;
    state.pendingReply = null;
    state.selectedSkills.clear();
    state.attachments = [];
    state.mode = "craft";
    state.model = "";
    state.agent = "";
    state.space = "";
    state.workspace = "";
    state.approval = "auto";
    state.detailSig = "";
    state.preview = null;
    state.previewText = "";
    switchPage("tasks");
    renderWelcome();
    syncComposer();
    renderFiles({ artifacts: [], workspace: [], ticket: null });
    resetPreviewBox();
    updateActions();
    closeMenus();
    setResultTab("artifacts");
    $("#goal").value = "";
    autosize();
    updateSendState();
    $("#goal").focus();
  }

  async function act(action, button) {
    if (!state.current) return;
    await busy(button, async () => {
      try {
        await api(API + "/tickets/" + state.current.id + "/" + action, { method: "POST" });
        const messages = {
          accept: ["已接受结果", "ok"], retry: ["已重新开始", "ok"],
          stop: ["已停止", "info"],
        };
        const msg = messages[action];
        if (msg) toast(msg[0], msg[1]);
        await loadTickets(true);
        await refreshDetail(true);
      } catch (err) { toast("操作失败：" + err.message, "err"); }
    });
  }

  /* ── refresh & polling ── */
  async function refreshDetail(force) {
    if (!state.current) return;
    const id = state.current.id;
    try {
      const detail = await api(API + "/tickets/" + id);
      if (!state.current || state.current.id !== id) return;
      state.lastDetailAt = Date.now();
      const previousStatus = state.current.status;
      const previousSig = state.detailSig;
      const sig = detailSignature(detail);
      state.current = detail.ticket;
      state.detail = detail;
      state.detailSig = sig;
      if (ACTIVE.includes(detail.ticket.status) && !state.activeSince) {
        state.activeSince = Date.now();
      }
      if (!ACTIVE.includes(detail.ticket.status)) state.activeSince = 0;

      const newWaits = pendingWaits(detail.harness_events || []);
      const seen = state.seenWaits[id] || new Set();
      const fresh = newWaits.filter((wait) =>
        !seen.has(wait.kind + ":" + (wait.approval_id || wait.question_id)));
      newWaits.forEach((wait) =>
        seen.add(wait.kind + ":" + (wait.approval_id || wait.question_id)));
      state.seenWaits[id] = seen;

      if (sig !== previousSig || force) {
        renderDetail();
        renderFiles(detail);
        syncComposer();
        updateActions();
      }
      if (fresh.length) {
        const first = fresh[0];
        toast(first.kind === "approval" ? "需要你批准一个操作" : "需要你确认下一步",
          "info");
        const card = $(".plan-card") || $(".wait-card");
        if (card) card.scrollIntoView({ block: "center", behavior: "smooth" });
      }
      if (previousStatus !== detail.ticket.status) {
        if (["review", "done"].includes(detail.ticket.status)) {
          toast(detail.ticket.status === "done" ? "任务已完成" : "任务完成，等待你验收", "ok");
          maybeAutoPreview(detail);
        } else if (detail.ticket.status === "failed") {
          toast("任务失败：" + (detail.ticket.error || "未知原因").slice(0, 80), "err");
        }
      }
    } catch (err) { /* keep last good state */ }
  }

  function maybeAutoPreview(detail) {
    const ticketId = detail.ticket.id;
    const set = state.knownArtifacts[ticketId] || new Set();
    const fresh = (detail.artifacts || []).filter((artifact) => !set.has(artifact.id));
    (detail.artifacts || []).forEach((artifact) => set.add(artifact.id));
    state.knownArtifacts[ticketId] = set;
    if (!fresh.length) return;
    if (state.preview && state.preview.ticketId === ticketId) return;
    const latest = fresh[fresh.length - 1];
    previewFile({ type: "artifact", id: latest.id,
      name: latest.name || latest.id, kind: latest.kind || "text",
      bytes: latest.bytes || 0, ticketId }, { silent: true });
  }

  /* ── pages ── */
  const PAGES = ["tasks", "projects", "remote", "skills", "library",
    "connectors", "automation", "files", "explore"];

  function switchPage(page) {
    if (!PAGES.includes(page)) page = "tasks";
    state.page = page;
    closeMenus();
    $$(".nav-btn").forEach((node) =>
      node.classList.toggle("active", node.dataset.page === page));
    const isTasks = page === "tasks";
    $("#detail").classList.toggle("hidden", !isTasks);
    $("#composer").classList.toggle("hidden", !isTasks);
    $("#page").classList.toggle("hidden", isTasks);
    $("#task-side").classList.toggle("hidden", !isTasks);
    $("#file-side").classList.toggle("hidden", !isTasks);
    $("#app").classList.toggle("page-wide", !isTasks && page !== "files");
    if (!isTasks) {
      $("#page").innerHTML = "";
      $("#page").classList.remove("hidden");
      renderPage(page);
    }
    if (page === "tasks") {
      updateActions();
      syncComposer();
      if (state.current) {
        loadTickets(true);
        refreshDetail();
      }
    }
  }

  function pageHead(title, sub) {
    const head = el("div", "page-head");
    const wrap = el("div");
    wrap.appendChild(el("h2", "", title));
    if (sub) wrap.appendChild(el("div", "sub", sub));
    head.appendChild(wrap);
    head.appendChild(el("div", "spacer"));
    return head;
  }

  function pageSkeleton(box, head, count) {
    box.innerHTML = "";
    box.appendChild(head);
    const grid = el("div", "pg-grid");
    for (let i = 0; i < (count || 6); i += 1) {
      const card = el("div", "pg-card");
      const title = el("div", "sk sk-line");
      title.style.width = (46 + (i * 9) % 38) + "%";
      card.appendChild(title);
      const line = el("div", "sk sk-line");
      line.style.width = "86%";
      line.style.height = "9px";
      card.appendChild(line);
      const row = el("div", "sk sk-line");
      row.style.width = "38%";
      row.style.height = "20px";
      row.style.marginTop = "10px";
      card.appendChild(row);
      grid.appendChild(card);
    }
    box.appendChild(grid);
  }

  function renderPage(page) {
    const box = $("#page");
    if (page === "projects") return renderProjectsPage(box);
    if (page === "remote") return renderRemotePage(box);
    if (page === "skills") return renderSkillsPage(box);
    if (page === "library") return renderLibraryPage(box);
    if (page === "connectors") return renderConnectorsPage(box);
    if (page === "automation") return renderAutomationPage(box);
    if (page === "files") return renderFilesPage(box);
    if (page === "explore") return renderExplorePage(box);
  }

  async function renderRemotePage(box) {
    const head = pageHead("助理",
      "通过企业微信 / QQ / 任意 IM 的 Webhook 远程下指令、查看任务和执行结果。");
    pageSkeleton(box, head, 3);
    let channels = [];
    let messages = [];
    try {
      const out = await Promise.all([
        api(API + "/remote/channels"),
        api(API + "/remote/messages?limit=30"),
      ]);
      channels = out[0].items || [];
      messages = out[1].items || [];
    } catch (err) {
      if (state.page !== "remote") return;
      box.innerHTML = "";
      box.appendChild(pageHead("助理", "远程下指令与接收结果。"));
      box.appendChild(el("div", "pg-empty", "加载失败：" + err.message));
      return;
    }
    if (state.page !== "remote") return;
    box.innerHTML = "";
    box.appendChild(head);

    const grid = el("div", "pg-grid");
    channels.forEach((channel) => {
      const card = el("div", "pg-card");
      const titleRow = el("div", "row");
      titleRow.style.marginTop = "0";
      titleRow.appendChild(el("b", "", channel.name));
      titleRow.appendChild(el("span", "badge accent", channel.kind));
      card.appendChild(titleRow);
      card.appendChild(el("p", "", channel.reply_url
        ? "回复到 " + channel.reply_url : "未配置回复地址，只记录消息"));
      const inbound = el("code", "",
        location.origin + "/api/orchestrator/remote/hooks/" + channel.token);
      card.appendChild(inbound);
      const row = el("div", "row");
      const copy = el("button", "btn sm", "复制入站地址");
      copy.onclick = async () => {
        const ok = await copyText(inbound.textContent);
        copy.textContent = ok ? "✓ 已复制" : "复制失败";
        if (ok) toast("入站地址已复制", "ok");
        setTimeout(() => { copy.textContent = "复制入站地址"; }, 1600);
      };
      const del = el("button", "btn sm danger", "删除");
      del.onclick = async () => {
        const ok = await confirmDialog({ title: "删除助理通道",
          body: "删除后该入站地址立即失效，历史消息仍会保留。",
          ok: "删除", danger: true });
        if (!ok) return;
        await busy(del, async () => {
          try {
            await api(API + "/remote/channels/" + channel.id, { method: "DELETE" });
            toast("通道已删除", "ok");
            renderRemotePage(box);
          } catch (err) { toast("删除失败：" + err.message, "err"); }
        });
      };
      row.appendChild(copy);
      row.appendChild(del);
      card.appendChild(row);
      grid.appendChild(card);
    });
    if (!channels.length) {
      const empty = el("div", "pg-empty");
      empty.appendChild(el("b", "", "还没有远程助理"));
      empty.appendChild(document.createTextNode("在下面创建一个通道，把入站地址配置到 IM 机器人"));
      grid.appendChild(empty);
    }
    box.appendChild(grid);

    const form = el("div", "pg-form");
    form.style.marginTop = "18px";
    form.innerHTML =
      '<div class="pop-head"><b>新建助理通道</b><span class="muted">机器人回调到 KnowLens</span></div>' +
      '<label>名称<input id="r-name" placeholder="例如：我的企微助理" autocomplete="off"></label>' +
      '<div class="row2"><label>类型<select id="r-kind">' +
      '<option value="wecom">企业微信</option><option value="qq">QQ</option>' +
      '<option value="generic">通用 IM / Webhook</option></select></label>' +
      '<label>回复地址<input id="r-url" placeholder="https://...（可选）"></label></div>' +
      '<label>签名密钥<input id="r-secret" placeholder="可选，用于校验 X-KnowLens-Signature"></label>' +
      '<div class="form-actions"><button class="btn primary" id="btn-remote">创建助理通道</button>' +
      '<span class="form-note">支持「任务列表」「查看 ID」「继续 ID 要求」「接受 ID」「重试 ID」。</span></div>';
    box.appendChild(form);
    $("#btn-remote").onclick = async (event) => {
      const button = event.currentTarget;
      const name = $("#r-name").value.trim();
      if (!name) { toast("请填写通道名称", "err"); $("#r-name").focus(); return; }
      await busy(button, async () => {
        try {
          await api(API + "/remote/channels", {
            method: "POST", body: JSON.stringify({
              name, kind: $("#r-kind").value,
              reply_url: $("#r-url").value.trim(),
              secret: $("#r-secret").value.trim(),
            }),
          });
          toast("通道已创建", "ok");
          renderRemotePage(box);
        } catch (err) { toast("创建失败：" + err.message, "err"); }
      });
    };

    const log = el("div", "pg-card");
    log.style.marginTop = "16px";
    log.appendChild(el("b", "", "最近消息"));
    if (!messages.length) log.appendChild(el("p", "", "还没有远程消息"));
    messages.forEach((item) => {
      const row = el("div", "activity-row");
      row.style.display = "block";
      const meta = el("div", "muted");
      meta.style.fontSize = "9.5px";
      meta.textContent = (item.created_at || "") + " · " +
        (item.external_user || "远程用户");
      row.appendChild(meta);
      const q = el("div", "");
      q.style.cssText = "font-size:11.5px;margin-top:2px";
      q.appendChild(el("span", "badge", "问"));
      q.appendChild(document.createTextNode(" " + (item.text || "")));
      const a = el("div", "");
      a.style.cssText = "font-size:11.5px;color:var(--text-2);margin-top:2px";
      a.appendChild(el("span", "badge ok", "答"));
      a.appendChild(document.createTextNode(" " + (item.reply || "")));
      row.appendChild(q);
      row.appendChild(a);
      log.appendChild(row);
    });
    box.appendChild(log);
  }

  async function loadProjects() {
    try {
      const out = await api(API + "/projects");
      state.projects = out.items || [];
    } catch (err) { /* quiet */ }
  }

  async function renderProjectsPage(box) {
    const head = pageHead("项目",
      "把一组任务放进同一个项目；每个任务仍有独立会话和工作区。");
    pageSkeleton(box, head, 3);
    await loadProjects();
    if (state.page !== "projects") return;
    box.innerHTML = "";
    box.appendChild(head);
    const grid = el("div", "pg-grid");
    state.projects.forEach((project) => {
      const card = el("div", "pg-card");
      card.style.cursor = "pointer";
      const top = el("div", "row");
      top.style.marginTop = "0";
      top.appendChild(el("b", "", project.name));
      top.appendChild(el("span", "badge", project.my_role || "member"));
      card.appendChild(top);
      card.appendChild(el("p", "", project.description || "项目"));
      const stats = el("p", "");
      stats.style.fontSize = "10.5px";
      stats.textContent = (project.ticket_count || 0) + " 个任务 · 进行中 " +
        (project.open_count || 0) + " · " + (project.member_count || 1) + " 位成员";
      card.appendChild(stats);
      const row = el("div", "row");
      const detail = el("button", "btn sm", "成员与动态");
      detail.onclick = (event) => {
        event.stopPropagation();
        renderProjectDetailPage(box, project.id);
      };
      const open = el("button", "btn sm primary", "打开项目");
      open.onclick = (event) => {
        event.stopPropagation();
        openProject(project.id);
      };
      const del = el("button", "btn sm danger", "删除");
      del.onclick = async (event) => {
        event.stopPropagation();
        const ok = await confirmDialog({ title: "删除项目",
          body: "任务会被移出项目，但不会删除任务和产物。", ok: "删除", danger: true });
        if (!ok) return;
        await busy(del, async () => {
          try {
            await api(API + "/projects/" + project.id, { method: "DELETE" });
            if (state.project === project.id) state.project = "";
            await loadProjects();
            await loadTickets(true);
            toast("项目已删除", "ok");
            renderProjectsPage(box);
          } catch (err) { toast("删除失败：" + err.message, "err"); }
        });
      };
      row.appendChild(detail);
      row.appendChild(open);
      row.appendChild(del);
      card.appendChild(row);
      card.onclick = () => openProject(project.id);
      grid.appendChild(card);
    });
    if (!state.projects.length) {
      const empty = el("div", "pg-empty");
      empty.appendChild(el("b", "", "还没有项目"));
      empty.appendChild(document.createTextNode("把相关任务放进一个项目，成员共享进度"));
      grid.appendChild(empty);
    }
    box.appendChild(grid);

    const form = el("div", "pg-form");
    form.style.marginTop = "18px";
    form.innerHTML =
      '<div class="pop-head"><b>新建项目</b><span class="muted">创建后可以添加成员</span></div>' +
      '<label>项目名称<input id="p-name" placeholder="例如：Q4 经营分析" autocomplete="off"></label>' +
      '<label>描述<input id="p-desc" placeholder="可选"></label>' +
      '<div class="form-actions"><button class="btn primary" id="btn-project">创建项目</button></div>';
    box.appendChild(form);
    $("#p-name").onkeydown = (event) => {
      if (event.isComposing) return;
      if (event.key === "Enter") $("#btn-project").click();
    };
    $("#btn-project").onclick = async (event) => {
      const button = event.currentTarget;
      const name = $("#p-name").value.trim();
      if (!name) { toast("请填写项目名称", "err"); $("#p-name").focus(); return; }
      await busy(button, async () => {
        try {
          await api(API + "/projects", {
            method: "POST", body: JSON.stringify({
              name, description: $("#p-desc").value.trim() }),
          });
          toast("项目已创建", "ok");
          await loadProjects();
          renderProjectsPage(box);
        } catch (err) { toast("创建失败：" + err.message, "err"); }
      });
    };
  }

  async function openProject(projectId) {
    state.project = projectId;
    state.current = null;
    state.detail = null;
    await loadTickets(true);
    switchPage("tasks");
    renderWelcome();
    syncComposer();
    renderFiles({ artifacts: [], workspace: [], ticket: null });
    resetPreviewBox();
  }

  async function renderProjectDetailPage(box, projectId) {
    box.innerHTML = "";
    box.appendChild(pageHead("项目", "成员、角色和动态。"));
    const loading = el("div", "pg-empty", "正在加载项目…");
    box.appendChild(loading);
    let detail;
    let users = [];
    try {
      const out = await Promise.all([
        api(API + "/projects/" + projectId),
        api("/api/platform/users").then((value) => value.items || []).catch(() => []),
      ]);
      detail = out[0];
      users = out[1];
    } catch (err) {
      if (state.page !== "projects") return;
      box.innerHTML = "";
      box.appendChild(el("div", "pg-empty", "加载失败：" + err.message));
      return;
    }
    if (state.page !== "projects") return;
    const project = detail.project;
    box.innerHTML = "";
    const head = pageHead(project.name, project.description || "项目");
    const back = el("button", "btn", "← 返回项目");
    back.onclick = () => renderProjectsPage(box);
    head.appendChild(back);
    const open = el("button", "btn primary", "打开项目任务");
    open.onclick = () => openProject(project.id);
    head.appendChild(open);
    box.appendChild(head);

    const canManage = detail.my_role === "owner";
    const memberCard = el("div", "pg-card");
    const memberHead = el("div", "row");
    memberHead.style.marginTop = "0";
    memberHead.appendChild(el("b", "", "成员 " + detail.members.length));
    memberHead.appendChild(el("span", "badge", "我的角色 " + detail.my_role));
    memberCard.appendChild(memberHead);
    const ownerCount = detail.members.filter((m) => m.role === "owner").length;
    detail.members.forEach((member) => {
      const lastOwner = member.role === "owner" && ownerCount <= 1;
      const row = el("div", "perm-row");
      const name = member.name || member.user_id;
      row.appendChild(el("span", "avatar", String(name).slice(0, 1).toUpperCase()));
      const info = el("span");
      info.appendChild(el("div", "nm", name));
      info.appendChild(el("div", "uid", member.user_id));
      row.appendChild(info);
      if (canManage) {
        const select = el("select");
        select.style.cssText = "border:1px solid var(--line);border-radius:999px;padding:2px 7px;font-size:10.5px;margin-left:auto";
        ["owner", "editor", "viewer"].forEach((role) => {
          const option = el("option", "", role);
          option.value = role;
          option.selected = member.role === role;
          select.appendChild(option);
        });
        select.disabled = lastOwner;
        if (lastOwner) select.title = "至少保留一位 owner";
        select.onchange = async () => {
          try {
            await api(API + "/projects/" + project.id + "/members/" +
              member.user_id, { method: "PATCH",
              body: JSON.stringify({ role: select.value }) });
            toast("角色已更新", "ok");
            renderProjectDetailPage(box, project.id);
          } catch (err) {
            toast("更新失败：" + err.message, "err");
            select.value = member.role;
          }
        };
        row.appendChild(select);
        const del = el("button", "btn sm danger", "移除");
        del.onclick = async () => {
          const ok = await confirmDialog({ title: "移除成员",
            body: "移除后该成员将无法访问这个项目。", ok: "移除", danger: true });
          if (!ok) return;
          await busy(del, async () => {
            try {
              await api(API + "/projects/" + project.id + "/members/" +
                member.user_id, { method: "DELETE" });
              toast("成员已移除", "ok");
              renderProjectDetailPage(box, project.id);
            } catch (err) { toast("移除失败：" + err.message, "err"); }
          });
        };
        if (!lastOwner) row.appendChild(del);
      } else {
        row.appendChild(el("span", "badge", member.role));
      }
      memberCard.appendChild(row);
    });
    if (canManage) {
      const add = el("div", "row");
      add.style.marginTop = "10px";
      const select = el("select");
      select.style.cssText = "border:1px solid var(--line);border-radius:999px;padding:4px 8px;font-size:11px;max-width:200px";
      const memberIds = new Set(detail.members.map((m) => m.user_id));
      users.filter((user) => !memberIds.has(user.id)).forEach((user) => {
        const option = el("option", "", (user.name || user.id) + " · " + user.role);
        option.value = user.id;
        select.appendChild(option);
      });
      const role = el("select");
      role.style.cssText = "border:1px solid var(--line);border-radius:999px;padding:4px 8px;font-size:11px";
      ["editor", "viewer", "owner"].forEach((value) => {
        const option = el("option", "", value);
        option.value = value;
        role.appendChild(option);
      });
      const button = el("button", "btn sm primary", "添加成员");
      button.onclick = async () => {
        if (!select.value) { toast("没有可添加的用户", "info"); return; }
        await busy(button, async () => {
          try {
            await api(API + "/projects/" + project.id + "/members", {
              method: "POST", body: JSON.stringify({
                user_id: select.value, role: role.value }) });
            toast("成员已添加", "ok");
            renderProjectDetailPage(box, project.id);
          } catch (err) { toast("添加失败：" + err.message, "err"); }
        });
      };
      add.appendChild(select);
      add.appendChild(role);
      add.appendChild(button);
      memberCard.appendChild(add);
      if (!users.filter((user) => !memberIds.has(user.id)).length) {
        add.appendChild(el("span", "muted", "所有用户都已加入"));
      }
    }
    box.appendChild(memberCard);

    const activity = el("div", "pg-card");
    activity.style.marginTop = "12px";
    activity.appendChild(el("b", "", "动态"));
    if (!detail.activity.length) activity.appendChild(el("p", "", "还没有动态"));
    detail.activity.slice(0, 40).forEach((item) => {
      const row = el("div", "activity-row");
      row.appendChild(el("span", "t", (item.created_at || "").slice(5, 16)));
      row.appendChild(el("span", "who", item.name || item.user_id || "系统"));
      row.appendChild(el("span", "badge", activityLabel(item.type)));
      const summary = item.payload.title || item.payload.name ||
        item.payload.role || item.payload.status || "";
      if (summary) row.appendChild(el("span", "sum", summary));
      activity.appendChild(row);
    });
    box.appendChild(activity);
  }

  function activityLabel(type) {
    const map = {
      "project/created": "创建项目", "member/added": "添加成员",
      "member/updated": "调整角色", "member/removed": "移除成员",
      "ticket/created": "新建任务", "ticket/working": "开始执行",
      "ticket/review": "待验收", "ticket/done": "已完成",
      "ticket/failed": "失败", "ticket/approval": "审批",
      "ticket/question": "提问", "ticket/artifact": "产物",
      "ticket/retry": "重试", "ticket/reply": "追问",
    };
    return map[type] || type;
  }

  async function renderSkillsPage(box) {
    const head = pageHead("技能", "说明书式技能；任务会自动匹配，也可以在输入框里手动指定。");
    const market = el("a", "btn", "打开技能市场");
    market.href = "/";
    head.appendChild(market);
    pageSkeleton(box, head, 6);
    let rows = [];
    try {
      const out = await api("/api/platform/skills?limit=300");
      rows = out.items || [];
    } catch (err) {
      if (state.page !== "skills") return;
      box.innerHTML = "";
      box.appendChild(head);
      box.appendChild(el("div", "pg-empty", "加载失败：" + err.message));
      return;
    }
    if (state.page !== "skills") return;
    box.innerHTML = "";
    box.appendChild(head);
    const toolbar = el("div", "toolbar");
    const search = el("input");
    search.placeholder = "搜索技能…";
    const count = el("span", "count");
    toolbar.appendChild(search);
    toolbar.appendChild(count);
    box.appendChild(toolbar);
    const grid = el("div", "pg-grid");
    box.appendChild(grid);
    const draw = () => {
      grid.innerHTML = "";
      const query = search.value.trim().toLowerCase();
      const visible = rows.filter((skill) => !query ||
        [skill.name, skill.title, skill.description]
          .some((value) => String(value || "").toLowerCase().includes(query)));
      count.textContent = visible.length + " / " + rows.length;
      if (!visible.length) {
        grid.innerHTML = '<div class="pg-empty"><b>没有匹配的技能</b>到技能市场安装后即可在这里管理</div>';
        return;
      }
      visible.forEach((skill) => {
        const card = el("div", "pg-card");
        const top = el("div", "row");
        top.style.marginTop = "0";
        top.appendChild(el("b", "", skill.name || skill.title));
        const toggle = el("button", "switch" + (skill.enabled ? " on" : ""),
          "");
        toggle.title = skill.enabled ? "点击停用" : "点击启用";
        toggle.onclick = async () => {
          const next = !skill.enabled;
          toggle.classList.toggle("on", next);
          try {
            await api("/api/platform/skills/" + skill.id +
              (next ? "/enable" : "/disable"), { method: "POST" });
            skill.enabled = next;
            toast(next ? "技能已启用" : "技能已停用", "ok");
          } catch (err) {
            toggle.classList.toggle("on", !next);
            toast("操作失败：" + err.message, "err");
          }
        };
        top.appendChild(toggle);
        card.appendChild(top);
        card.appendChild(el("p", "", (skill.description || "说明书式技能").slice(0, 130)));
        const row = el("div", "row");
        row.appendChild(el("span", "badge " + (skill.enabled ? "ok" : ""),
          skill.enabled ? "已启用" : "已停用"));
        if (skill.kind) row.appendChild(el("span", "badge", skill.kind));
        card.appendChild(row);
        grid.appendChild(card);
      });
    };
    search.oninput = draw;
    draw();
  }

  async function renderLibraryPage(box) {
    const head = pageHead("资料库", "任务使用的知识空间与知识库；绑定后会自动检索。");
    const link = el("a", "btn", "打开知识库");
    link.href = "/";
    head.appendChild(link);
    pageSkeleton(box, head, 4);
    let spaces = [];
    let kbs = [];
    try {
      const out = await Promise.all([api("/api/spaces"), api("/api/kbs")]);
      spaces = out[0] || [];
      kbs = out[1].items || [];
    } catch (err) {
      if (state.page !== "library") return;
      box.innerHTML = "";
      box.appendChild(head);
      box.appendChild(el("div", "pg-empty", "加载失败：" + err.message));
      return;
    }
    if (state.page !== "library") return;
    box.innerHTML = "";
    box.appendChild(head);
    const grid = el("div", "pg-grid");
    spaces.forEach((space) => {
      const card = el("div", "pg-card");
      card.appendChild(el("b", "", space.name));
      card.appendChild(el("p", "", (space.description || "知识空间") +
        " · " + (space.lib_count || 0) + " 个库"));
      const row = el("div", "row");
      row.appendChild(el("span", "badge", space.id));
      const use = el("button", "btn sm", "绑定到新任务");
      use.onclick = () => {
        state.space = space.id;
        state.current = null;
        switchPage("tasks");
        renderWelcome();
        syncComposer();
        $("#goal").focus();
        toast("已选择资料库 " + space.name, "ok");
      };
      row.appendChild(use);
      card.appendChild(row);
      grid.appendChild(card);
    });
    kbs.forEach((kb) => {
      const card = el("div", "pg-card");
      card.appendChild(el("b", "", kb.name));
      card.appendChild(el("p", "", (kb.description || "知识库") +
        " · " + (kb.documents || 0) + " 文档 / " + (kb.chunks || 0) + " 分块"));
      const row = el("div", "row");
      row.appendChild(el("span", "badge ok", "可用"));
      const open = el("a", "btn sm", "打开");
      open.href = "/";
      row.appendChild(open);
      card.appendChild(row);
      grid.appendChild(card);
    });
    if (!grid.children.length) {
      grid.innerHTML = '<div class="pg-empty"><b>还没有资料库</b>先去知识空间导入文档</div>';
    }
    box.appendChild(grid);
  }

  function renderConnectorsPage(box) {
    box.innerHTML = "";
    box.appendChild(pageHead("连接器",
      "推送任务结果到应用内 / Webhook / 企微 / Slack；或从腾讯文档 / ima / 乐享同步文档。"));
    const grid = el("div", "pg-grid");
    state.connectors.forEach((connector) => {
      const card = el("div", "pg-card");
      const top = el("div", "row");
      top.style.marginTop = "0";
      top.appendChild(el("b", "", connector.name));
      top.appendChild(el("span", "badge", connector.kind));
      card.appendChild(top);
      card.appendChild(el("p", "", connector.config && connector.config.url
        ? connector.config.url
        : connector.config && connector.config.list_url
          ? connector.config.list_url : "应用内通知"));
      const row = el("div", "row");
      const docKind = ["tencent_docs", "ima", "lexiang"].includes(connector.kind);
      if (!docKind) {
        const test = el("button", "btn sm", "发送测试");
        test.onclick = () => busy(test, async () => {
          try {
            const out = await api(API + "/connectors/" + connector.id +
              "/test", { method: "POST" });
            toast(out.ok ? "测试消息已发送" : "测试发送失败", out.ok ? "ok" : "err");
          } catch (err) { toast("测试失败：" + err.message, "err"); }
        });
        row.appendChild(test);
      } else {
        const sync = el("button", "btn sm", "同步文档");
        sync.onclick = () => busy(sync, async () => {
          try {
            const out = await api(API + "/connectors/" + connector.id +
              "/sync", { method: "POST", body: JSON.stringify({ limit: 20 }) });
            await loadWorkspaces();
            toast("已导入 " + (out.imported || []).length + " 篇到工作区 " +
              out.workspace, "ok");
          } catch (err) { toast("同步失败：" + err.message, "err"); }
        });
        row.appendChild(sync);
      }
      const del = el("button", "btn sm danger", "删除");
      del.onclick = async () => {
        const ok = await confirmDialog({ title: "删除连接器",
          body: "删除后将不再推送或同步。", ok: "删除", danger: true });
        if (!ok) return;
        await busy(del, async () => {
          try {
            await api(API + "/connectors/" + connector.id, { method: "DELETE" });
            await loadConnectors();
            toast("连接器已删除", "ok");
            renderConnectorsPage(box);
          } catch (err) { toast("删除失败：" + err.message, "err"); }
        });
      };
      row.appendChild(del);
      card.appendChild(row);
      grid.appendChild(card);
    });
    if (!state.connectors.length) {
      const empty = el("div", "pg-empty");
      empty.appendChild(el("b", "", "还没有连接器"));
      empty.appendChild(document.createTextNode("连接 IM 或文档源，让任务结果自动送达"));
      grid.appendChild(empty);
    }
    box.appendChild(grid);

    const form = el("div", "pg-form");
    form.style.marginTop = "18px";
    form.innerHTML =
      '<div class="pop-head"><b>添加连接器</b><span class="muted">推送结果或同步文档</span></div>' +
      '<label>名称<input id="c-name" placeholder="例如：企业微信群机器人" autocomplete="off"></label>' +
      '<div class="row2"><label>类型<select id="c-kind">' +
      '<option value="inapp">应用内通知</option><option value="webhook">Webhook</option>' +
      '<option value="wecom">企业微信</option><option value="slack">Slack</option>' +
      '<option value="tencent_docs">腾讯文档</option><option value="ima">ima 知识库</option>' +
      '<option value="lexiang">乐享知识库</option>' +
      '</select></label><label id="c-secret-wrap">签名密钥<input id="c-secret" placeholder="可选"></label></div>' +
      '<label id="c-url-wrap">Webhook URL<input id="c-url" placeholder="https://"></label>' +
      '<div id="c-doc-fields" class="hidden" style="display:flex;flex-direction:column;gap:10px">' +
      '<label>文档源地址<input id="c-list" placeholder="https://gateway/documents（腾讯文档/ima/乐享）"></label>' +
      '<div class="row2"><label>访问令牌<input id="c-token" placeholder="已有 Bearer token（可选）"></label>' +
      '<label>目标工作区<input id="c-ws" placeholder="默认 source-名称"></label></div>' +
      '<button class="btn sm" id="c-oauth-toggle" type="button">使用 OAuth 客户端凭据</button>' +
      '<div id="c-oauth" class="hidden" style="display:flex;flex-direction:column;gap:10px">' +
      '<label>OAuth token 地址<input id="c-token-url" placeholder="https://gateway/oauth/token"></label>' +
      '<div class="row2"><label>Client ID<input id="c-client-id"></label>' +
      '<label>Client Secret<input id="c-client-secret"></label></div></div></div>' +
      '<div class="form-actions"><button class="btn primary" id="btn-connector">添加连接器</button>' +
      '<span class="form-note">Webhook 会带 X-KnowLens-Signature HMAC 签名。</span></div>';
    box.appendChild(form);
    const kindSelect = $("#c-kind");
    const updateForm = () => {
      const kind = kindSelect.value;
      const docKind = ["tencent_docs", "ima", "lexiang"].includes(kind);
      $("#c-doc-fields").classList.toggle("hidden", !docKind);
      $("#c-url-wrap").classList.toggle("hidden", docKind || kind === "inapp");
      $("#c-secret-wrap").classList.toggle("hidden", docKind || kind === "inapp");
    };
    kindSelect.onchange = updateForm;
    $("#c-oauth-toggle").onclick = () => {
      $("#c-oauth").classList.toggle("hidden");
    };
    updateForm();
    $("#btn-connector").onclick = createConnector;
  }

  async function createConnector() {
    const kind = $("#c-kind").value;
    const docKind = ["tencent_docs", "ima", "lexiang"].includes(kind);
    const body = {
      name: $("#c-name").value.trim() || kind, kind,
      config: docKind
        ? { list_url: $("#c-list").value.trim(),
            token: $("#c-token").value.trim(),
            token_url: $("#c-token-url").value.trim(),
            client_id: $("#c-client-id").value.trim(),
            client_secret: $("#c-client-secret").value.trim(),
            target_workspace: $("#c-ws").value.trim() }
        : kind !== "inapp"
          ? { url: $("#c-url").value.trim(),
              secret: $("#c-secret").value.trim() }
          : {},
    };
    if (docKind && !body.config.list_url) { toast("请填写文档源地址", "err"); $("#c-list").focus(); return; }
    if (!docKind && kind !== "inapp" && !body.config.url) {
      toast("请填写 Webhook URL", "err"); $("#c-url").focus(); return;
    }
    const button = $("#btn-connector");
    await busy(button, async () => {
      try {
        await api(API + "/connectors", { method: "POST", body: JSON.stringify(body) });
        await loadConnectors();
        toast("连接器已添加", "ok");
        renderPage("connectors");
      } catch (err) { toast("添加失败：" + err.message, "err"); }
    });
  }

  function humanCron(cron) {
    const map = {
      "0 9 * * *": "每天 09:00", "0 18 * * *": "每天 18:00",
      "0 9 * * 1": "每周一 09:00", "0 18 * * 1-5": "工作日 18:00",
      "0 * * * *": "每小时", "*/30 * * * *": "每 30 分钟",
    };
    return map[cron] || ("cron " + cron);
  }

  function renderAutomationPage(box) {
    box.innerHTML = "";
    box.appendChild(pageHead("自动化",
      "周期任务按 cron、单次任务按日期时间触发，创建独立任务并按连接器推送结果。"));
    const grid = el("div", "pg-grid");
    state.triggers.forEach((trigger) => {
      const card = el("div", "pg-card");
      const top = el("div", "row");
      top.style.marginTop = "0";
      top.appendChild(el("b", "", trigger.name));
      const toggle = el("button", "switch" + (trigger.enabled ? " on" : ""));
      toggle.title = trigger.enabled ? "点击停用" : "点击启用";
      toggle.onclick = async () => {
        const next = !trigger.enabled;
        toggle.classList.toggle("on", next);
        try {
          await api(API + "/triggers/" + trigger.id, {
            method: "PATCH", body: JSON.stringify({ enabled: next }) });
          trigger.enabled = next;
          toast(next ? "已启用" : "已停用", "ok");
        } catch (err) {
          toggle.classList.toggle("on", !next);
          toast("操作失败：" + err.message, "err");
        }
      };
      top.appendChild(toggle);
      card.appendChild(top);
      card.appendChild(el("p", "", (trigger.goal || "").slice(0, 110)));
      const schedule = el("code", "", trigger.kind === "once"
        ? "单次 · " + (trigger.next_run || "已执行")
        : humanCron(trigger.cron) + " · 下次 " + (trigger.next_run || "—"));
      card.appendChild(schedule);
      const row = el("div", "row");
      const runs = el("button", "btn sm", "运行记录");
      runs.onclick = () => busy(runs, async () => {
        const existing = card.querySelector(".trigger-runs");
        if (existing) { existing.remove(); return; }
        try {
          const out = await api(API + "/triggers/" + trigger.id + "/runs");
          const list = el("div", "trigger-runs");
          if (!out.items.length) list.appendChild(el("div", "muted", "还没有运行记录"));
          out.items.slice(0, 10).forEach((item) => {
            const line = el("button", "file-mini");
            line.appendChild(el("span", "dot " + item.status));
            line.appendChild(el("span", "n", item.title));
            line.appendChild(el("span", "k", statusLabel(item.status) + " · " +
              (item.updated_at || "").slice(5, 16)));
            line.onclick = () => {
              switchPage("tasks");
              openTicket(item.id);
            };
            list.appendChild(line);
          });
          card.appendChild(list);
        } catch (err) { toast("加载记录失败：" + err.message, "err"); }
      });
      const run = el("button", "btn sm primary", "立即运行");
      run.onclick = () => busy(run, async () => {
        try {
          const ticket = await api(API + "/triggers/" + trigger.id + "/run",
            { method: "POST" });
          await loadTickets(true);
          switchPage("tasks");
          await openTicket(ticket.id);
          toast("已触发", "ok");
        } catch (err) { toast("触发失败：" + err.message, "err"); }
      });
      const del = el("button", "btn sm danger", "删除");
      del.onclick = async () => {
        const ok = await confirmDialog({ title: "删除自动化",
          body: "已触发的任务会保留。", ok: "删除", danger: true });
        if (!ok) return;
        await busy(del, async () => {
          try {
            await api(API + "/triggers/" + trigger.id, { method: "DELETE" });
            await loadTriggers();
            toast("已删除", "ok");
            renderAutomationPage(box);
          } catch (err) { toast("删除失败：" + err.message, "err"); }
        });
      };
      row.appendChild(runs);
      row.appendChild(run);
      row.appendChild(del);
      card.appendChild(row);
      grid.appendChild(card);
    });
    if (!state.triggers.length) {
      const empty = el("div", "pg-empty");
      empty.appendChild(el("b", "", "还没有自动化"));
      empty.appendChild(document.createTextNode("创建一个周期任务，让数字员工按时交付"));
      grid.appendChild(empty);
    }
    box.appendChild(grid);

    const form = el("div", "pg-form");
    form.style.marginTop = "18px";
    form.innerHTML =
      '<div class="pop-head"><b>新建自动化</b><span class="muted">按时间自动创建任务</span></div>' +
      '<label>名称<input id="t-name" placeholder="例如：每日经营简报" autocomplete="off"></label>' +
      '<label>任务目标<textarea id="t-goal" rows="3" placeholder="每次触发时要完成的目标"></textarea></label>' +
      '<div class="row2"><label>类型<select id="t-kind">' +
      '<option value="schedule">周期任务</option><option value="once">单次任务</option>' +
      '</select></label><label>模式<select id="t-mode"><option value="craft">Craft</option>' +
      '<option value="ask">Ask</option><option value="plan">Plan</option></select></label></div>' +
      '<div id="t-cron-wrap"><label>执行时间（cron）<input id="t-cron" placeholder="0 9 * * *"></label>' +
      '<div class="cron-presets" style="display:flex;gap:5px;flex-wrap:wrap;margin-top:6px">' +
      '<button class="btn sm" data-cron="0 9 * * *" type="button">每天 9:00</button>' +
      '<button class="btn sm" data-cron="0 18 * * 1-5" type="button">工作日 18:00</button>' +
      '<button class="btn sm" data-cron="0 9 * * 1" type="button">每周一 9:00</button>' +
      '<button class="btn sm" data-cron="0 * * * *" type="button">每小时</button>' +
      '</div></div>' +
      '<label id="t-once-wrap" class="hidden">执行时间<input id="t-run" type="datetime-local"></label>' +
      '<label>连接器<select id="t-connector"><option value="">不推送</option></select></label>' +
      '<div class="form-actions"><button class="btn primary" id="btn-trigger">创建自动化</button>' +
      '<span class="form-note">周期任务用 cron（分 时 日 月 周）；单次任务执行一次后停用。</span></div>';
    box.appendChild(form);
    renderConnectorSelect($("#t-connector"));
    $("#t-kind").onchange = () => {
      const once = $("#t-kind").value === "once";
      $("#t-cron-wrap").classList.toggle("hidden", once);
      $("#t-once-wrap").classList.toggle("hidden", !once);
      if (once && !$("#t-run").value) {
        const date = new Date(Date.now() + 3600000);
        date.setMinutes(0, 0, 0);
        const pad = (value) => String(value).padStart(2, "0");
        $("#t-run").value = date.getFullYear() + "-" + pad(date.getMonth() + 1) +
          "-" + pad(date.getDate()) + "T" + pad(date.getHours()) + ":00";
      }
    };
    const cronInput = $("#t-cron");
    $$("#t-cron-wrap [data-cron]").forEach((node) => {
      node.onclick = () => {
        cronInput.value = node.dataset.cron;
        $$("#t-cron-wrap [data-cron]").forEach((other) =>
          other.classList.toggle("primary", other === node));
      };
    });
    $("#btn-trigger").onclick = async (event) => {
      const button = event.currentTarget;
      const kind = $("#t-kind").value;
      const runAt = ($("#t-run").value || "").replace("T", " ");
      const body = {
        name: $("#t-name").value.trim() || "自动化任务",
        goal: $("#t-goal").value.trim(),
        kind,
        cron: kind === "schedule" ? cronInput.value.trim() : "",
        run_at: kind === "once" ? (runAt.length === 16 ? runAt + ":00" : runAt) : "",
        mode: $("#t-mode").value,
        connector_id: $("#t-connector").value,
      };
      if (!body.goal) { toast("请填写任务目标", "err"); $("#t-goal").focus(); return; }
      if (kind === "schedule" && !body.cron) {
        toast("请填写 cron 或选择预设", "err"); cronInput.focus(); return;
      }
      if (kind === "once" && !body.run_at) { toast("请选择执行时间", "err"); return; }
      await busy(button, async () => {
        try {
          await api(API + "/triggers", { method: "POST", body: JSON.stringify(body) });
          await loadTriggers();
          toast("自动化已创建", "ok");
          renderAutomationPage(box);
        } catch (err) { toast("创建失败：" + err.message, "err"); }
      });
    };
  }

  async function renderFilesPage(box) {
    box.innerHTML = "";
    const head = pageHead("文件", "所有任务生成的产物；点击卡片在右侧预览。");
    const grid = el("div", "pg-grid");
    box.appendChild(head);
    const toolbar = el("div", "toolbar");
    const search = el("input");
    search.placeholder = "搜索文件名…";
    const count = el("span", "count", "加载中…");
    toolbar.appendChild(search);
    toolbar.appendChild(count);
    box.appendChild(toolbar);
    box.appendChild(grid);
    let items = [];
    try {
      const out = await api("/api/harness/artifacts?limit=200");
      items = out.items || [];
    } catch (e) {
      if (state.page !== "files") return;
      count.textContent = "";
      grid.innerHTML = '<div class="pg-empty">加载失败：' + esc(e.message) + "</div>";
      return;
    }
    if (state.page !== "files") return;
    const draw = () => {
      grid.innerHTML = "";
      const query = search.value.trim().toLowerCase();
      const visible = items.filter((item) => !query ||
        String(item.name || "").toLowerCase().includes(query));
      count.textContent = visible.length + " 个文件";
      if (!visible.length) {
        grid.innerHTML = '<div class="pg-empty"><b>还没有生成文件</b>执行任务后，产物会出现在这里</div>';
        return;
      }
      visible.forEach((item) => {
        const card = el("div", "pg-card");
        card.style.cursor = "pointer";
        const top = el("div", "row");
        top.style.marginTop = "0";
        top.appendChild(el("span", "badge accent", fileGlyph(item.name, item.kind)));
        top.appendChild(el("b", "", item.name || item.id));
        card.appendChild(top);
        const meta = el("p", "", (item.session_title || item.session_id || "") +
          " · " + fmtBytes(item.bytes || 0));
        card.appendChild(meta);
        const row = el("div", "row");
        row.appendChild(el("span", "badge", item.kind || "text"));
        row.appendChild(el("span", "muted", (item.created_at || "").slice(0, 16)));
        const open = el("button", "btn sm", "预览");
        open.onclick = (event) => {
          event.stopPropagation();
          previewFile({ type: "artifact", id: item.id, name: item.name,
            kind: item.kind || "text", bytes: item.bytes || 0,
            ticketId: owner ? owner.id : "", sessionId: item.session_id },
            { silent: true });
        };
        row.appendChild(open);
        card.appendChild(row);
        const owner = state.tickets.find((ticket) =>
          ticket.session_id && ticket.session_id === item.session_id);
        card.onclick = () => previewFile({ type: "artifact", id: item.id,
          name: item.name, kind: item.kind || "text", bytes: item.bytes || 0,
          ticketId: owner ? owner.id : "", sessionId: item.session_id },
          { silent: true });
        grid.appendChild(card);
      });
    };
    search.oninput = draw;
    draw();
  }

  function renderExplorePage(box) {
    box.innerHTML = "";
    box.appendChild(pageHead("探索", "预置场景模板，点一下就能开工。"));
    const grid = el("div", "pg-grid");
    const templates = [
      ["✎", "每周经营简报", "检索本周经营数据，计算关键指标，生成一份可发群的周报并保存为 Word。", "生成 Word 周报"],
      ["▤", "制度问答报告", "检索本空间制度文档，整理常见问题与出处，输出 markdown 报告。", "整理制度报告"],
      ["▢", "文件归档", "扫描工作区文件，按类型和日期归档，输出归档清单。", "归档工作区文件"],
      ["⇄", "数据对账", "读取工作区表格，核对两边的关键字段，输出差异清单和结论。", "做一次数据对账"],
      ["◌", "知识缺口盘点", "盘点最近入库文档，列出缺失的资料和待补充问题。", "盘点知识缺口"],
      ["✧", "会议纪要转行动项", "读取会议纪要，提取决议、负责人和截止时间，生成行动项表格。", "提取行动项"],
    ];
    templates.forEach(([icon, name, goal, label]) => {
      const card = el("div", "pg-card");
      card.style.cursor = "pointer";
      const top = el("div", "row");
      top.style.marginTop = "0";
      top.appendChild(el("span", "badge accent", icon));
      top.appendChild(el("b", "", name));
      card.appendChild(top);
      card.appendChild(el("p", "", goal));
      const row = el("div", "row");
      const use = el("button", "btn sm primary", label);
      use.onclick = (event) => {
        event.stopPropagation();
        useTemplate(goal);
      };
      row.appendChild(use);
      card.appendChild(row);
      card.onclick = () => useTemplate(goal);
      grid.appendChild(card);
    });
    box.appendChild(grid);
  }

  function useTemplate(goal) {
    switchPage("tasks");
    newTask();
    $("#goal").value = goal;
    autosize();
    updateSendState();
    $("#goal").focus();
  }

  /* ── loaders ── */
  async function loadConfig() {
    const results = await Promise.allSettled([
      api("/api/platform/skills?enabled=1&limit=200"),
      api("/api/spaces"),
      api("/api/platform/agents?status=published&limit=100"),
      api("/api/platform/experts?status=published&limit=100"),
      api(API + "/connectors"),
      api("/api/platform/models?kind=chat"),
    ]);
    const value = (index, fallback) => results[index].status === "fulfilled"
      ? results[index].value : fallback;
    const skills = value(0, { items: [] });
    const spaces = value(1, []);
    const agents = value(2, { items: [] });
    const experts = value(3, { items: [] });
    const connectors = value(4, { items: [] });
    const models = value(5, { items: [] });
    state.skills = skills.items || [];
    state.spaces = spaces || [];
    state.agents = agents.items || [];
    state.experts = experts.items || [];
    state.connectors = connectors.items || [];
    state.models = models.items || [];
    renderSkillPicker();
    renderModelMenu();
    renderAgentMenu();
    renderSpaceMenu();
    syncComposer();
  }

  async function loadConnectors() {
    try {
      const out = await api(API + "/connectors");
      state.connectors = out.items || [];
    } catch (err) { /* quiet */ }
  }

  async function loadTriggers() {
    try {
      const out = await api(API + "/triggers");
      state.triggers = out.items || [];
    } catch (err) { /* quiet */ }
  }

  function renderConnectorSelect(select) {
    select.innerHTML = '<option value="">不推送</option>';
    state.connectors.forEach((connector) => {
      const option = el("option", "", connector.name + " · " + connector.kind);
      option.value = connector.id;
      select.appendChild(option);
    });
  }

  /* ── command palette ── */
  const PAGE_LABELS = {
    tasks: "任务", projects: "项目", remote: "助理", skills: "技能",
    library: "资料库", connectors: "连接器", automation: "自动化",
    files: "文件", explore: "探索",
  };

  function paletteSource() {
    const actions = [
      { icon: "＋", title: "新建任务", meta: "⌘N", run: newTask },
      { icon: "▥", title: "显示 / 隐藏结果面板", meta: "面板", run: () => {
        $("#app").classList.toggle("result-hidden");
      } },
      { icon: "◷", title: "打开运行控制台", meta: "Harness", run: () => { location.href = "/harness"; } },
      { icon: "⌂", title: "返回工作台首页", meta: "首页", run: () => { location.href = "/"; } },
    ];
    ["ask", "craft", "plan"].forEach((mode) => {
      actions.push({ icon: "◈", title: "切换到 " + mode.toUpperCase() + " 模式",
        meta: MODE_DESC[mode], run: () => {
          state.mode = mode;
          syncComposer();
          toast(MODE_DESC[mode], "info");
        } });
    });
    const pages = PAGES.map((page) => ({
      icon: "▤", title: "打开" + PAGE_LABELS[page], meta: "页面",
      run: () => switchPage(page),
    }));
    const tickets = state.tickets.map((ticket) => ({
      icon: "◇", title: ticket.title || ticket.goal,
      meta: statusLabel(ticket.status) + " · " + relativeTime(ticket.updated_at || ticket.created_at),
      run: () => { switchPage("tasks"); openTicket(ticket.id); },
    }));
    return [
      { group: "操作", items: actions },
      { group: "页面", items: pages },
      { group: "任务", items: tickets },
    ];
  }

  function openPalette() {
    $("#palette").classList.remove("hidden");
    const input = $("#palette-input");
    input.value = "";
    state.paletteIndex = 0;
    renderPalette();
    setTimeout(() => input.focus(), 20);
  }

  function closePalette() {
    $("#palette").classList.add("hidden");
  }

  function renderPalette() {
    const query = ($("#palette-input").value || "").trim().toLowerCase();
    const box = $("#palette-list");
    box.innerHTML = "";
    const items = [];
    paletteSource().forEach((group) => {
      const rows = group.items.filter((item) => !query ||
        (item.title + " " + (item.meta || "")).toLowerCase().includes(query));
      if (!rows.length) return;
      box.appendChild(el("div", "palette-group", group.group));
      rows.forEach((item) => {
        const index = items.length;
        const row = el("button", "palette-item" +
          (index === state.paletteIndex ? " sel" : ""));
        row.appendChild(el("span", "pi", item.icon));
        row.appendChild(el("span", "pt", item.title));
        if (item.meta) row.appendChild(el("span", "pk", item.meta));
        row.onclick = () => { closePalette(); item.run(); };
        row.onmouseenter = () => {
          state.paletteIndex = index;
          $$("#palette-list .palette-item").forEach((node, i) =>
            node.classList.toggle("sel", i === index));
        };
        items.push(item);
        box.appendChild(row);
      });
    });
    state.paletteItems = items;
    if (!items.length) {
      box.appendChild(el("div", "pg-empty", "没有匹配项"));
    }
    if (state.paletteIndex >= items.length) state.paletteIndex = 0;
    movePaletteSelection();
  }

  function movePaletteSelection() {
    $$("#palette-list .palette-item").forEach((node, i) =>
      node.classList.toggle("sel", i === state.paletteIndex));
    const active = $$("#palette-list .palette-item")[state.paletteIndex];
    if (active) active.scrollIntoView({ block: "nearest" });
  }

  function runPaletteSelection() {
    const item = state.paletteItems[state.paletteIndex];
    if (!item) return;
    closePalette();
    item.run();
  }

  /* ── resizer ── */
  function setupResizer() {
    const handle = $("#result-resizer");
    if (!handle) return;
    const saved = Number(localStorage.getItem("knowlens.resultWidth"));
    if (saved >= 300) setResultWidth(saved);
    let resizing = false;
    let startX = 0;
    let startWidth = 0;
    handle.addEventListener("pointerdown", (event) => {
      if (window.innerWidth <= 1080) return;
      resizing = true;
      startX = event.clientX;
      startWidth = $("#result").getBoundingClientRect().width;
      handle.setPointerCapture(event.pointerId);
      document.body.style.cursor = "col-resize";
      document.body.style.userSelect = "none";
      event.preventDefault();
    });
    handle.addEventListener("pointermove", (event) => {
      if (!resizing) return;
      const max = Math.min(760, window.innerWidth - 560);
      const width = Math.max(300, Math.min(max, startWidth - (event.clientX - startX)));
      setResultWidth(width);
    });
    const stop = () => {
      if (!resizing) return;
      resizing = false;
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      localStorage.setItem("knowlens.resultWidth",
        Math.round($("#result").getBoundingClientRect().width));
    };
    handle.addEventListener("pointerup", stop);
    handle.addEventListener("pointercancel", stop);
    handle.ondblclick = () => {
      setResultWidth(400);
      localStorage.setItem("knowlens.resultWidth", "400");
    };
  }

  function setResultWidth(width) {
    document.documentElement.style.setProperty("--result-w", Math.round(width) + "px");
  }

  /* ── bind ── */
  function bind() {
    $("#btn-new").onclick = newTask;
    $("#btn-send").onclick = send;
    $("#btn-accept").onclick = (event) => act("accept", event.currentTarget);
    $("#btn-retry").onclick = (event) => act("retry", event.currentTarget);
    $("#btn-stop").onclick = (event) => act("stop", event.currentTarget);
    $("#btn-result").onclick = () => {
      if (window.innerWidth <= 820) { showResultPanel(); return; }
      if (window.innerWidth <= 1080) {
        $("#app").classList.toggle("side-result");
        return;
      }
      $("#app").classList.toggle("result-hidden");
    };
    $("#result-close").onclick = () => {
      if (window.innerWidth <= 820) $("#app").classList.remove("mobile-result");
      else if (window.innerWidth <= 1080) $("#app").classList.remove("side-result");
      else $("#app").classList.add("result-hidden");
    };
    $("#m-board").onclick = () => $("#app").classList.toggle("mobile-board");
    $("#mobile-mask").onclick = () => $("#app").classList.remove("mobile-board");
    $("#m-result").onclick = () => {
      $("#app").classList.remove("result-hidden");
      $("#app").classList.add("mobile-result");
    };

    $("#c-plus").onclick = (event) => {
      event.stopPropagation();
      toggleMenu("#plus-menu", event.currentTarget);
    };
    $("#c-model").onclick = (event) => {
      event.stopPropagation();
      if (!state.current) toggleMenu("#model-menu", event.currentTarget);
    };
    $("#c-agent").onclick = (event) => {
      event.stopPropagation();
      if (!state.current) toggleMenu("#agent-menu", event.currentTarget);
    };
    $("#c-space").onclick = (event) => {
      event.stopPropagation();
      if (!state.current) toggleMenu("#space-menu", event.currentTarget);
    };
    $$("#plus-menu .menu-item").forEach((item) => {
      item.onclick = () => {
        const actName = item.dataset.act;
        if (actName === "attach") {
          closeMenus();
          $("#attach-input").click();
        } else if (actName === "skills") {
          if (state.current) { toast("任务已创建，技能在新建时选择", "info"); return; }
          closeMenus();
          $("#skill-pop").classList.remove("hidden");
          $("#skill-search").value = "";
          renderSkillPicker();
          setTimeout(() => $("#skill-search").focus(), 20);
        } else if (actName === "workspace") {
          if (state.current) { toast("任务已创建，工作目录不能更换", "info"); return; }
          closeMenus();
          renderWorkspacePicker();
          $("#ws-pop").classList.remove("hidden");
        } else if (actName === "space") {
          if (state.current) { toast("任务已创建，资料库不能更换", "info"); return; }
          closeMenus();
          $("#space-menu").classList.remove("hidden");
          positionPop($("#space-menu"), $("#c-plus"));
        } else if (actName === "approval") {
          if (state.current) { toast("任务已创建，执行权限不能更换", "info"); return; }
          closeMenus();
          $("#approval-menu").classList.remove("hidden");
          positionPop($("#approval-menu"), $("#c-plus"));
        }
      };
    });
    $("#skill-search").oninput = renderSkillPicker;
    $$("#approval-menu [data-approval]").forEach((node) => {
      node.onclick = () => {
        state.approval = node.dataset.approval;
        closeMenus();
        syncComposer();
        toast(state.approval === "confirm" ? "写入文件前会先向你确认" : "将自动执行", "info");
      };
    });
    $("#skill-manage").onclick = (event) => {
      event.preventDefault();
      closeMenus();
      switchPage("skills");
    };
    $("#ws-auto").onclick = () => {
      state.workspace = "";
      syncComposer();
      $("#ws-pop").classList.add("hidden");
    };
    $("#ws-create").onclick = async (event) => {
      const button = event.currentTarget;
      const name = $("#ws-name").value.trim();
      if (!name) { toast("请填写工作区名称", "err"); $("#ws-name").focus(); return; }
      await busy(button, async () => {
        try {
          await api("/api/harness/workspaces", {
            method: "POST", body: JSON.stringify({ name }),
          });
          state.workspace = name;
          $("#ws-name").value = "";
          await loadWorkspaces();
          syncComposer();
          renderWorkspacePicker();
          toast("工作区已创建", "ok");
        } catch (err) { toast("创建失败：" + err.message, "err"); }
      });
    };
    $("#ws-import").onclick = () => $("#ws-files").click();
    $("#ws-files").onchange = (event) => {
      importWorkspace(event.target.files);
      event.target.value = "";
    };
    $("#attach-input").onchange = (event) => {
      uploadAttachments(event.target.files);
      event.target.value = "";
    };

    $$('#filters .filter[data-status]').forEach((node) => {
      node.onclick = () => {
        state.filter = node.dataset.status;
        $$('#filters .filter[data-status]').forEach((other) =>
          other.classList.toggle("active", other === node));
        renderTickets();
      };
    });
    $("#task-search").oninput = (event) => {
      state.search = event.target.value;
      renderTickets();
    };
    $("#task-search").onkeydown = (event) => {
      if (event.key === "Escape") {
        event.target.value = "";
        state.search = "";
        renderTickets();
      }
    };
    $("#project-clear").onclick = async () => {
      state.project = "";
      await loadTickets();
      renderTickets();
    };
    $$(".nav-btn").forEach((node) => {
      node.onclick = () => {
        $("#app").classList.remove("mobile-board");
        switchPage(node.dataset.page);
      };
    });
    $$("#mode-seg button").forEach((node) => {
      node.onclick = () => {
        if (node.disabled) return;
        state.mode = node.dataset.mode;
        syncComposer();
      };
    });
    $$("#result-tabs button").forEach((node) => {
      node.onclick = () => setResultTab(node.dataset.rtab);
    });
    $("#preview-copy").onclick = async () => {
      const ok = await copyText(state.previewText || "");
      toast(ok ? "已复制内容" : "复制失败", ok ? "ok" : "err");
    };

    $("#goal").addEventListener("keydown", (event) => {
      if (event.isComposing) return;
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        send();
      }
    });
    $("#goal").addEventListener("input", () => {
      autosize();
      updateSendState();
    });
    $("#goal").addEventListener("paste", (event) => {
      const files = event.clipboardData && event.clipboardData.files;
      if (files && files.length) {
        event.preventDefault();
        uploadAttachments(files);
      }
    });

    const box = $("#composer-box");
    const hasFiles = (event) => event.dataTransfer &&
      Array.from(event.dataTransfer.types || []).includes("Files");
    box.addEventListener("dragenter", (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      if (!state.current) box.classList.add("dragging");
    });
    box.addEventListener("dragover", (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
    });
    box.addEventListener("dragleave", (event) => {
      if (box.contains(event.relatedTarget)) return;
      box.classList.remove("dragging");
    });
    box.addEventListener("drop", (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      box.classList.remove("dragging");
      uploadAttachments(event.dataTransfer.files);
    });
    ["dragover", "drop"].forEach((name) => {
      window.addEventListener(name, (event) => {
        if (hasFiles(event)) event.preventDefault();
      });
    });

    document.addEventListener("click", (event) => {
      if (event.target.closest("#skill-pop") || event.target.closest("#ws-pop")) return;
      if (event.target.closest("#plus-menu") || event.target.closest("#model-menu") ||
          event.target.closest("#agent-menu") || event.target.closest("#space-menu") ||
          event.target.closest("#approval-menu")) return;
      if (event.target.closest("#c-plus") || event.target.closest("#c-model") ||
          event.target.closest("#c-agent") || event.target.closest("#c-space")) return;
      closeMenus();
    });

    $("#dialog-cancel").onclick = () => {
      if (state.dialogResolve) state.dialogResolve(false);
    };
    $("#dialog-ok").onclick = () => {
      if (state.dialogResolve) state.dialogResolve(true);
    };
    $("#palette").onclick = (event) => {
      if (event.target === $("#palette")) closePalette();
    };
    $("#palette-input").oninput = () => {
      state.paletteIndex = 0;
      renderPalette();
    };
    $("#palette-input").onkeydown = (event) => {
      if (event.isComposing) return;
      if (event.key === "ArrowDown") {
        event.preventDefault();
        state.paletteIndex = Math.min(state.paletteIndex + 1,
          Math.max(0, state.paletteItems.length - 1));
        movePaletteSelection();
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        state.paletteIndex = Math.max(0, state.paletteIndex - 1);
        movePaletteSelection();
      } else if (event.key === "Enter") {
        event.preventDefault();
        runPaletteSelection();
      } else if (event.key === "Escape") {
        event.preventDefault();
        closePalette();
      }
    };
    $("#modal-close").onclick = () => $("#modal").classList.add("hidden");

    document.addEventListener("keydown", (event) => {
      const mod = event.metaKey || event.ctrlKey;
      if (mod && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if ($("#palette").classList.contains("hidden")) openPalette();
        else closePalette();
      } else if (event.key === "Escape") {
        if (!$("#palette").classList.contains("hidden")) { closePalette(); return; }
        if (!$("#modal").classList.contains("hidden")) { $("#modal").classList.add("hidden"); return; }
        closeMenus();
        $("#app").classList.remove("mobile-board");
      } else if (mod && event.key === "Enter" && state.page === "tasks") {
        if ($("#palette").classList.contains("hidden") &&
            !$("#composer").classList.contains("hidden")) send();
      } else if (mod && event.key.toLowerCase() === "n" && state.page === "tasks") {
        if (event.target.closest("input,textarea,select")) return;
        event.preventDefault();
        newTask();
      }
    });

    window.addEventListener("resize", () => {
      moveSegThumb();
      if (window.innerWidth > 820) $("#app").classList.remove("mobile-result");
      else $("#app").classList.remove("side-result");
    });
    window.addEventListener("load", () => {
      moveSegThumb();
      autosize();
    });
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && state.page === "tasks") {
        loadTickets(true);
        if (state.current) refreshDetail();
      }
    });
  }

  /* ── elapsed timer & polling ── */
  function updateElapsed() {
    $$("[data-start]").forEach((node) => {
      const start = Number(node.dataset.start) || 0;
      if (!start) return;
      node.textContent = fmtDur(Date.now() - start);
    });
  }

  async function tick() {
    updateElapsed();
    if (state.ticking || document.hidden || state.page !== "tasks") return;
    state.ticking = true;
    try {
      const now = Date.now();
      const active = state.current && ACTIVE.includes(state.current.status);
      if (state.current && now - state.lastDetailAt > (active ? 1000 : 5000)) {
        await refreshDetail();
      }
      if (now - state.lastListAt > (active ? 4000 : 9000)) {
        await loadTickets(true);
      }
    } finally {
      state.ticking = false;
    }
  }

  /* ── init ── */
  async function init() {
    bind();
    setupResizer();
    renderTicketSkeleton();
    renderWelcome();
    renderFiles({ artifacts: [], workspace: [] });
    setResultTab("artifacts");
    syncComposer();
    setTimeout(() => { if (state.page === "tasks") $("#goal").focus(); }, 200);

    await Promise.allSettled([
      loadConfig(),
      loadTickets(true),
      loadProjects(),
      loadTriggers(),
      loadWorkspaces(),
    ]);
    if (state.projects.length) {
      renderTickets();
      syncComposer();
    }

    const params = new URLSearchParams(location.search);
    const pageParam = params.get("page");
    if (pageParam && PAGES.includes(pageParam) && pageParam !== "tasks") {
      switchPage(pageParam);
    } else {
      const active = state.tickets.find((ticket) => ACTIVE.includes(ticket.status) ||
        ticket.status === "review");
      if (active) await openTicket(active.id);
      else {
        renderWelcome();
        syncComposer();
        updateActions();
      }
    }
    setTimeout(moveSegThumb, 120);
    state.timer = setInterval(tick, 1000);
  }

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  document.addEventListener("DOMContentLoaded", init);
})();