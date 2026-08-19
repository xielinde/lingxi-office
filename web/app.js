const $ = (id) => document.getElementById(id);
const state = {
  view: "chat",
  files: [],
  templates: [],
  config: null,
  chatBusy: false,
  previewArtifact: null,
  attachments: { chat: [], slides: [], doc: [], sheet: [] },
  attachMgrs: {},
};

const KIND_LABEL = { slides: "PPT", doc: "Word", sheet: "Excel", meeting: "纪要", merge: "合并" };
const AUDIO_EXT = [".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".amr", ".wma", ".mp4", ".mov", ".mkv", ".avi"];

async function api(path, options = {}) {
  const resp = await fetch(path, options);
  if (!resp.ok) {
    let msg = `请求失败（${resp.status}）`;
    try {
      const j = await resp.json();
      msg = j.detail || msg;
    } catch {}
    throw new Error(msg);
  }
  return resp.json();
}

function toast(msg, error = false) {
  const t = $("toast");
  t.textContent = msg;
  t.className = `toast${error ? " error" : ""}`;
  t.hidden = false;
  clearTimeout(t._timer);
  t._timer = setTimeout(() => (t.hidden = true), 3200);
}

function setLoading(on, text = "正在生成…") {
  $("loading").hidden = !on;
  if (on) $("loadingText").textContent = text;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function fmtSize(n) {
  if (!n) return "0 B";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

function initAttach(buttonId, inputId, chipsId, key) {
  const list = state.attachments[key];
  const btn = $(buttonId), input = $(inputId), chips = $(chipsId);

  function render() {
    chips.innerHTML = "";
    chips.hidden = list.length === 0;
    list.forEach((a, i) => {
      const chip = document.createElement("span");
      chip.className = "attach-chip " + (a.failed ? "err" : a.uploading ? "" : "ok");
      const status = a.failed ? "失败" : a.uploading ? "上传中…" : (a.text ? "已提取" : "已上传");
      const name = a.name.length > 18 ? a.name.slice(0, 16) + "…" : a.name;
      chip.innerHTML = `<span title="${esc(a.name)}">${esc(name)}</span><span class="status">${status}</span><button class="remove" data-i="${i}">✕</button>`;
      chip.querySelector(".remove").addEventListener("click", () => {
        list.splice(i, 1);
        render();
      });
      chips.appendChild(chip);
    });
  }

  btn.addEventListener("click", () => input.click());
  input.addEventListener("change", async () => {
    const files = Array.from(input.files || []);
    input.value = "";
    for (const f of files) {
      if (list.length >= 5) {
        toast("最多同时 5 个附件", true);
        break;
      }
      const item = { name: f.name, size: f.size, uploading: true, text: null, failed: false, error: "" };
      list.push(item);
      render();
      try {
        const fd = new FormData();
        fd.append("file", f);
        const rec = await api("/api/upload", { method: "POST", body: fd });
        item.text = rec.text || null;
        item.size = rec.size;
      } catch (e) {
        item.failed = true;
        item.error = e.message;
      } finally {
        item.uploading = false;
        render();
      }
    }
  });

  render();
  return { list, clear: () => { list.length = 0; render(); } };
}

/* ============ 视图切换 ============ */
function switchView(name) {
  state.view = name;
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  $(`view-${name}`)?.classList.add("active");
  if (name === "files") loadFiles();
  if (name === "templates") loadTemplates();
  if (name === "chat") setTimeout(() => $("chatInput").focus(), 50);
}

document.querySelectorAll(".nav-item").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));

/* ============ 状态 ============ */
async function loadConfig() {
  try {
    const [cfg, health] = await Promise.all([api("/api/config"), api("/api/health")]);
    state.config = cfg;
    const st = $("statusText");
    st.textContent = health.llm.configured ? `模型：${cfg.model}` : "未配置模型 Key";
    $("statusText").parentElement.querySelector(".status-dot").className = "status-dot " + (health.llm.configured ? "ok" : "err");
    const hint = $("capswriterHint");
    if (hint && cfg.capswriter) {
      hint.textContent = cfg.capswriter.available
        ? "CapsWriter 离线转写已就绪，音频可直接转写"
        : "未检测到 CapsWriter，音频转写不可用（仍支持 .txt/.md 文本）";
      hint.style.color = cfg.capswriter.available ? "var(--success)" : "";
    }
  } catch (e) {
    $("statusText").textContent = "服务未连接";
    $("statusText").parentElement.querySelector(".status-dot").className = "status-dot err";
  }
}

/* ============ 产物卡片 & 预览 ============ */
function artifactCard(a) {
  const el = document.createElement("div");
  el.className = "artifact-card";
  el.innerHTML = `
    <div class="artifact-icon ${esc(a.kind)}">${KIND_LABEL[a.kind] || "文件"}</div>
    <div class="artifact-main">
      <div class="artifact-title">${esc(a.title)}</div>
      <div class="artifact-meta">${esc(a.filename)} · ${fmtSize(a.size)} · ${esc(a.created || "")}</div>
    </div>
    <div class="artifact-actions">
      <button class="icon-btn" data-act="preview" title="预览">👁</button>
      <a class="icon-btn" href="/api/files/${a.id}/download" title="下载">↓</a>
    </div>`;
  el.querySelector('[data-act="preview"]').addEventListener("click", () => openPreview(a));
  return el;
}

function openPreview(a) {
  state.previewArtifact = a;
  $("previewTitle").textContent = a.title;
  $("previewDownload").href = `/api/files/${a.id}/download`;
  $("previewDownload").hidden = false;
  $("previewOpen").href = `/api/files/${a.id}/preview`;
  $("previewOpen").hidden = false;
  $("previewEmpty").style.display = "none";
  $("previewFrame").src = `/api/files/${a.id}/preview`;
  $("previewPanel").classList.add("open");
}

function openUrlPreview(title, previewUrl, downloadUrl = null) {
  state.previewArtifact = { title };
  $("previewTitle").textContent = title;
  if (downloadUrl) {
    $("previewDownload").href = downloadUrl;
    $("previewDownload").hidden = false;
  } else {
    $("previewDownload").hidden = true;
  }
  $("previewOpen").href = previewUrl;
  $("previewOpen").hidden = false;
  $("previewEmpty").style.display = "none";
  $("previewFrame").src = previewUrl;
  $("previewPanel").classList.add("open");
}

function closePreview() {
  $("previewPanel").classList.remove("open");
  setTimeout(() => {
    $("previewFrame").src = "about:blank";
    $("previewEmpty").style.display = "";
  }, 240);
}

function appendArtifact(container, a) {
  if (!container) return;
  container.appendChild(artifactCard(a));
}

/* ============ 聊天 ============ */
function addMsg(role, text, artifact = null, dataContent = null) {
  const wrap = $("chatMessages");
  const el = document.createElement("div");
  el.className = `msg ${role}`;
  if (dataContent) el.dataset.content = dataContent;
  el.innerHTML = `
    <div class="msg-avatar">${role === "user" ? "我" : ""}</div>
    <div class="msg-bubble">${esc(text)}</div>`;
  if (artifact) {
    const holder = document.createElement("div");
    holder.style.marginTop = "10px";
    holder.appendChild(artifactCard(artifact));
    el.querySelector(".msg-bubble").appendChild(holder);
  }
  wrap.appendChild(el);
  wrap.scrollTop = wrap.scrollHeight;
  return el;
}

async function chatSend() {
  if (state.chatBusy) return;
  const input = $("chatInput");
  const text = input.value.trim();
  const attachments = state.attachments.chat;
  if (!text && attachments.length === 0) return;
  let content = text;
  let used = 0;
  for (const a of attachments) {
    if (a.failed) {
      content += `\n\n【附件：${a.name}】（上传失败：${a.error || "未知错误"}）`;
      continue;
    }
    const excerpt = (a.text || "").slice(0, 15000);
    if (!excerpt) {
      content += `\n\n【附件：${a.name}】（未提取到文本，仅作参考）`;
      continue;
    }
    content += `\n\n【附件：${a.name}】\n${excerpt}`;
    used += excerpt.length;
    if (used >= 50000) {
      content += "\n\n（附件内容过长，已截断）";
      break;
    }
  }
  input.value = "";
  input.style.height = "auto";
  const userEl = addMsg("user", text || "（已附带参考文件）", null, content);
  if (attachments.length) {
    const chipWrap = document.createElement("div");
    for (const a of attachments) {
      const s = document.createElement("span");
      s.className = "msg-file";
      s.textContent = `${a.failed ? "⚠" : "📎"} ${a.name}`;
      chipWrap.appendChild(s);
    }
    userEl.querySelector(".msg-bubble").appendChild(chipWrap);
  }
  const thinking = addMsg("assistant", "正在思考…");
  thinking.querySelector(".msg-bubble").classList.add("thinking");
  state.chatBusy = true;
  $("chatSend").disabled = true;

  try {
    const history = [];
    $("chatMessages").querySelectorAll(".msg.user, .msg.assistant:not(.thinking)").forEach((m, i) => {
      const role = m.classList.contains("user") ? "user" : "assistant";
      const bubble = m.querySelector(".msg-bubble");
      const textNode = bubble.cloneNode(true);
      textNode.querySelectorAll(".artifact-card").forEach((n) => n.remove());
      const content = (m.dataset.content || textNode.textContent).trim();
      if (content) history.push({ role, content });
    });
    history.push({ role: "user", content });

    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: history }),
    });
    if (!resp.ok || !resp.body) {
      const j = await resp.json().catch(() => ({}));
      throw new Error(j.detail || `请求失败（${resp.status}）`);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let reply = "";
    let artifact = null;
    thinking.querySelector(".msg-bubble").classList.remove("thinking");
    thinking.querySelector(".msg-bubble").textContent = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop();
      for (const part of parts) {
        const evt = part.match(/^event: (.+)$/m)?.[1];
        const dataLine = part.match(/^data: (.+)$/m)?.[1];
        if (!evt || !dataLine) continue;
        let data = {};
        try { data = JSON.parse(dataLine); } catch {}
        if (evt === "message") {
          reply = data.content || reply;
          artifact = data.artifact || artifact;
          thinking.querySelector(".msg-bubble").textContent = reply;
        } else if (evt === "progress") {
          thinking.querySelector(".msg-bubble").textContent = data.message || "正在生成…";
        } else if (evt === "error") {
          thinking.querySelector(".msg-bubble").textContent = "⚠ " + (data.message || "生成失败");
          thinking.querySelector(".msg-bubble").classList.add("thinking");
        }
      }
    }
    if (artifact) {
      thinking.querySelector(".msg-bubble").textContent = reply || "文档已生成。";
      const holder = document.createElement("div");
      holder.style.marginTop = "10px";
      holder.appendChild(artifactCard(artifact));
      thinking.querySelector(".msg-bubble").appendChild(holder);
      state.files.unshift(artifact);
    }
    state.attachMgrs.chat.clear();
  } catch (e) {
    thinking.querySelector(".msg-bubble").textContent = "⚠ " + e.message;
    thinking.querySelector(".msg-bubble").classList.add("thinking");
  } finally {
    state.chatBusy = false;
    $("chatSend").disabled = false;
  }
}

$("chatSend").addEventListener("click", chatSend);
$("chatClear").addEventListener("click", () => {
  const wrap = $("chatMessages");
  wrap.innerHTML = `
    <div class="msg assistant">
      <div class="msg-avatar">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l2.8 2.8M16.2 16.2L19 19M19 5l-2.8 2.8M7.8 16.2L5 19"/><circle cx="12" cy="12" r="3.5"/></svg>
      </div>
      <div class="msg-bubble">对话已清空，随时可以开始新任务。</div>
    </div>`;
});
$("chatInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    chatSend();
  }
});
$("chatInput").addEventListener("input", (e) => {
  e.target.style.height = "auto";
  e.target.style.height = Math.min(e.target.scrollHeight, 160) + "px";
});

/* ============ 工具生成 ============ */
function bindTool(viewId, tool, promptId, resultId, extra, attachKey = null) {
  const go = $(`${viewId}Go`);
  go.addEventListener("click", async () => {
    const prompt = $(promptId).value.trim();
    if (!prompt) return toast("请先填写需求", true);
    const params = { prompt };
    if (extra) extra(params);
    if (attachKey) {
      params.references = state.attachments[attachKey].map((a) => ({
        name: a.name,
        text: a.failed ? null : (a.text || null),
      }));
    }
    setLoading(true, "AI 正在规划内容并生成文档…");
    try {
      const artifact = await api(`/api/generate/${tool}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
      });
      $(resultId).innerHTML = "";
      appendArtifact($(resultId), artifact);
      state.files.unshift(artifact);
      openPreview(artifact);
      toast("生成完成");
      if (attachKey) state.attachMgrs[attachKey].clear();
    } catch (e) {
      toast(e.message, true);
    } finally {
      setLoading(false);
    }
  });
}

bindTool("slides", "slides", "slidesPrompt", "slidesResult", (p) => {
  p.style = $("slidesStyle").value;
  const n = parseInt($("slidesPages").value, 10);
  if (n >= 3 && n <= 30) p.page_count = n;
}, "slides");
bindTool("doc", "doc", "docPrompt", "docResult", null, "doc");
bindTool("sheet", "sheet", "sheetPrompt", "sheetResult", null, "sheet");

state.attachMgrs.chat = initAttach("chatAttach", "chatAttachInput", "chatAttachChips", "chat");
state.attachMgrs.slides = initAttach("slidesAttach", "slidesAttachInput", "slidesAttachChips", "slides");
state.attachMgrs.doc = initAttach("docAttach", "docAttachInput", "docAttachChips", "doc");
state.attachMgrs.sheet = initAttach("sheetAttach", "sheetAttachInput", "sheetAttachChips", "sheet");

/* ============ 会议纪要 ============ */
const uploadZone = $("meetingUpload");
const fileInput = $("meetingFile");
uploadZone.addEventListener("click", () => fileInput.click());
uploadZone.addEventListener("dragover", (e) => { e.preventDefault(); uploadZone.classList.add("drag"); });
uploadZone.addEventListener("dragleave", () => uploadZone.classList.remove("drag"));
uploadZone.addEventListener("drop", (e) => {
  e.preventDefault();
  uploadZone.classList.remove("drag");
  if (e.dataTransfer.files[0]) handleMeetingFile(e.dataTransfer.files[0]);
});
fileInput.addEventListener("change", () => fileInput.files[0] && handleMeetingFile(fileInput.files[0]));

async function handleMeetingFile(file) {
  const isAudio = AUDIO_EXT.includes("." + (file.name.split(".").pop() || "").toLowerCase());
  setLoading(true, isAudio ? "正在转写音频（首次需加载模型，约 1-3 分钟）…" : "正在读取文件…");
  try {
    const form = new FormData();
    form.append("file", file);
    const rec = await api("/api/upload", { method: "POST", body: form });
    $("meetingFileName").textContent = `${rec.name}（${fmtSize(rec.size)}）`;
    if (rec.text) {
      $("meetingTranscript").value = rec.text;
      toast("转写文本已填充");
    } else if (isAudio) {
      setLoading(true, "正在转写音频（首次需加载模型，约 1-3 分钟）…");
      const tr = await api("/api/transcribe", { method: "POST", body: form });
      $("meetingTranscript").value = tr.text || "";
      toast("音频转写完成");
    } else {
      $("meetingTranscript").value = "";
      toast("该文件暂不支持自动转写，请粘贴转写文本后继续", true);
    }
  } catch (e) {
    toast(e.message, true);
  } finally {
    setLoading(false);
  }
}

$("meetingGo").addEventListener("click", async () => {
  const transcript = $("meetingTranscript").value.trim();
  if (!transcript) return toast("请先上传或粘贴转写文本", true);
  setLoading(true, "正在整理会议纪要…");
  try {
    const artifact = await api("/api/generate/meeting", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: transcript, transcript }),
    });
    $("meetingResult").innerHTML = "";
    appendArtifact($("meetingResult"), artifact);
    state.files.unshift(artifact);
    openPreview(artifact);
    toast("会议纪要已生成");
  } catch (e) {
    toast(e.message, true);
  } finally {
    setLoading(false);
  }
});

/* ============ 模板库 ============ */
async function loadTemplates() {
  try {
    state.templates = await api("/api/templates");
  } catch (e) {
    state.templates = [];
  }
  const grid = $("templateGrid");
  grid.innerHTML = "";
  if (!state.templates.length) {
    grid.innerHTML = `<div class="empty">模板库还在建设中，先用 AI 直接生成吧</div>`;
    return;
  }
  const colors = { slides: ["#f97316", "#ef4444"], doc: ["#2563eb", "#0ea5e9"], sheets: ["#16a34a", "#22c55e"] };
  for (const t of state.templates) {
    const [c1, c2] = colors[t.kind] || ["#64748b", "#94a3b8"];
    const card = document.createElement("div");
    card.className = "template-card";
    card.innerHTML = `
      <div class="template-icon" style="background:linear-gradient(135deg,${c1},${c2})">${KIND_LABEL[t.kind] || "模板"}</div>
      <h3>${esc(t.name)}</h3>
      <p>${esc(t.description || "专业排版模板")}</p>
      <span class="badge">${t.filename}</span>
      <div class="template-actions">
        <button class="btn small" data-act="preview">预览</button>
        <a class="btn small" href="/api/templates/${encodeURIComponent(t.filename)}/download">下载</a>
        <button class="btn small primary" data-act="use">使用</button>
      </div>`;
    card.querySelector('[data-act="preview"]').addEventListener("click", (e) => {
      e.stopPropagation();
      openUrlPreview(t.name, `/api/templates/${encodeURIComponent(t.filename)}/preview`, `/api/templates/${encodeURIComponent(t.filename)}/download`);
    });
    card.querySelector('[data-act="use"]').addEventListener("click", (e) => {
      e.stopPropagation();
      openMerge(t);
    });
    card.addEventListener("click", () => openMerge(t));
    grid.appendChild(card);
  }
}

function openMerge(t) {
  $("mergeTitle").textContent = `使用模板：${t.name}`;
  $("mergeData").value = "";
  $("mergePanel").hidden = false;
  $("mergePanel").dataset.template = t.filename;
  $("mergePanel").scrollIntoView({ behavior: "smooth" });
}
$("mergeClose").addEventListener("click", () => ($("mergePanel").hidden = true));
$("mergeGo").addEventListener("click", async () => {
  const template = $("mergePanel").dataset.template;
  const data = $("mergeData").value.trim();
  if (!template) return toast("请选择模板", true);
  if (!data) return toast("请填写 JSON 数据", true);
  let parsed;
  try { parsed = JSON.parse(data); } catch { return toast("JSON 格式不正确", true); }
  setLoading(true, "正在填充模板…");
  try {
    const artifact = await api("/api/generate/merge", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ template, data: parsed }),
    });
    $("mergeResult").innerHTML = "";
    appendArtifact($("mergeResult"), artifact);
    state.files.unshift(artifact);
    openPreview(artifact);
    toast("模板合并完成");
  } catch (e) {
    toast(e.message, true);
  } finally {
    setLoading(false);
  }
});

/* ============ 最近文档 ============ */
async function loadFiles() {
  try {
    state.files = await api("/api/files");
  } catch (e) {
    state.files = [];
  }
  const list = $("fileList");
  list.innerHTML = "";
  if (!state.files.length) {
    list.innerHTML = `<div class="empty">还没有生成过文档，去「对话助手」试试吧</div>`;
    return;
  }
  for (const f of state.files) {
    const card = artifactCard(f);
    const del = document.createElement("button");
    del.className = "icon-btn";
    del.title = "删除";
    del.textContent = "🗑";
    del.addEventListener("click", async () => {
      try {
        await api(`/api/files/${f.id}`, { method: "DELETE" });
        card.remove();
        state.files = state.files.filter((x) => x.id !== f.id);
        toast("已删除");
      } catch (e) { toast(e.message, true); }
    });
    card.querySelector(".artifact-actions").appendChild(del);
    list.appendChild(card);
  }
}

/* ============ 预览拖拽 ============ */
const resizer = $("resizer");
const panel = $("previewPanel");
let dragging = false;
resizer.addEventListener("mousedown", (e) => {
  dragging = true;
  resizer.classList.add("dragging");
  document.body.style.userSelect = "none";
  e.preventDefault();
});
window.addEventListener("mousemove", (e) => {
  if (!dragging) return;
  const width = Math.min(Math.max(window.innerWidth - e.clientX, 320), window.innerWidth * 0.7);
  panel.style.width = `${width}px`;
});
window.addEventListener("mouseup", () => {
  if (!dragging) return;
  dragging = false;
  resizer.classList.remove("dragging");
  document.body.style.userSelect = "";
});
$("previewClose").addEventListener("click", closePreview);

/* ============ 初始化 ============ */
loadConfig();
loadFiles();
switchView("chat");
