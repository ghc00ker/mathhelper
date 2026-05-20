// ===========================================================================
//  AI MathHelper - 前端逻辑
//  无构建步骤的原生 JS; 依赖 (全部本地 /assets/vendor/):
//    - Tailwind, KaTeX, marked, MathLive
//  首次启动由 backend/setup_vendor.py 自动下载这些依赖。
// ===========================================================================

const $ = (sel) => document.querySelector(sel);

const state = {
  imageFile: null,
  conversationId: null,   // 当前对话 ID, 提交时为空则后端自动新建
  isLoading: false,
};

// ---------------- 健康检查 ----------------
async function checkHealth() {
  try {
    const r = await fetch("/api/health").then((x) => x.json());
    const parts = [];
    parts.push(r.deepseek_configured ? "✅ DeepSeek" : "❌ DeepSeek");
    const ocrLabel = r.ocr_provider ? `OCR(${r.ocr_provider})` : "OCR";
    parts.push((r.ocr_configured ? "✅ " : "❌ ") + ocrLabel);
    $("#health-indicator").textContent = parts.join(" · ");
  } catch (e) {
    $("#health-indicator").textContent = "⚠ 后端未启动";
  }
}

// ---------------- KaTeX 渲染辅助 ----------------
function renderMathIn(el) {
  if (!window.renderMathInElement) return;
  window.renderMathInElement(el, {
    delimiters: [
      { left: "$$", right: "$$", display: true },
      { left: "$", right: "$", display: false },
      { left: "\\(", right: "\\)", display: false },
      { left: "\\[", right: "\\]", display: true },
    ],
    throwOnError: false,
    errorColor: "#dc2626",
  });
}

// ---------------- 图片上传 ----------------
$("#file-input").addEventListener("change", (e) => {
  const f = e.target.files[0];
  if (!f) return;
  state.imageFile = f;
  const url = URL.createObjectURL(f);
  $("#image-preview").src = url;
  $("#image-preview-box").classList.remove("hidden");
  $("#ocr-btn").disabled = false;
});

const dropLabel = $("#file-input").closest("label");
["dragover", "dragleave", "drop"].forEach((ev) => {
  dropLabel.addEventListener(ev, (e) => {
    e.preventDefault();
    if (ev === "dragover") dropLabel.classList.add("border-blue-500", "bg-blue-50");
    else dropLabel.classList.remove("border-blue-500", "bg-blue-50");
    if (ev === "drop") {
      const f = e.dataTransfer.files[0];
      if (f && f.type.startsWith("image/")) {
        $("#file-input").files = e.dataTransfer.files;
        $("#file-input").dispatchEvent(new Event("change"));
      }
    }
  });
});

window.addEventListener("paste", (e) => {
  for (const item of e.clipboardData?.items || []) {
    if (item.type.startsWith("image/")) {
      const f = item.getAsFile();
      const dt = new DataTransfer();
      dt.items.add(f);
      $("#file-input").files = dt.files;
      $("#file-input").dispatchEvent(new Event("change"));
      break;
    }
  }
});

// ---------------- OCR 调用 ----------------
$("#ocr-btn").addEventListener("click", async () => {
  if (!state.imageFile || state.isLoading) return;
  const btn = $("#ocr-btn");
  btn.disabled = true;
  btn.textContent = "识别中...";
  try {
    const fd = new FormData();
    fd.append("file", state.imageFile);
    const r = await fetch("/api/ocr", { method: "POST", body: fd });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "OCR 失败");
    setLatexValue(data.latex);
  } catch (e) {
    alert("OCR 失败: " + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "识别公式";
  }
});

// ===========================================================================
//  MathLive 公式编辑器 (WYSIWYG) <-> textarea 源码 双向同步
// ===========================================================================

let _syncing = false; // 防止 mathfield <-> textarea 互相触发死循环

function getMathField() {
  return document.getElementById("math-field");
}

/** 把 LaTeX 同时写入 mathfield 与 textarea, 并刷新预览。 */
function setLatexValue(latex) {
  const tex = latex == null ? "" : String(latex);
  _syncing = true;
  try {
    const mf = getMathField();
    if (mf) {
      // MathLive 0.x: setValue 可以静默不触发 input 事件
      if (typeof mf.setValue === "function") {
        mf.setValue(tex, { silenceNotifications: true });
      } else {
        mf.value = tex;
      }
    }
    const ta = $("#latex-edit");
    if (ta) ta.value = tex;
  } finally {
    _syncing = false;
  }
  updatePreview();
}

/** 当前公式的最新 LaTeX, 优先取 textarea (与 mathfield 始终同步)。 */
function getCurrentLatex() {
  return $("#latex-edit").value.trim();
}

function initMathField() {
  const mf = getMathField();
  if (!mf) return;

  // 关闭那个铺满底部、令人发指的虚拟键盘 (新旧 API 全打)
  try {
    if (window.mathVirtualKeyboard) {
      window.mathVirtualKeyboard.visible = false;
      window.mathVirtualKeyboard.policy = "manual"; // 仅在手动调用时才弹出
    }
  } catch (e) { /* 忽略 */ }
  mf.setAttribute("math-virtual-keyboard-policy", "manual");

  // MathLive 老 API (0.94 及以前)
  if (typeof mf.setOptions === "function") {
    try {
      mf.setOptions({
        virtualKeyboardMode: "manual",
        smartFence: true,
        smartSuperscript: true,
        removeExtraneousParentheses: true,
      });
    } catch (e) { /* 新版会抛错, 忽略 */ }
  }
  // MathLive 0.95+ 直接设属性
  try { mf.smartFence = true; } catch (e) {}
  try { mf.smartSuperscript = true; } catch (e) {}

  mf.addEventListener("input", () => {
    if (_syncing) return;
    _syncing = true;
    try {
      const tex = mf.value || "";
      const ta = $("#latex-edit");
      if (ta) ta.value = tex;
    } finally {
      _syncing = false;
    }
    updatePreview();
  });
}

// textarea -> mathfield 反向同步: 用户在源码模式手敲时, mathfield 实时跟上
function syncMathFieldFromTextarea() {
  if (_syncing) return;
  const mf = getMathField();
  if (!mf) return;
  _syncing = true;
  try {
    const tex = $("#latex-edit").value || "";
    if (typeof mf.setValue === "function") {
      mf.setValue(tex, { silenceNotifications: true });
    } else {
      mf.value = tex;
    }
  } finally {
    _syncing = false;
  }
}

// 编辑模式切换 (公式编辑器 / LaTeX 源码)
function setupEditModeTabs() {
  document.querySelectorAll(".edit-mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchEditMode(btn.dataset.mode));
  });
}

function switchEditMode(mode) {
  document.querySelectorAll(".edit-mode-btn").forEach((b) => {
    const active = b.dataset.mode === mode;
    b.classList.toggle("bg-blue-600", active);
    b.classList.toggle("text-white", active);
    b.classList.toggle("bg-slate-100", !active);
    b.classList.toggle("text-slate-600", !active);
  });
  $("#mode-visual").classList.toggle("hidden", mode !== "visual");
  $("#mode-latex").classList.toggle("hidden", mode !== "latex");
}

// ---------------- LaTeX 工具栏 ----------------
// 片段中使用 `▮` 表示插入后光标位置 (会被去掉, 并把光标放在该位置)
const LATEX_TOOLBAR = [
  { group: "结构", items: [
    { label: "a/b",   snippet: "\\frac{▮}{}",                          title: "分式 \\frac{a}{b}" },
    { label: "√",     snippet: "\\sqrt{▮}",                            title: "平方根 \\sqrt{a}" },
    { label: "ⁿ√",    snippet: "\\sqrt[▮]{}",                          title: "n 次根 \\sqrt[n]{a}" },
    { label: "x²",    snippet: "^{▮}",                                 title: "上标 ^{}" },
    { label: "x₁",    snippet: "_{▮}",                                 title: "下标 _{}" },
    { label: "∫",     snippet: "\\int_{▮}^{} \\,dx",                   title: "积分" },
    { label: "∑",     snippet: "\\sum_{i=▮}^{n}",                      title: "求和" },
    { label: "∏",     snippet: "\\prod_{i=▮}^{n}",                     title: "求积" },
    { label: "lim",   snippet: "\\lim_{x \\to ▮}",                     title: "极限" },
    { label: "d/dx",  snippet: "\\frac{d▮}{dx}",                       title: "导数" },
    { label: "∂/∂x",  snippet: "\\frac{\\partial ▮}{\\partial x}",     title: "偏导" },
  ]},
  { group: "矩阵", items: [
    { label: "(2×2)",   snippet: "\\begin{pmatrix} ▮ & \\\\ & \\end{pmatrix}",     title: "圆括号矩阵" },
    { label: "[2×2]",   snippet: "\\begin{bmatrix} ▮ & \\\\ & \\end{bmatrix}",     title: "方括号矩阵" },
    { label: "|2×2|",   snippet: "\\begin{vmatrix} ▮ & \\\\ & \\end{vmatrix}",     title: "行列式" },
    { label: "分段",    snippet: "\\begin{cases} ▮ & \\text{if } \\\\ & \\text{otherwise} \\end{cases}", title: "分段函数" },
    { label: "方程组",  snippet: "\\begin{aligned} ▮ &= \\\\ &= \\end{aligned}",   title: "对齐方程组" },
  ]},
  { group: "符号", items: [
    { label: "∞",  snippet: "\\infty",     title: "无穷" },
    { label: "→",  snippet: "\\to",        title: "箭头" },
    { label: "⇒",  snippet: "\\Rightarrow", title: "推出" },
    { label: "±",  snippet: "\\pm",        title: "正负" },
    { label: "×",  snippet: "\\times",     title: "乘号" },
    { label: "·",  snippet: "\\cdot",      title: "点乘" },
    { label: "÷",  snippet: "\\div",       title: "除号" },
    { label: "≤",  snippet: "\\le",        title: "小于等于" },
    { label: "≥",  snippet: "\\ge",        title: "大于等于" },
    { label: "≠",  snippet: "\\neq",       title: "不等于" },
    { label: "≈",  snippet: "\\approx",    title: "约等于" },
    { label: "∂",  snippet: "\\partial",   title: "偏微分符号" },
    { label: "∇",  snippet: "\\nabla",     title: "Nabla" },
    { label: "∈",  snippet: "\\in",        title: "属于" },
    { label: "⊆",  snippet: "\\subseteq",  title: "子集" },
    { label: "∪",  snippet: "\\cup",       title: "并" },
    { label: "∩",  snippet: "\\cap",       title: "交" },
  ]},
];

const GREEK_LETTERS = [
  ["α","\\alpha"],   ["β","\\beta"],    ["γ","\\gamma"],   ["δ","\\delta"],
  ["ε","\\epsilon"], ["ζ","\\zeta"],    ["η","\\eta"],     ["θ","\\theta"],
  ["ι","\\iota"],    ["κ","\\kappa"],   ["λ","\\lambda"],  ["μ","\\mu"],
  ["ν","\\nu"],      ["ξ","\\xi"],      ["π","\\pi"],      ["ρ","\\rho"],
  ["σ","\\sigma"],   ["τ","\\tau"],     ["υ","\\upsilon"], ["φ","\\phi"],
  ["χ","\\chi"],     ["ψ","\\psi"],     ["ω","\\omega"],
  ["Γ","\\Gamma"],   ["Δ","\\Delta"],   ["Θ","\\Theta"],   ["Λ","\\Lambda"],
  ["Ξ","\\Xi"],      ["Π","\\Pi"],      ["Σ","\\Sigma"],   ["Υ","\\Upsilon"],
  ["Φ","\\Phi"],     ["Ψ","\\Psi"],     ["Ω","\\Omega"],
];

function buildToolbar() {
  const bar = $("#latex-toolbar");
  if (!bar) return;
  const groups = LATEX_TOOLBAR.map((g, gi) => {
    const btns = g.items.map((it) => `
      <button type="button" class="latex-btn" data-snippet="${escapeAttr(it.snippet)}" title="${escapeAttr(it.title || "")}">
        ${escapeHtml(it.label)}
      </button>
    `).join("");
    return `
      <div class="latex-group" data-group="${escapeAttr(g.group)}">
        <span class="latex-group-label">${escapeHtml(g.group)}</span>
        ${btns}
      </div>
      ${gi < LATEX_TOOLBAR.length - 1 ? '<span class="latex-sep">·</span>' : ""}
    `;
  }).join("");
  bar.innerHTML = `
    ${groups}
    <span class="latex-sep">·</span>
    <button type="button" id="greek-toggle" class="latex-btn" title="希腊字母 (展开/收起)">希腊 Σ</button>
  `;

  bar.querySelectorAll(".latex-btn[data-snippet]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      insertSnippet(btn.dataset.snippet);
    });
  });

  $("#greek-toggle").addEventListener("click", (e) => {
    e.preventDefault();
    const panel = $("#greek-panel");
    panel.classList.toggle("hidden");
  });

  buildGreekPanel();
}

function buildGreekPanel() {
  const panel = $("#greek-panel");
  if (!panel) return;
  panel.innerHTML = GREEK_LETTERS.map(([ch, tex]) => `
    <button type="button" class="latex-greek-btn" data-snippet="${escapeAttr(tex)}" title="${escapeAttr(tex)}">
      ${escapeHtml(ch)}
    </button>
  `).join("");
  panel.querySelectorAll(".latex-greek-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      insertSnippet(btn.dataset.snippet);
    });
  });
}

/** 当前是否处于 WYSIWYG (公式编辑器) 模式 */
function isWysiwygMode() {
  const v = document.getElementById("mode-visual");
  return v && !v.classList.contains("hidden");
}

/** 工具栏统一入口: WYSIWYG 模式走 mf.insert(), 源码模式走 textarea。 */
function insertSnippet(snippet) {
  if (isWysiwygMode()) {
    const mf = getMathField();
    if (mf && typeof mf.insert === "function") {
      // ▮ 标记换成 MathLive 的可见占位符, 插入后光标自动落入
      const tex = snippet.replace(/▮/g, "\\placeholder{}");
      try {
        mf.insert(tex, { selectionMode: "placeholder", focus: true });
      } catch (e) {
        // MathLive 旧版可能不接受这种 options, 兜底
        mf.insert(tex);
      }
      mf.focus();
      return;
    }
  }
  insertSnippetAtCursor($("#latex-edit"), snippet);
}

/** 在 textarea 的光标位置插入片段; 片段中的 `▮` 标记会被去除并把光标放到该处。 */
function insertSnippetAtCursor(textarea, snippet) {
  textarea.focus();
  const start = textarea.selectionStart ?? textarea.value.length;
  const end = textarea.selectionEnd ?? textarea.value.length;
  const cursorMarkIdx = snippet.indexOf("▮");
  const cleanSnippet = snippet.replace(/▮/g, "");
  const before = textarea.value.slice(0, start);
  const after = textarea.value.slice(end);
  textarea.value = before + cleanSnippet + after;
  const newPos = cursorMarkIdx >= 0
    ? start + cursorMarkIdx
    : start + cleanSnippet.length;
  textarea.setSelectionRange(newPos, newPos);
  textarea.dispatchEvent(new Event("input", { bubbles: true }));
}

function escapeAttr(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

// ---------------- LaTeX 实时预览 (带错误高亮) ----------------
let previewTimer;
$("#latex-edit").addEventListener("input", () => {
  // textarea 是用户在 LaTeX 源码模式下手敲, 同步给 mathfield
  syncMathFieldFromTextarea();
  clearTimeout(previewTimer);
  previewTimer = setTimeout(updatePreview, 200);
});

function updatePreview() {
  const tex = $("#latex-edit").value.trim();
  const box = $("#latex-preview");
  const errBox = $("#latex-error-box");
  const errPre = $("#latex-error");
  const status = $("#latex-status");

  // 重置状态
  errBox.classList.add("hidden");
  errPre.textContent = "";
  status.textContent = "";
  status.className = "text-xs";

  if (!tex) {
    box.innerHTML = '<span class="text-slate-400">(预览区)</span>';
    return;
  }

  if (!window.katex) {
    // KaTeX 还没加载完, 兜底渲染
    box.innerHTML = `<div>$$${tex}$$</div>`;
    renderMathIn(box);
    return;
  }

  try {
    box.innerHTML = "";
    const display = document.createElement("div");
    box.appendChild(display);
    window.katex.render(tex, display, {
      displayMode: true,
      throwOnError: true,
      strict: "ignore",
      output: "html",
    });
    box.classList.remove("text-slate-400");
    status.textContent = "✓ 语法正确";
    status.classList.add("text-emerald-600");
  } catch (e) {
    const msg = (e && e.message) ? e.message : String(e);
    box.innerHTML = `
      <div class="text-left text-xs font-mono text-slate-700 whitespace-pre-wrap break-all">${escapeHtml(tex)}</div>
      <div class="text-xs text-red-500 mt-2">⚠ ${escapeHtml(extractKatexShortError(msg))}</div>
    `;
    errBox.classList.remove("hidden");
    errPre.textContent = msg;
    status.textContent = "✗ 有语法错误";
    status.classList.add("text-red-500");
  }
}

/** KaTeX 错误形如 "KaTeX parse error: Undefined control sequence: \\frax at position 1: \\frax{x}{y}"
 *  简化成一行更友好的内容。 */
function extractKatexShortError(msg) {
  const m = /KaTeX parse error:\s*([^\n]+?)\s+at position/i.exec(msg);
  if (m) return m[1];
  return msg.split("\n")[0];
}

// ---------------- 提交对话 ----------------
$("#send-btn").addEventListener("click", sendChat);

async function sendChat() {
  if (state.isLoading) return;
  const latex = $("#latex-edit").value.trim();
  const question = $("#question").value.trim();
  if (!question) {
    alert("请填写你的问题或思路");
    return;
  }

  state.isLoading = true;
  const sendBtn = $("#send-btn");
  sendBtn.disabled = true;
  sendBtn.textContent = "AI 思考中...";

  appendUserMessage(latex, question);
  const aiNode = appendStreamingBubble();
  const ctx = createStreamCtx(aiNode);

  // 单列堆叠时 (< lg): 提交后自动滚动到聊天区 (输入区在上, 回答在下)
  if (isStacked()) {
    const pane = document.getElementById("chat-pane");
    if (pane) pane.scrollIntoView({ behavior: "smooth", block: "start" });
    if (window.__updateScrollFab) setTimeout(window.__updateScrollFab, 400);
  }

  const isNewConv = !state.conversationId;

  try {
    await streamChat(
      {
        latex,
        question,
        conversation_id: state.conversationId,
      },
      {
        meta: (d) => {
          if (d && d.conversation_id) {
            state.conversationId = d.conversation_id;
          }
        },
        reasoning_delta: (d) => onReasoningDelta(ctx, d.text || ""),
        content_delta: (d) => onContentDelta(ctx, d.text || ""),
        tool_call_start: (d) => onToolCallStart(ctx, d),
        tool_call_result: (d) => onToolCallResult(ctx, d),
        round_end: () => {},
        done: async (d) => {
          finalizeStreamCtx(ctx);
          if (d && d.title) setActiveConvTitle(d.title);
          if (isNewConv || (d && d.title)) {
            await refreshConvList();
          }
          highlightActiveConv();
        },
        error: (d) => {
          appendErrorToNode(aiNode, (d && d.message) || "对话失败");
        },
      },
    );
    $("#question").value = "";
  } catch (e) {
    appendErrorToNode(aiNode, e.message);
  } finally {
    state.isLoading = false;
    sendBtn.disabled = false;
    sendBtn.textContent = "提交给 AI";
  }
}

// ===========================================================================
//  SSE 流式: 解析器 + 增量渲染
// ===========================================================================

/** 简易 SSE 解析: 把 ReadableStream 转换成一系列 handlers 回调。 */
async function streamChat(payload, handlers) {
  const resp = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok || !resp.body) {
    let detail = `HTTP ${resp.status}`;
    try {
      const t = await resp.text();
      detail = t || detail;
    } catch {}
    throw new Error(detail);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let sep;
    while ((sep = buf.indexOf("\n\n")) >= 0) {
      const raw = buf.slice(0, sep);
      buf = buf.slice(sep + 2);
      const ev = parseSseFrame(raw);
      if (!ev) continue;
      const handler = handlers[ev.event];
      if (handler) {
        try {
          await handler(ev.data);
        } catch (e) {
          console.error("SSE handler error", ev.event, e);
        }
      }
    }
  }
}

function parseSseFrame(raw) {
  if (!raw) return null;
  let event = "message";
  const dataLines = [];
  for (const line of raw.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
  }
  let data = null;
  if (dataLines.length) {
    const joined = dataLines.join("\n");
    try { data = JSON.parse(joined); } catch { data = joined; }
  }
  return { event, data };
}

// ---- 增量气泡 ----

function appendStreamingBubble() {
  clearWelcomeIfNeeded();
  const div = document.createElement("div");
  div.className = "msg-ai msg-streaming";
  div.innerHTML = `
    <details class="reasoning-block" hidden>
      <summary class="text-xs text-slate-500 cursor-pointer hover:text-slate-700">💭 思考过程</summary>
      <div class="thinking-box reasoning-text"></div>
    </details>
    <details class="tools-block" open hidden>
      <summary class="text-xs text-slate-500 cursor-pointer hover:text-slate-700">
        🔧 工具调用 (<span class="tools-count">0</span>)
      </summary>
      <div class="tools-list"></div>
    </details>
    <div class="answer-area">
      <span class="text-slate-400 text-sm inline-flex items-center gap-2">
        <span class="inline-block w-2 h-2 rounded-full bg-blue-500 animate-pulse"></span>
        正在生成...
      </span>
    </div>
  `;
  $("#chat-history").appendChild(div);
  scrollChatToBottom();
  return div;
}

function createStreamCtx(node) {
  return {
    node,
    answer: "",
    reasoning: "",
    answerStarted: false,
    toolBubbles: new Map(),    // id -> el
    rerenderTimer: null,
  };
}

function onReasoningDelta(ctx, delta) {
  if (!delta) return;
  ctx.reasoning += delta;
  const block = ctx.node.querySelector(".reasoning-block");
  const txt = ctx.node.querySelector(".reasoning-text");
  if (block.hidden) {
    block.hidden = false;
    block.open = true;
  }
  txt.textContent = ctx.reasoning;
  scrollChatToBottom();
}

function onContentDelta(ctx, delta) {
  if (!delta) return;
  if (!ctx.answerStarted) {
    ctx.answerStarted = true;
    // 收到第一个 token 时收起思考框, 让用户聚焦回答
    const block = ctx.node.querySelector(".reasoning-block");
    if (!block.hidden) block.open = false;
    ctx.node.querySelector(".answer-area").innerHTML = "";
  }
  ctx.answer += delta;
  scheduleAnswerRerender(ctx);
}

function scheduleAnswerRerender(ctx) {
  if (ctx.rerenderTimer) return;
  ctx.rerenderTimer = setTimeout(() => {
    ctx.rerenderTimer = null;
    const area = ctx.node.querySelector(".answer-area");
    area.innerHTML = marked.parse(ctx.answer, { breaks: true });
    renderMathIn(area);
    scrollChatToBottom();
  }, 80);
}

function onToolCallStart(ctx, d) {
  const block = ctx.node.querySelector(".tools-block");
  block.hidden = false;
  const list = ctx.node.querySelector(".tools-list");
  const el = document.createElement("div");
  el.className = "tool-bubble tool-running";
  el.dataset.id = d.id;
  const args = safeJson(d.arguments);
  el.innerHTML = `
    <div class="flex items-center gap-2">
      <span class="inline-block w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse"></span>
      🔧 <b>${escapeHtml(d.name)}</b>(${escapeHtml(args)})
      <span class="tool-status text-amber-600 text-[10px]">执行中...</span>
    </div>`;
  list.appendChild(el);
  ctx.toolBubbles.set(d.id, el);
  updateToolsCount(ctx);
  scrollChatToBottom();
}

function onToolCallResult(ctx, d) {
  const el = ctx.toolBubbles.get(d.id);
  const res = safeJson(d.result);
  if (!el) {
    // 兜底: start 没收到, 直接追加一条完成态
    const list = ctx.node.querySelector(".tools-list");
    const block = ctx.node.querySelector(".tools-block");
    block.hidden = false;
    const div = document.createElement("div");
    div.className = "tool-bubble";
    div.innerHTML = `🔧 <b>${escapeHtml(d.name)}</b> → ${escapeHtml(res)}`;
    list.appendChild(div);
    updateToolsCount(ctx);
    return;
  }
  el.classList.remove("tool-running");
  el.innerHTML = `🔧 <b>${escapeHtml(d.name)}</b> → ${escapeHtml(res)}`;
}

function updateToolsCount(ctx) {
  const el = ctx.node.querySelector(".tools-count");
  if (el) el.textContent = String(ctx.toolBubbles.size || ctx.node.querySelectorAll(".tools-list .tool-bubble").length);
}

function finalizeStreamCtx(ctx) {
  if (ctx.rerenderTimer) {
    clearTimeout(ctx.rerenderTimer);
    ctx.rerenderTimer = null;
  }
  const area = ctx.node.querySelector(".answer-area");
  if (ctx.answer) {
    area.innerHTML = marked.parse(ctx.answer, { breaks: true });
    renderMathIn(area);
  } else if (!ctx.answerStarted) {
    area.innerHTML = `<span class="text-slate-400 text-sm">(模型未返回内容)</span>`;
  }
  ctx.node.classList.remove("msg-streaming");
  scrollChatToBottom();
}

function appendErrorToNode(node, msg) {
  const div = document.createElement("div");
  div.className = "text-red-500 text-sm mt-2";
  div.textContent = `❌ ${msg}`;
  node.appendChild(div);
  scrollChatToBottom();
}

function safeJson(v) {
  try { return JSON.stringify(v); } catch { return String(v); }
}

// ---------------- 渲染消息 ----------------
function clearWelcomeIfNeeded() {
  const hist = $("#chat-history");
  if (hist.children.length === 1 && hist.children[0].classList.contains("text-slate-400")) {
    hist.innerHTML = "";
  }
}

function appendUserMessage(latex, question) {
  clearWelcomeIfNeeded();
  const div = document.createElement("div");
  div.className = "msg-user";
  let html = "";
  if (latex) html += `<div class="text-xs text-slate-500 mb-1">公式</div><div>$$${escapeHtml(latex)}$$</div>`;
  html += `<div class="text-xs text-slate-500 mt-2 mb-1">问题</div><div>${escapeHtml(question)}</div>`;
  div.innerHTML = html;
  $("#chat-history").appendChild(div);
  renderMathIn(div);
  scrollChatToBottom();
}

function appendLoadingBubble() {
  const div = document.createElement("div");
  div.className = "msg-ai";
  div.innerHTML = `<div class="text-slate-400 text-sm flex items-center gap-2">
    <span class="inline-block w-2 h-2 rounded-full bg-blue-500 animate-pulse"></span>
    AI 正在思考与计算...
  </div>`;
  $("#chat-history").appendChild(div);
  scrollChatToBottom();
  return div;
}

function renderAiTurn(node, data) {
  const parts = [];

  if (data.reasoning || data.ai_reasoning) {
    const r = data.reasoning || data.ai_reasoning;
    parts.push(`<details><summary class="text-xs text-slate-500 cursor-pointer hover:text-slate-700">💭 思考过程</summary>
      <div class="thinking-box">${escapeHtml(r)}</div></details>`);
  }

  const toolCalls = data.tool_calls || [];
  if (toolCalls.length) {
    const items = toolCalls.map((tc) => {
      const args = JSON.stringify(tc.arguments);
      const res = JSON.stringify(tc.result);
      return `<div class="tool-bubble">🔧 <b>${tc.name}</b>(${escapeHtml(args)}) → ${escapeHtml(res)}</div>`;
    }).join("");
    parts.push(`<details open><summary class="text-xs text-slate-500 cursor-pointer hover:text-slate-700">🔧 工具调用 (${toolCalls.length})</summary>${items}</details>`);
  }

  const answer = data.answer || data.ai_answer || "";
  const html = marked.parse(answer, { breaks: true });
  parts.push(`<div>${html}</div>`);

  node.innerHTML = parts.join("");
  renderMathIn(node);
}

function replaceLoadingWithAnswer(node, data) {
  renderAiTurn(node, data);
  scrollChatToBottom();
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

function scrollChatToBottom() {
  const el = $("#chat-history");
  el.scrollTop = el.scrollHeight;
}

// ===========================================================================
//  对话历史 (sidebar + 持久化)
// ===========================================================================

function resetChatArea(welcomeText = null) {
  const text = welcomeText ?? "🧮 上传公式 + 写下你的问题, 让 AI 来帮你梳理思路。";
  $("#chat-history").innerHTML =
    `<div class="text-slate-400 text-sm text-center py-12">${escapeHtml(text)}</div>`;
}

function setActiveConvTitle(title) {
  const el = $("#conv-title");
  el.textContent = title || "AI 回答";
  el.title = title || "";
}

async function refreshConvList() {
  const box = $("#conv-list");
  try {
    const r = await fetch("/api/conversations");
    const data = await r.json();
    const items = data.items || [];
    if (!items.length) {
      box.innerHTML = `<div class="text-xs text-slate-400 px-2 py-3 text-center">还没有对话, 点击右上 + 新建</div>`;
      return;
    }
    box.innerHTML = items.map((c) => convItemHtml(c)).join("");
    bindConvItemEvents();
    highlightActiveConv();
  } catch (e) {
    box.innerHTML = `<div class="text-xs text-red-500 px-2 py-3">加载失败: ${escapeHtml(e.message)}</div>`;
  }
}

function convItemHtml(c) {
  const subtitle = `${c.turn_count || 0} 轮 · ${formatTime(c.updated_at)}`;
  return `
    <div class="conv-item group flex items-start gap-1 px-2 py-2 rounded cursor-pointer hover:bg-slate-100" data-id="${c.id}">
      <div class="flex-1 min-w-0">
        <div class="conv-title truncate" title="${escapeHtml(c.title)}">${escapeHtml(c.title)}</div>
        <div class="text-[10px] text-slate-400 truncate">${escapeHtml(subtitle)}</div>
      </div>
    </div>`;
}

function formatTime(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    const now = new Date();
    const sameDay = d.toDateString() === now.toDateString();
    if (sameDay) {
      return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }
    return d.toLocaleDateString();
  } catch {
    return iso;
  }
}

function bindConvItemEvents() {
  document.querySelectorAll(".conv-item").forEach((el) => {
    el.addEventListener("click", () => {
      const id = el.dataset.id;
      if (id) loadConversation(id);
    });
  });
}

function highlightActiveConv() {
  document.querySelectorAll(".conv-item").forEach((el) => {
    const active = el.dataset.id === state.conversationId;
    el.classList.toggle("bg-blue-50", active);
    el.classList.toggle("text-blue-700", active);
  });
}

async function loadConversation(cid) {
  if (state.isLoading) return;
  try {
    const r = await fetch(`/api/conversations/${cid}`);
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "加载失败");

    state.conversationId = data.id;
    setActiveConvTitle(data.title);
    renderTurnsIntoChat(data.turns || []);
    highlightActiveConv();
    closeSidebar();
    // 单列堆叠时自动滚到聊天区
    if (isStacked()) {
      const pane = document.getElementById("chat-pane");
      if (pane) pane.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  } catch (e) {
    alert("加载对话失败: " + e.message);
  }
}

function renderTurnsIntoChat(turns) {
  const hist = $("#chat-history");
  hist.innerHTML = "";
  if (!turns.length) {
    resetChatArea();
    return;
  }
  turns.forEach((t) => {
    appendUserMessage(t.user_latex || "", t.user_question || "");
    const aiNode = document.createElement("div");
    aiNode.className = "msg-ai";
    hist.appendChild(aiNode);
    renderAiTurn(aiNode, {
      ai_answer: t.ai_answer,
      ai_reasoning: t.ai_reasoning,
      tool_calls: t.tool_calls,
    });
  });
  scrollChatToBottom();
}

// ---- 新建 / 重命名 / 删除 ----
function newConversation() {
  state.conversationId = null;
  setActiveConvTitle("AI 回答");
  resetChatArea();
  highlightActiveConv();
  closeSidebar();
  if (isStacked()) {
    window.scrollTo({ top: 0, behavior: "smooth" });
  } else {
    $("#question").focus();
  }
}
$("#new-conv-btn").addEventListener("click", newConversation);
const newConvMobile = document.getElementById("new-conv-btn-mobile");
if (newConvMobile) newConvMobile.addEventListener("click", newConversation);

$("#rename-conv-btn").addEventListener("click", async () => {
  if (!state.conversationId) return alert("请先选中一个已有对话");
  const cur = $("#conv-title").textContent || "";
  const t = prompt("重命名对话", cur);
  if (t === null) return;
  const title = t.trim();
  if (!title) return;
  try {
    const r = await fetch(`/api/conversations/${state.conversationId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    });
    if (!r.ok) {
      const data = await r.json().catch(() => ({}));
      throw new Error(data.detail || `HTTP ${r.status}`);
    }
    setActiveConvTitle(title);
    await refreshConvList();
  } catch (e) {
    alert("重命名失败: " + e.message);
  }
});

$("#delete-conv-btn").addEventListener("click", async () => {
  if (!state.conversationId) return alert("请先选中一个已有对话");
  if (!confirm("确定删除当前对话? 此操作不可恢复。")) return;
  try {
    const r = await fetch(`/api/conversations/${state.conversationId}`, {
      method: "DELETE",
    });
    if (!r.ok) {
      const data = await r.json().catch(() => ({}));
      throw new Error(data.detail || `HTTP ${r.status}`);
    }
    state.conversationId = null;
    setActiveConvTitle("AI 回答");
    resetChatArea();
    await refreshConvList();
  } catch (e) {
    alert("删除失败: " + e.message);
  }
});

// ===========================================================================
//  移动端: sidebar 抽屉 + 浮动跳转按钮
// ===========================================================================

/** < md (768px): sidebar 是 drawer */
function isMobile() {
  return window.matchMedia("(max-width: 767.98px)").matches;
}
/** < lg (1024px): 输入 / 聊天单列堆叠, 需要 FAB + auto-scroll */
function isStacked() {
  return window.matchMedia("(max-width: 1023.98px)").matches;
}

function openSidebar() {
  const sb = document.getElementById("sidebar");
  const ov = document.getElementById("sidebar-overlay");
  if (!sb || !ov) return;
  sb.classList.add("open");
  ov.classList.remove("hidden");
  document.body.style.overflow = "hidden";
}

function closeSidebar() {
  const sb = document.getElementById("sidebar");
  const ov = document.getElementById("sidebar-overlay");
  if (!sb || !ov) return;
  sb.classList.remove("open");
  ov.classList.add("hidden");
  document.body.style.overflow = "";
}

(function setupSidebarDrawer() {
  const toggle = document.getElementById("sidebar-toggle");
  const closeBtn = document.getElementById("sidebar-close");
  const overlay = document.getElementById("sidebar-overlay");
  if (toggle) toggle.addEventListener("click", openSidebar);
  if (closeBtn) closeBtn.addEventListener("click", closeSidebar);
  if (overlay) overlay.addEventListener("click", closeSidebar);
  // 切到桌面尺寸时, 自动清理抽屉态
  window.addEventListener("resize", () => {
    if (!isMobile()) closeSidebar();
  });
})();

/** 移动端: 提交后/滚动到一定位置时显示浮动跳转按钮.
 *  在顶部时显示 "↓ 跳到回答", 在底部时显示 "↑ 回到输入". */
(function setupScrollFab() {
  const fab = document.getElementById("scroll-fab");
  const icon = document.getElementById("scroll-fab-icon");
  if (!fab || !icon) return;

  let lastMode = null; // "down" | "up"

  function setMode(mode) {
    if (mode === lastMode) return;
    lastMode = mode;
    if (mode === "down") {
      icon.innerHTML = '<polyline points="6 9 12 15 18 9"/>'; // ↓
      fab.title = "跳到回答";
      fab.onclick = () => {
        const pane = document.getElementById("chat-pane");
        if (pane) pane.scrollIntoView({ behavior: "smooth", block: "start" });
      };
    } else {
      icon.innerHTML = '<polyline points="18 15 12 9 6 15"/>'; // ↑
      fab.title = "回到输入";
      fab.onclick = () => window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  function update() {
    if (!isStacked()) {
      fab.classList.remove("show");
      return;
    }
    const innerH = window.innerHeight;
    const fullH = document.documentElement.scrollHeight;
    if (fullH - innerH < 200) {
      fab.classList.remove("show");
      return;
    }
    fab.classList.add("show");
    const pane = document.getElementById("chat-pane");
    if (!pane) return;
    const rect = pane.getBoundingClientRect();
    const inView = rect.top < innerH * 0.5 && rect.bottom > innerH * 0.2;
    setMode(inView ? "up" : "down");
  }

  window.addEventListener("scroll", update, { passive: true });
  window.addEventListener("resize", update);
  // 暴露给 sendChat 用
  window.__updateScrollFab = update;
  update();
})();

// ---------------- 启动 ----------------
buildToolbar();
setupEditModeTabs();

// MathLive 由 <script defer> 本地加载; 自定义元素准备好后再绑定 (最多重试 ~5s)
function tryInitMathField(retries = 50) {
  const mf = getMathField();
  // mathfield 已升级为 web component 时, 通常有 setValue/insert 方法
  if (mf && (typeof mf.setValue === "function" || typeof mf.insert === "function")) {
    initMathField();
    console.log("[MathLive] math-field 初始化完成");
    return;
  }
  if (retries > 0) {
    setTimeout(() => tryInitMathField(retries - 1), 100);
  } else {
    fallbackToLatexOnly("[MathLive] 加载超时 — 是否漏跑 setup_vendor.py?");
  }
}

function fallbackToLatexOnly(reason) {
  console.warn(reason, "→ 仅使用 LaTeX 源码模式");
  document.querySelectorAll('.edit-mode-btn[data-mode="visual"]').forEach((b) => b.classList.add("hidden"));
  switchEditMode("latex");
}

tryInitMathField();

checkHealth();
updatePreview();
refreshConvList();
