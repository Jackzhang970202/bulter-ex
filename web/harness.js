/* KnowLens harness console: sessions, live SSE timeline, run inspector. */
(function () {
  "use strict";

  const API = "/api/harness";
  const USER = "u_admin";
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));

  const state = {
    sessions: [],
    session: null,
    events: [],
    running: false,
    liveAnswer: null,
    toolCards: {},
    approvalCards: {},
    questionCards: {},
    stepRows: {},
    currentStep: 0,
    liveText: "",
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

  function toast(message) {
    const node = el("div", "ev error");
    node.style.position = "fixed";
    node.style.right = "24px";
    node.style.bottom = "24px";
    node.style.maxWidth = "360px";
    node.style.zIndex = "80";
    node.style.boxShadow = "0 10px 30px rgba(31,30,27,.14)";
    node.appendChild(el("div", "", message));
    document.body.appendChild(node);
    setTimeout(() => node.remove(), 4200);
  }

  function statusLabel(status) {
    return ({ idle: "空闲", running: "运行中", cancelling: "停止中",
      cancelled: "已取消", failed: "失败", interrupted: "已中断" })[status] || status || "空闲";
  }

  /* ── sessions ── */
  async function loadSessions() {
    try {
      const out = await api(API + "/sessions?limit=80");
      state.sessions = out.items || [];
      renderSessions();
    } catch (err) { toast("加载会话失败：" + err.message); }
  }

  function renderSessions() {
    const box = $("#session-list");
    box.innerHTML = "";
    if (!state.sessions.length) {
      box.appendChild(el("div", "muted", "还没有运行记录"));
      return;
    }
    state.sessions.forEach((s) => {
      const btn = el("button", "session" + (state.session && state.session.id === s.id ? " active" : ""));
      btn.appendChild(el("div", "title", s.title || "未命名任务"));
      const st = el("div", "st");
      st.appendChild(el("span", "dot " + (s.status || "idle")));
      st.appendChild(el("span", "", statusLabel(s.status) + " · " + (s.profile || "kb")));
      btn.appendChild(st);
      btn.onclick = () => selectSession(s.id);
      box.appendChild(btn);
    });
  }

  async function newSession() {
    const title = "新任务 · " + new Date().toLocaleTimeString("zh-CN", {
      hour: "2-digit", minute: "2-digit" });
    try {
      const session = await api(API + "/sessions", {
        method: "POST",
        body: JSON.stringify({ kind: "agent", title, profile: $("#profile").value,
          meta: $("#space").value ? { space_id: $("#space").value } : {} }),
      });
      await loadSessions();
      await selectSession(session.id);
      $("#input").focus();
    } catch (err) { toast("新建失败：" + err.message); }
  }

  async function selectSession(id) {
    try {
      state.session = await api(API + "/sessions/" + id);
      state.events = [];
      state.liveAnswer = null;
      state.toolCards = {};
      state.approvalCards = {};
      $("#session-title").textContent = state.session.title || "未命名任务";
      $("#session-meta").textContent = (state.session.id || "") +
        (state.session.model ? " · " + state.session.model : "");
      updateStatus(state.session.status);
      renderSessions();
      const out = await api(API + "/sessions/" + id + "/events?limit=5000");
      state.events = out.items || [];
      renderTimeline();
      buildInspector();
    } catch (err) { toast("打开会话失败：" + err.message); }
  }

  function updateStatus(status) {
    const node = $("#status-text");
    node.className = "status-text " + (status || "idle");
    node.textContent = statusLabel(status);
    $("#btn-cancel").disabled = !(status === "running" || status === "cancelling");
    $("#btn-resume").classList.toggle(
      "hidden", !(status === "interrupted" || status === "failed"));
  }

  /* ── timeline ── */
  function renderTimeline() {
    const box = $("#timeline");
    box.innerHTML = "";
    state.liveAnswer = null;
    state.toolCards = {};
    state.approvalCards = {};
    state.questionCards = {};
    state.stepRows = {};
    state.currentStep = 0;
    if (!state.events.length) {
      box.innerHTML = emptyHtml();
      bindExamples();
      return;
    }
    state.events.forEach((event) => appendEvent(event));
    scrollBottom();
  }

  function emptyHtml() {
    return '<div class="empty"><div class="empty-eyebrow">运行记录</div>' +
      '<h2>让 AI 跑完，再回来检查</h2>' +
      '<p>给它一个目标。推理、工具调用、审批和产物会按顺序出现在这里，每一步都能展开、回放和导出。</p>' +
      '<div class="examples">' +
      '<button class="example" data-q="检索本空间里关于报销流程的规定，列出关键步骤并给出文档与页码。">检索报销流程并给出引用</button>' +
      '<button class="example" data-q="先列出完成本次分析的步骤，再计算 1287 * 43，最后用一句话总结。">计划 → 计算 → 总结</button>' +
      '<button class="example" data-q="把结论整理成一份 markdown 报告并保存为产物。">生成并保存报告产物</button>' +
      '</div></div>';
  }

  function bindExamples() {
    $$(".example").forEach((node) => {
      node.onclick = () => { $("#input").value = node.dataset.q; $("#input").focus(); };
    });
  }

  function scrollBottom() {
    const box = $("#timeline");
    box.scrollTop = box.scrollHeight;
  }

  function appendEvent(event) {
    const box = $("#timeline");
    if (box.querySelector(".empty")) box.innerHTML = "";
    const type = event.type || "";
    const payload = event.payload || {};
    let node = null;

    if (type === "user/message") {
      node = el("div", "ev user");
      node.appendChild(el("div", "bubble", payload.text || ""));
    } else if (type === "step/start") {
      state.liveAnswer = null;
      state.liveText = "";
      state.currentStep = payload.step || event.step || 0;
      node = el("div", "ev step");
      const label = el("span", "label",
        "第 " + (state.currentStep || "?") + " 步 · 模型推理");
      node.appendChild(label);
      state.stepRows[state.currentStep] = label;
    } else if (type === "step/end") {
      const label = state.stepRows[state.currentStep];
      if (label) {
        const modelMs = payload.model_ms != null ? payload.model_ms : payload.ms;
        let text = label.textContent + " · " + fmtMs(modelMs);
        const approvalMs = payload.approval_ms || 0;
        const questionMs = payload.question_ms || 0;
        const toolMs = (payload.ms != null && payload.model_ms != null)
          ? Math.max(0, payload.ms - payload.model_ms - approvalMs - questionMs)
          : 0;
        const extras = [];
        if (approvalMs >= 50) extras.push("审批 " + fmtMs(approvalMs));
        if (questionMs >= 50) extras.push("回答 " + fmtMs(questionMs));
        if (toolMs >= 50) extras.push("工具 " + fmtMs(toolMs));
        if (extras.length) text += "（" + extras.join(" · ") + "）";
        label.textContent = text;
      }
      return;
    } else if (type === "assistant/delta") {
      if (!state.liveAnswer) {
        state.liveAnswer = answerCard("正在生成");
        box.appendChild(state.liveAnswer);
      }
      state.liveText += payload.text || "";
      setAnswer(state.liveAnswer, state.liveText);
      scrollBottom();
      return;
    } else if (type === "assistant/message") {
      if (state.liveAnswer) {
        state.liveAnswer.querySelector(".answer-label").textContent = "";
        const mark = el("span", "mark", "✳");
        state.liveAnswer.querySelector(".answer-label").appendChild(mark);
        state.liveAnswer.querySelector(".answer-label").appendChild(el("span", "", "KnowLens"));
        setAnswer(state.liveAnswer, payload.output || "");
        state.liveAnswer = null;
        state.liveText = "";
        scrollBottom();
        return;
      }
      node = answerCard("KnowLens");
      setAnswer(node, payload.output || "");
    } else if (type === "tool/call") {
      node = toolCard(payload);
    } else if (type === "tool/result") {
      applyToolResult(payload);
      return;
    } else if (type === "approval/required") {
      node = approvalCard(payload);
    } else if (type === "approval/decided") {
      const card = state.approvalCards[payload.approval_id];
      if (card) {
        card.querySelector(".approval-status").textContent =
          payload.approved ? "已批准" : "已拒绝";
        card.querySelector(".approval-actions").innerHTML = "";
        return;
      }
      node = notice(payload.approved ? "审批已通过" : "审批已拒绝");
    } else if (type === "question/required") {
      node = questionCard(payload);
    } else if (type === "question/answered") {
      const card = state.questionCards[payload.question_id];
      if (card) {
        card.classList.add("answered");
        const status = card.querySelector(".q-status");
        if (status) status.textContent = "已回答：" + (payload.answer || "（空）");
        const form = card.querySelector(".q-input");
        if (form) form.remove();
        const options = card.querySelector(".q-options");
        if (options) options.remove();
        return;
      }
      node = notice("回答：" + (payload.answer || "（空）"));
    } else if (type === "artifact") {
      node = artifactCard(payload);
    } else if (type === "run_start") {
      node = notice((payload.profile || "kb") + " · 开始运行" +
        (payload.compacted ? " · 压缩 " + payload.compacted + " 条历史" : ""));
    } else if (type === "session/forked") {
      node = notice("从「" + (payload.title || payload.from || "") + "」分叉");
    } else if (type === "context/compacted") {
      node = notice("上下文已压缩 " + (payload.dropped_messages || 0) + " 条旧消息");
    } else if (type === "error") {
      node = el("div", "ev error");
      node.appendChild(el("b", "", "运行错误"));
      node.appendChild(el("div", "", payload.message || "未知错误"));
      if (payload.output) node.appendChild(el("pre", "", payload.output));
    } else if (type === "cancelled") {
      node = notice("运行已取消");
    } else if (type === "done") {
      const usage = payload.usage || {};
      const total = (usage.in || 0) + (usage.out || 0);
      node = notice("运行完成" + (total ? " · " + total + " tokens" : "") +
        (payload.ms != null ? " · " + fmtMs(payload.ms) : ""));
    }

    if (node) {
      box.appendChild(node);
      scrollBottom();
    }
  }

  function answerCard(label) {
    const card = el("div", "ev answer");
    const head = el("div", "answer-label");
    head.appendChild(el("span", "mark", "✳"));
    head.appendChild(el("span", "", label));
    card.appendChild(head);
    card.appendChild(el("div", "answer-text", ""));
    return card;
  }

  function notice(text) {
    return el("div", "ev notice", text);
  }

  function fmtMs(ms) {
    const value = Number(ms) || 0;
    if (value < 1000) return Math.round(value) + " ms";
    if (value < 60000) return (value / 1000).toFixed(1) + " s";
    return (value / 60000).toFixed(1) + " min";
  }

  const MD_TAGS = new Set(["P", "BR", "STRONG", "EM", "DEL", "CODE", "PRE",
    "UL", "OL", "LI", "H1", "H2", "H3", "H4", "BLOCKQUOTE", "HR",
    "A", "TABLE", "THEAD", "TBODY", "TR", "TH", "TD", "SPAN"]);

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

  function setAnswer(node, text) {
    const box = node.querySelector(".answer-text");
    if (!box) return;
    box.innerHTML = "";
    if (window.marked) {
      box.appendChild(sanitizeHtml(window.marked.parse(text || "", {
        gfm: true, breaks: true,
      })));
    } else {
      box.textContent = text || "";
    }
  }

  function toolCard(payload) {
    const name = payload.name || "tool";
    const risk = payload.risk || "read";
    const card = el("div", "ev tool");
    const head = el("div", "tool-head");
    head.appendChild(el("span", "glyph", "⚙"));
    head.appendChild(el("b", "", name));
    head.appendChild(el("span", "risk", risk));
    head.appendChild(el("span", "status", "运行中"));
    head.appendChild(el("span", "chevron", "⌄"));
    card.appendChild(head);

    const details = el("details");
    details.appendChild(el("summary", "", "参数"));
    details.appendChild(el("pre", "", JSON.stringify(payload.arguments || {}, null, 2)));
    card.appendChild(details);
    card.appendChild(el("div", "tool-result"));
    (state.toolCards[name] = state.toolCards[name] || []).push(card);
    return card;
  }

  function applyToolResult(payload) {
    const name = payload.name || "tool";
    const list = state.toolCards[name] || [];
    const card = list.pop();
    if (!card) return;
    card.querySelector(".tool-head .status").textContent =
      (payload.ok === false ? "失败" : "完成") + " · " + (payload.ms || 0) + " ms";
    const result = card.querySelector(".tool-result");
    const value = payload.result !== undefined ? payload.result : payload.preview;
    const failed = payload.ok === false ||
      (value && typeof value === "object" && value.error);
    if (failed) {
      result.appendChild(el("div", "result-line err",
        typeof value === "object" && value && value.error
          ? String(value.error) : "工具返回失败"));
    }
    result.appendChild(el("pre", "", typeof value === "string" ? value
      : JSON.stringify(value, null, 2)));
    if (payload.artifact) {
      const link = el("button", "artifact-link", "查看产物 " + payload.artifact);
      link.onclick = () => openArtifact(payload.artifact);
      result.appendChild(link);
    }
  }

  function approvalCard(payload) {
    const card = el("div", "ev approval");
    const title = el("div", "ap-title");
    title.appendChild(el("span", "glyph", "⚠"));
    title.appendChild(el("span", "", "需要你的批准"));
    card.appendChild(title);
    card.appendChild(el("div", "ap-sub",
      (payload.tool || "") + " · " + (payload.risk || "write")));
    card.appendChild(el("pre", "", JSON.stringify(payload.args || {}, null, 2)));
    const actions = el("div", "approval-actions");
    actions.appendChild(el("span", "approval-status", "等待决定"));
    const approve = el("button", "btn primary sm", "批准");
    const reject = el("button", "btn ghost sm", "拒绝");
    approve.onclick = () => decide(payload.approval_id, true);
    reject.onclick = () => decide(payload.approval_id, false);
    actions.appendChild(approve);
    actions.appendChild(reject);
    card.appendChild(actions);
    state.approvalCards[payload.approval_id] = card;
    return card;
  }

  async function decide(approvalId, approved) {
    try {
      await api(API + "/approvals/" + approvalId, {
        method: "POST", body: JSON.stringify({ approved }),
      });
    } catch (err) { toast("审批失败：" + err.message); }
  }

  function questionCard(payload) {
    const card = el("div", "ev question");
    const title = el("div", "q-title");
    title.appendChild(el("span", "glyph", "?"));
    title.appendChild(el("span", "", "AI 想确认一件事"));
    card.appendChild(title);
    card.appendChild(el("div", "q-text", payload.question || ""));
    const options = el("div", "q-options");
    (payload.options || []).forEach((option) => {
      const button = el("button", "q-option", option);
      button.onclick = () => answerQuestion(payload.question_id, option, card);
      options.appendChild(button);
    });
    if (options.children.length) card.appendChild(options);
    const form = el("div", "q-input");
    const input = el("input");
    input.placeholder = "输入回答…";
    const send = el("button", "btn primary sm", "回答");
    const submit = () => {
      const value = input.value.trim();
      if (!value) return;
      answerQuestion(payload.question_id, value, card);
    };
    send.onclick = submit;
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter") { event.preventDefault(); submit(); }
    });
    form.appendChild(input);
    form.appendChild(send);
    card.appendChild(form);
    card.appendChild(el("div", "q-status muted", "等待回答"));
    state.questionCards[payload.question_id] = card;
    return card;
  }

  async function answerQuestion(questionId, answer, card) {
    try {
      await api(API + "/questions/" + questionId, {
        method: "POST", body: JSON.stringify({ answer }),
      });
      if (card) {
        card.classList.add("answered");
        const status = card.querySelector(".q-status");
        if (status) status.textContent = "已回答：" + answer;
        const form = card.querySelector(".q-input");
        if (form) form.remove();
        const options = card.querySelector(".q-options");
        if (options) options.remove();
      }
    } catch (err) { toast("回答失败：" + err.message); }
  }

  function artifactCard(payload) {
    const card = el("div", "ev artifact");
    card.appendChild(el("span", "glyph", "▤"));
    card.appendChild(el("span", "name", payload.name || payload.id));
    card.appendChild(el("span", "kind", payload.kind || "text"));
    const open = el("button", "open", "打开");
    open.onclick = () => openArtifact(payload.id);
    card.appendChild(open);
    return card;
  }

  const BINARY_KINDS = new Set(["docx", "xlsx", "pptx", "pdf",
    "png", "jpg", "jpeg", "webp", "zip"]);

  async function openArtifact(id) {
    try {
      const row = await api(API + "/artifacts/" + id);
      if (BINARY_KINDS.has(String(row.kind || "").toLowerCase())) {
        window.open(API + "/artifacts/" + id + "/download", "_blank");
        return;
      }
      $("#modal-title").textContent = row.name || "产物";
      $("#modal-body").textContent = row.content || "";
      $("#modal").classList.remove("hidden");
    } catch (err) { toast("打开产物失败：" + err.message); }
  }

  /* ── inspector ── */
  function buildInspector() {
    const steps = [];
    let step = null;
    let tools = 0;
    let ms = 0;
    let totalMs = 0;
    let tokensIn = 0;
    let tokensOut = 0;
    const approvals = {};
    const artifacts = [];

    state.events.forEach((event) => {
      const type = event.type;
      const payload = event.payload || {};
      if (type === "step/start") {
        step = { n: payload.step || event.step, tools: [], usage: null };
        steps.push(step);
      } else if (type === "tool/call") {
        tools += 1;
        if (!step) { step = { n: event.step || 1, tools: [], usage: null }; steps.push(step); }
        step.tools.push({ name: payload.name, ok: null });
      } else if (type === "tool/result") {
        ms += payload.ms || 0;
        if (step) {
          for (let i = step.tools.length - 1; i >= 0; i -= 1) {
            if (step.tools[i].name === payload.name && step.tools[i].ok === null) {
              step.tools[i].ok = payload.ok !== false;
              break;
            }
          }
        }
      } else if (type === "step/end") {
        const usage = payload.usage || {};
        if (step) {
          step.usage = usage;
          step.ms = payload.ms;
          step.modelMs = payload.model_ms;
        }
        tokensIn += usage.in || 0;
        tokensOut += usage.out || 0;
      } else if (type === "assistant/message") {
        const usage = payload.usage || {};
        if (payload.ms) totalMs = payload.ms;
        if (!tokensIn && !tokensOut) { tokensIn += usage.in || 0; tokensOut += usage.out || 0; }
      } else if (type === "done" && payload.ms && !totalMs) {
        totalMs = payload.ms;
      } else if (type === "approval/required") {
        approvals[payload.approval_id] = { tool: payload.tool, risk: payload.risk,
          args: payload.args, decided: null };
      } else if (type === "approval/decided") {
        const row = approvals[payload.approval_id];
        if (row) row.decided = payload.approved;
      } else if (type === "artifact") {
        artifacts.push(payload);
      }
    });

    $("#m-steps").textContent = steps.length;
    $("#m-tools").textContent = tools;
    $("#m-tokens").textContent = tokensIn + tokensOut;
    $("#m-ms").textContent = fmtMs(totalMs || ms);

    const tree = $("#run-tree");
    tree.innerHTML = "";
    if (!steps.length) tree.appendChild(el("span", "muted", "还没有运行"));
    steps.forEach((row) => {
      const card = el("div", "tree-step");
      const head = el("div", "h");
      head.appendChild(el("b", "", "第 " + row.n + " 步"));
      if (row.usage) {
        const timing = row.modelMs != null ? row.modelMs : row.ms;
        head.appendChild(el("span", "usage",
          (row.usage.in || 0) + " / " + (row.usage.out || 0) +
          (timing != null ? " · " + fmtMs(timing) : "")));
      }
      card.appendChild(head);
      if (row.tools.length) {
        const list = el("ul");
        row.tools.forEach((tool) => {
          const item = el("li");
          item.appendChild(el("span", tool.ok === null ? "dot-run"
            : tool.ok ? "dot-ok" : "dot-err"));
          item.appendChild(el("span", "", tool.name));
          list.appendChild(item);
        });
        card.appendChild(list);
      }
      tree.appendChild(card);
    });

    const pending = Object.entries(approvals).filter(([, row]) => row.decided === null);
    const apBox = $("#approval-list");
    apBox.innerHTML = "";
    if (!pending.length) {
      apBox.appendChild(el("div", "empty-mini", "没有待审批操作"));
    } else {
      pending.forEach(([id, row]) => {
        const card = el("div", "ap-card");
        const line = el("div", "row");
        line.appendChild(el("b", "", row.tool));
        line.appendChild(el("span", "muted", row.risk || "write"));
        card.appendChild(line);
        card.appendChild(el("pre", "", JSON.stringify(row.args || {}, null, 2)));
        const actions = el("div", "actions");
        const ok = el("button", "btn primary sm", "批准");
        const no = el("button", "btn ghost sm", "拒绝");
        ok.onclick = () => decide(id, true);
        no.onclick = () => decide(id, false);
        actions.appendChild(ok);
        actions.appendChild(no);
        card.appendChild(actions);
        apBox.appendChild(card);
      });
    }
    $("#ap-count").textContent = pending.length;
    $("#ap-count").classList.toggle("hidden", !pending.length);

    const arBox = $("#artifact-list");
    arBox.innerHTML = "";
    if (!artifacts.length) {
      arBox.appendChild(el("div", "empty-mini", "本次运行还没有产物"));
    } else {
      artifacts.forEach((row) => {
        const card = el("div", "ar-card");
        const line = el("div", "row");
        line.appendChild(el("b", "", row.name || row.id));
        const open = el("button", "open", "打开");
        open.onclick = () => openArtifact(row.id);
        line.appendChild(open);
        card.appendChild(line);
        card.appendChild(el("span", "muted", row.kind || "text"));
        arBox.appendChild(card);
      });
    }
    $("#ar-count").textContent = artifacts.length;
    $("#ar-count").classList.toggle("hidden", !artifacts.length);
  }

  /* ── run ── */
  async function readEventStream(res) {
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let terminal = false;
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value, { stream: true });
      let at;
      while ((at = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, at);
        buffer = buffer.slice(at + 2);
        block.split("\n").forEach((line) => {
          if (!line.startsWith("data: ")) return;
          let event;
          try { event = JSON.parse(line.slice(6)); } catch (e) { return; }
          appendEvent(event);
          if (event.type !== "assistant/delta") state.events.push(event);
          if (event.type === "done" || event.type === "error" ||
              event.type === "cancelled") {
            terminal = true;
          }
        });
      }
    }
    if (!terminal) {
      appendEvent({ type: "error", payload: { message: "连接中断" } });
    }
  }

  async function resumeSession() {
    if (!state.session || state.running) return;
    state.running = true;
    $("#btn-send").disabled = true;
    updateStatus("running");
    try {
      const res = await fetch(API + "/sessions/" + state.session.id + "/resume", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-User-Id": USER },
        body: JSON.stringify({
          approval_mode: $("#approval").value,
          max_steps: parseInt($("#max-steps").value, 10) || 12,
        }),
      });
      if (!res.ok || !res.body) {
        let msg = "HTTP " + res.status;
        try { const j = await res.json(); msg = j.detail || msg; } catch (e) {}
        throw new Error(msg);
      }
      await readEventStream(res);
    } catch (err) {
      appendEvent({ type: "error", payload: { message: err.message } });
    } finally {
      state.running = false;
      $("#btn-send").disabled = false;
      try { state.session = await api(API + "/sessions/" + state.session.id); } catch (e) {}
      updateStatus(state.session ? state.session.status : "idle");
      await loadSessions();
      try {
        const out = await api(API + "/sessions/" + state.session.id + "/events?limit=5000");
        state.events = out.items || [];
        renderTimeline();
        buildInspector();
      } catch (e) {}
    }
  }

  async function send() {
    const input = $("#input");
    const text = input.value.trim();
    if (!text || state.running) return;
    if (!state.session) {
      const title = text.slice(0, 26) + (text.length > 26 ? "…" : "");
      try {
        state.session = await api(API + "/sessions", {
          method: "POST",
          body: JSON.stringify({ kind: "agent", title, profile: $("#profile").value,
            meta: $("#space").value ? { space_id: $("#space").value } : {} }),
        });
        await loadSessions();
        $("#session-title").textContent = state.session.title;
        renderSessions();
      } catch (err) { toast("创建会话失败：" + err.message); return; }
    }
    input.value = "";
    state.running = true;
    $("#btn-send").disabled = true;
    updateStatus("running");
    appendEvent({ type: "user/message", payload: { text } });
    state.events.push({ type: "user/message", payload: { text } });

    try {
      const res = await fetch(API + "/sessions/" + state.session.id + "/run", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-User-Id": USER },
        body: JSON.stringify({
          message: text,
          approval_mode: $("#approval").value,
          max_steps: parseInt($("#max-steps").value, 10) || 12,
        }),
      });
      if (!res.ok || !res.body) {
        let msg = "HTTP " + res.status;
        try { const j = await res.json(); msg = j.detail || msg; } catch (e) {}
        throw new Error(msg);
      }
      await readEventStream(res);
    } catch (err) {
      appendEvent({ type: "error", payload: { message: err.message } });
    } finally {
      state.running = false;
      $("#btn-send").disabled = false;
      try { state.session = await api(API + "/sessions/" + state.session.id); } catch (e) {}
      updateStatus(state.session ? state.session.status : "idle");
      await loadSessions();
      try {
        const out = await api(API + "/sessions/" + state.session.id + "/events?limit=5000");
        state.events = out.items || [];
        renderTimeline();
        buildInspector();
      } catch (e) {}
    }
  }

  async function cancel() {
    if (!state.session) return;
    try {
      await api(API + "/sessions/" + state.session.id + "/cancel", { method: "POST" });
      updateStatus("cancelling");
    } catch (err) { toast("取消失败：" + err.message); }
  }

  async function forkSession() {
    if (!state.session) return;
    try {
      const row = await api(API + "/sessions/" + state.session.id + "/fork", {
        method: "POST", body: JSON.stringify({}),
      });
      await loadSessions();
      await selectSession(row.id);
      toast("已创建分叉");
    } catch (err) { toast("分叉失败：" + err.message); }
  }

  async function exportLog() {
    if (!state.session) return;
    try {
      const out = await api(API + "/sessions/" + state.session.id + "/export");
      const blob = new Blob([out.content || ""], { type: "application/jsonl" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = (state.session.id || "harness") + ".jsonl";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (err) { toast("导出失败：" + err.message); }
  }

  async function loadSpaces() {
    try {
      const rows = await api("/api/spaces");
      const select = $("#space");
      (rows || []).forEach((row) => {
        const option = el("option", "", row.name + " · " + row.lib_count + " 库");
        option.value = row.id;
        select.appendChild(option);
      });
    } catch (e) { /* spaces are optional */ }
  }

  async function init() {
    bindExamples();
    $("#btn-new").onclick = newSession;
    $("#btn-send").onclick = send;
    $("#btn-cancel").onclick = cancel;
    $("#btn-resume").onclick = resumeSession;
    $("#btn-fork").onclick = forkSession;
    $("#btn-export").onclick = exportLog;
    $("#modal-close").onclick = () => $("#modal").classList.add("hidden");
    $("#modal").onclick = (event) => {
      if (event.target.id === "modal") $("#modal").classList.add("hidden");
    };
    $$(".tab").forEach((tab) => {
      tab.onclick = () => {
        $$(".tab").forEach((node) => node.classList.toggle("active", node === tab));
        $$(".tab-panel").forEach((panel) => panel.classList.toggle(
          "hidden", panel.dataset.panel !== tab.dataset.tab));
      };
    });
    $("#input").addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); send(); }
    });
    $("#input").addEventListener("input", () => {
      const input = $("#input");
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight, 180) + "px";
    });
    await loadSpaces();
    await loadSessions();
    const wanted = new URLSearchParams(location.search).get("session");
    if (wanted) await selectSession(wanted);
    else if (state.sessions.length) await selectSession(state.sessions[0].id);
  }

  document.addEventListener("DOMContentLoaded", init);
})();