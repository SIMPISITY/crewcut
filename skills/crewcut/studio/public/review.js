// Review room: live preview (HyperFrames player or a draft video), drawn notes, Claude panel, approve and render.
import { api, get, h, clear, svg, ICONS, toast, fmtBytes, fmtDate, timecode, statusChip, chip, STATUS, onServerEvent } from "./core.js";

const ACCENT = "#ff5a36";
const TOOLS = [
  { id: "select", key: "v", label: "Select", icon: "select" },
  { id: "circle", key: "c", label: "Circle", icon: "circle" },
  { id: "box", key: "b", label: "Box", icon: "box" },
  { id: "arrow", key: "a", label: "Arrow", icon: "arrow" },
  { id: "pen", key: "p", label: "Pen", icon: "pen" },
];
const LABEL = { draft: "Draft", submitted: "Submitted", updated: "Updated", approved: "Approved" };

let playerScript = null;
function loadPlayerScript() {
  if (customElements.get("hyperframes-player")) return Promise.resolve();
  if (!playerScript) {
    playerScript = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "/vendor/hyperframes-player.js";
      s.onload = () => resolve();
      s.onerror = () => {
        playerScript = null;
        reject(new Error("The HyperFrames player script is missing (public/vendor/hyperframes-player.js)."));
      };
      document.head.appendChild(s);
    });
  }
  return playerScript;
}

const pad = (n) => String(n).padStart(2, "0");
// Your computer's local time with its offset, as reference/formats.md requires for every stored time.
const TZ_MIN = -new Date().getTimezoneOffset();
const OFF = `${TZ_MIN >= 0 ? "+" : "-"}${pad(Math.floor(Math.abs(TZ_MIN) / 60))}:${pad(Math.abs(TZ_MIN) % 60)}`;
const localShift = (d) => new Date(d.getTime() + TZ_MIN * 60000); // read with getUTC*
function isoLocal(d = new Date()) {
  const q = localShift(d);
  return `${q.getUTCFullYear()}-${pad(q.getUTCMonth() + 1)}-${pad(q.getUTCDate())}T${pad(q.getUTCHours())}:${pad(q.getUTCMinutes())}:${pad(q.getUTCSeconds())}${OFF}`;
}
function newNoteId() {
  const q = localShift(new Date());
  const hex = Array.from(crypto.getRandomValues(new Uint8Array(2)), (b) => b.toString(16).padStart(2, "0")).join("");
  return `n_${q.getUTCFullYear()}${pad(q.getUTCMonth() + 1)}${pad(q.getUTCDate())}T${pad(q.getUTCHours())}${pad(q.getUTCMinutes())}${pad(q.getUTCSeconds())}_${hex}`;
}
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const isTyping = (el) => el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable);

// ---------- shape drawing (points are 0..1 of the frame) ----------
function drawShape(ctx, s, w, hgt, lw, colour) {
  const pts = s.points.map(([x, y]) => [x * w, y * hgt]);
  ctx.save();
  ctx.strokeStyle = colour || s.color || ACCENT;
  ctx.fillStyle = colour || s.color || ACCENT;
  ctx.lineWidth = lw;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.shadowColor = "rgba(0,0,0,0.35)";
  ctx.shadowBlur = lw * 1.2;
  if (s.type === "circle" && pts.length >= 2) {
    const [a, b] = pts;
    ctx.beginPath();
    ctx.ellipse((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Math.max(1, Math.abs(b[0] - a[0]) / 2), Math.max(1, Math.abs(b[1] - a[1]) / 2), 0, 0, Math.PI * 2);
    ctx.stroke();
  } else if (s.type === "box" && pts.length >= 2) {
    const [a, b] = pts;
    ctx.strokeRect(Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1]));
  } else if (s.type === "arrow" && pts.length >= 2) {
    const [a, b] = pts;
    const ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const head = Math.min(Math.max(lw * 4.5, 10), len * 0.6 + lw * 2);
    ctx.beginPath();
    ctx.moveTo(a[0], a[1]);
    ctx.lineTo(b[0], b[1]);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(b[0], b[1]);
    ctx.lineTo(b[0] - head * Math.cos(ang - 0.5), b[1] - head * Math.sin(ang - 0.5));
    ctx.moveTo(b[0], b[1]);
    ctx.lineTo(b[0] - head * Math.cos(ang + 0.5), b[1] - head * Math.sin(ang + 0.5));
    ctx.stroke();
  } else if (s.type === "pen" && pts.length) {
    ctx.beginPath();
    if (pts.length === 1) {
      ctx.arc(pts[0][0], pts[0][1], lw / 2, 0, Math.PI * 2);
      ctx.fill();
    } else {
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
      ctx.stroke();
    }
  }
  ctx.restore();
}

function bbox(s) {
  const xs = s.points.map((p) => p[0]);
  const ys = s.points.map((p) => p[1]);
  return { x0: Math.min(...xs), y0: Math.min(...ys), x1: Math.max(...xs), y1: Math.max(...ys) };
}

function segDist(px, py, ax, ay, bx, by) {
  const dx = bx - ax;
  const dy = by - ay;
  const l2 = dx * dx + dy * dy;
  let t = l2 ? ((px - ax) * dx + (py - ay) * dy) / l2 : 0;
  t = clamp(t, 0, 1);
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
}

// Distance in pixels from a point to a shape's outline (inside a circle or box counts as a hit).
function shapeDist(s, px, py, w, hgt) {
  const pts = s.points.map(([x, y]) => [x * w, y * hgt]);
  if (s.type === "circle" || s.type === "box") {
    const [a, b] = pts;
    const x0 = Math.min(a[0], b[0]), x1 = Math.max(a[0], b[0]), y0 = Math.min(a[1], b[1]), y1 = Math.max(a[1], b[1]);
    if (px >= x0 && px <= x1 && py >= y0 && py <= y1) return 0;
    const dx = Math.max(x0 - px, 0, px - x1);
    const dy = Math.max(y0 - py, 0, py - y1);
    return Math.hypot(dx, dy);
  }
  if (pts.length === 1) return Math.hypot(px - pts[0][0], py - pts[0][1]);
  let d = Infinity;
  for (let i = 1; i < pts.length; i++) d = Math.min(d, segDist(px, py, pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]));
  return d;
}

export async function reviewPage(page, id, ctx) {
  let view = await get(`/api/projects/${encodeURIComponent(id)}`);
  let project = view.project;
  const fps = view.fps || 30;
  const W = Number(project.width) || 1080;
  const H = Number(project.height) || 1920;
  const kind = project.edit?.kind === "hyperframes" ? "hyperframes" : "video";
  const isLive = kind === "hyperframes" && project.route !== "external";
  let hookId = view.hooks[0]?.id || "A";
  let notes = [];
  let notesJson = "";
  let messages = [];
  let msgsJson = "";
  let tool = "select";
  let pending = null; // { t, frame, tag, shapes: [], frameCanvas }
  let drawing = null; // shape being drawn
  let selected = null; // { owner: noteId | "pending", index }
  let activeNoteId = null;
  let editingId = null;
  let undoStack = [];
  let redoStack = [];
  let el = null; // player element
  let playerReady = false;
  let duration = Number(project.duration) || 0;
  let alive = true;
  let dirty = true;
  let lastT = -1;
  let renderPoll = null;
  let renderState = view.render || { running: false };
  let showClaude = false;
  const timers = [];

  // ---------- DOM ----------
  const room = h("div", { class: "room" });
  const messagesBox = h("div", { class: "messages", "aria-live": "polite" });
  const msgInput = h("textarea", { placeholder: "Message Claude", "aria-label": "Message Claude", rows: 1 });
  const msgSend = h("button", { class: "btn primary", type: "submit" }, "Send");
  const claudeCol = h(
    "aside",
    { class: "panel claude-col", "aria-label": "Claude" },
    h("div", { class: "panel-head" }, h("h2", null, "Claude"), h("span", { class: "spacer" }), h("span", { class: "muted small" }, "messages.jsonl")),
    messagesBox,
    h("form", { class: "msg-form", onsubmit: (e) => (e.preventDefault(), sendMessage()) }, msgInput, msgSend),
  );

  const titleChips = h("div", { class: "row" });
  const switchBtn = h("button", { class: "btn sm narrow-only", onclick: () => toggleClaude() }, "Claude");
  const roomTop = h(
    "div",
    { class: "room-top" },
    h("a", { class: "btn ghost sm", href: "#/projects", title: "All projects" }, "Projects"),
    h("span", { class: "title", title: project.title }, project.title || id),
    titleChips,
    h("span", { style: { flex: "1" } }),
    switchBtn,
  );
  const hookTabs = h("div", { class: "hook-tabs", role: "tablist", "aria-label": "Hook variations" });
  const toolbar = h("div", { class: "toolbar", role: "toolbar", "aria-label": "Drawing tools" });
  const stage = h("div", { class: "stage" });
  const frame = h("div", { class: "frame tool-select" });
  const canvas = h("canvas", { class: "overlay", "aria-label": "Drawing layer" });
  const stageMsg = h("div", { class: "stage-msg" }, "Loading the preview");
  frame.appendChild(canvas);
  stage.append(frame, stageMsg);

  const scrub = h("div", { class: "scrub", role: "slider", tabindex: "0", "aria-label": "Playhead", "aria-valuemin": "0" });
  const scrubTrack = h("div", { class: "scrub-track" });
  const scrubFill = h("div", { class: "scrub-fill" });
  const scrubHead = h("div", { class: "scrub-head" });
  const markersBox = h("div");
  scrub.append(scrubTrack, scrubFill, markersBox, scrubHead);
  const playBtn = h("button", { class: "btn sm icon-only", title: "Play or pause (Space)", "aria-label": "Play" }, svg(ICONS.play));
  const tcEl = h("span", { class: "tc" }, "00:00.00");
  const durEl = h("span", { class: "tc muted" }, "/ 00:00.00");
  const frameEl = h("span", { class: "tc muted small" }, "frame 0");
  const transport = h(
    "div",
    { class: "transport" },
    scrub,
    h(
      "div",
      { class: "transport-row" },
      playBtn,
      h("button", { class: "btn sm icon-only", title: "Back one frame (Left)", "aria-label": "Back one frame", onclick: () => stepFrames(-1) }, svg(ICONS.prev)),
      h("button", { class: "btn sm icon-only", title: "Forward one frame (Right)", "aria-label": "Forward one frame", onclick: () => stepFrames(1) }, svg(ICONS.next)),
      tcEl,
      durEl,
      frameEl,
      h("span", { class: "spacer" }),
      h("button", { class: "btn sm", title: "From the start", onclick: () => replay() }, svg(ICONS.replay), "Replay"),
    ),
  );
  const centre = h("section", { class: "centre", "aria-label": "Preview" }, roomTop, hookTabs, toolbar, stage, transport);

  const notesTitle = h("h2", null, "Notes 0");
  const notesList = h("div", { class: "notes-list" });
  const submitBtn = h("button", { class: "btn primary", onclick: () => submitAll() }, "Submit all");
  const approveBtn = h("button", { class: "btn", onclick: () => approveAll() }, svg(ICONS.tick), "Approve");
  const qualitySel = h(
    "select",
    { "aria-label": "Render quality" },
    [
      ["draft", "Draft"],
      ["1080p", "1080p"],
      ["2k", "2K"],
      ["4k", "4K"],
    ].map(([v, l]) => h("option", { value: v }, l)),
  );
  qualitySel.value = ctx?.state?.config?.render_quality || "2k";
  const renderBtn = h("button", { class: "btn", onclick: () => startRender() }, "Render once");
  const renderInfo = h("div", { class: "small muted" });
  const progress = h("div", { class: "progress", hidden: true }, h("div", { style: { width: "0%" } }));
  const finalsBox = h("div", { class: "finals" });
  const notesCol = h(
    "aside",
    { class: "panel notes-col", "aria-label": "Notes" },
    h(
      "div",
      { class: "panel-head" },
      notesTitle,
      h("span", { class: "spacer" }),
      h("div", { class: "legend" }, Object.entries(STATUS).map(([k, c]) => h("span", null, h("i", { style: { background: c } }), LABEL[k]))),
    ),
    notesList,
    h(
      "div",
      { class: "notes-foot" },
      h("div", { class: "row" }, submitBtn, approveBtn),
      h("div", { class: "render-box" }, h("div", { class: "row" }, renderBtn, qualitySel), renderInfo, progress, finalsBox),
    ),
  );
  room.append(claudeCol, centre, notesCol);
  page.appendChild(room);

  const ro = new ResizeObserver(() => {
    room.classList.toggle("narrow", room.clientWidth < 1150);
    room.classList.toggle("tiny", room.clientWidth < 720);
    switchBtn.style.display = room.classList.contains("narrow") ? "" : "none";
    layout();
  });
  ro.observe(room);
  ro.observe(stage);

  function toggleClaude(force) {
    showClaude = force ?? !showClaude;
    room.classList.toggle("show-claude", showClaude);
    switchBtn.textContent = showClaude ? "Notes" : "Claude";
  }

  // ---------- toolbar ----------
  function drawToolbar() {
    clear(toolbar);
    for (const t of TOOLS) {
      toolbar.appendChild(
        h(
          "button",
          { class: "tool", "aria-pressed": String(tool === t.id), title: `${t.label} (${t.key.toUpperCase()})`, onclick: () => setTool(t.id) },
          svg(ICONS[t.icon]),
          h("span", null, t.label),
          h("kbd", null, t.key.toUpperCase()),
        ),
      );
    }
    toolbar.appendChild(h("span", { class: "tool-sep" }));
    toolbar.appendChild(h("button", { class: "tool", title: "Undo (Ctrl+Z)", onclick: () => undo(), disabled: !undoStack.length }, svg(ICONS.undo), h("span", null, "Undo")));
    toolbar.appendChild(h("button", { class: "tool", title: "Redo (Ctrl+Y)", onclick: () => redo(), disabled: !redoStack.length }, svg(ICONS.redo), h("span", null, "Redo")));
    toolbar.appendChild(h("span", { class: "tool-sep" }));
    toolbar.appendChild(h("button", { class: "tool", title: "Note on the whole frame (#)", onclick: () => tagFrame() }, svg(ICONS.tag), h("span", null, "Tag whole frame"), h("kbd", null, "#")));
  }
  function setTool(t) {
    tool = t;
    frame.className = `frame ${t === "select" ? "tool-select" : "tool-draw"}`;
    if (t !== "select") selected = null;
    dirty = true;
    drawToolbar();
  }

  // ---------- chips / hooks ----------
  function drawTitleChips() {
    clear(titleChips);
    titleChips.append(
      statusChip(project.status),
      chip(project.route === "external" ? "external route" : "live route"),
      chip(`round ${project.round || 1}`),
      chip(`${W}x${H} ${view.aspect}`),
      chip(`${fps} fps`),
    );
  }
  function drawHookTabs() {
    clear(hookTabs);
    if (view.hooks.length < 2) {
      hookTabs.hidden = true;
      return;
    }
    hookTabs.hidden = false;
    for (const hk of view.hooks) {
      const n = notes.filter((x) => (x.hook || "A") === hk.id).length;
      hookTabs.appendChild(
        h(
          "button",
          { class: "tab", role: "tab", "aria-selected": String(hk.id === hookId), onclick: () => switchHook(hk.id) },
          `Hook ${hk.id} ${hk.label || ""}`.trim(),
          n ? h("span", { class: "muted" }, ` ${n}`) : null,
        ),
      );
    }
  }
  function currentHook() {
    return view.hooks.find((x) => x.id === hookId) || view.hooks[0];
  }
  async function switchHook(hid) {
    if (hid === hookId) return;
    cancelPending();
    hookId = hid;
    activeNoteId = null;
    selected = null;
    drawHookTabs();
    drawNotes();
    await mountPlayer();
  }

  // ---------- player ----------
  const P = {
    t: () => (el ? Number(el.currentTime) || 0 : 0),
    dur: () => {
      const d = el ? Number(el.duration) : NaN;
      return Number.isFinite(d) && d > 0 ? d : duration || 0;
    },
    paused: () => (el ? el.paused !== false : true),
    play: () => {
      if (!el) return;
      try {
        const r = el.play();
        if (r && r.catch) r.catch(() => {});
      } catch {}
    },
    pause: () => {
      if (!el) return;
      try {
        el.pause();
      } catch {}
    },
    seek: (t) => {
      if (!el) return;
      const d = P.dur();
      t = clamp(t, 0, d > 0 ? d : t);
      if (kind === "video") el.currentTime = t;
      else if (typeof el.seek === "function") el.seek(t);
      else el.currentTime = t;
      dirty = true;
    },
  };
  const curFrame = () => Math.round(P.t() * fps);
  function seekFrame(f) {
    const last = Math.max(0, Math.floor(P.dur() * fps) - 1);
    f = clamp(Math.round(f), 0, last || Math.round(f));
    P.seek(kind === "video" ? (f + 0.25) / fps : f / fps);
  }
  function stepFrames(n) {
    P.pause();
    seekFrame(curFrame() + n);
  }
  function togglePlay() {
    if (!el) return;
    if (P.paused()) {
      if (P.dur() && P.t() >= P.dur() - 0.5 / fps) P.seek(0);
      activeNoteId = null;
      P.play();
    } else P.pause();
    dirty = true;
  }
  function replay() {
    activeNoteId = null;
    P.seek(0);
    P.play();
  }

  async function mountPlayer({ keepTime = false } = {}) {
    const t0 = keepTime && el ? P.t() : 0;
    const wasPlaying = keepTime && el ? !P.paused() : false;
    if (el) {
      try {
        el.pause();
      } catch {}
      el.remove();
      el = null;
    }
    playerReady = false;
    const pv = currentHook().preview;
    stageMsg.hidden = false;
    stageMsg.textContent = kind === "hyperframes" ? "Starting the live preview" : "Loading the draft";
    try {
      if (kind === "hyperframes") {
        await loadPlayerScript();
        await api("POST", `/api/projects/${encodeURIComponent(id)}/preview?hook=${encodeURIComponent(hookId)}`);
        if (!alive) return;
        el = document.createElement("hyperframes-player");
        el.setAttribute("disable-click-to-play", "");
        el.setAttribute("src", `${pv.src}?v=${Date.now()}`);
        el.addEventListener("ready", () => {
          playerReady = true;
          stageMsg.hidden = true;
          const d = Number(el.duration);
          if (Number.isFinite(d) && d > 0) duration = d;
          if (t0) P.seek(t0);
          if (wasPlaying) P.play();
          dirty = true;
        });
        el.addEventListener("durationchange", (e) => {
          const d = Number(e.detail?.duration ?? el.duration);
          if (Number.isFinite(d) && d > 0) duration = d;
          drawMarkers();
        });
        el.addEventListener("error", (e) => {
          stageMsg.hidden = false;
          stageMsg.textContent = `The preview reported an error: ${e.detail?.message || "see the console"}`;
        });
      } else {
        el = document.createElement("video");
        el.preload = "auto";
        el.playsInline = true;
        el.src = pv.src;
        el.addEventListener("loadedmetadata", () => {
          duration = el.duration || duration;
          if (t0) P.seek(t0);
          drawMarkers();
        });
        el.addEventListener("loadeddata", () => {
          playerReady = true;
          stageMsg.hidden = true;
          if (wasPlaying) P.play();
          dirty = true;
        });
        el.addEventListener("seeked", () => (dirty = true));
        el.addEventListener("error", () => {
          stageMsg.hidden = false;
          stageMsg.textContent = `The draft could not be loaded (${pv.file || pv.src}).`;
        });
      }
      el.addEventListener("pause", () => (dirty = true));
      el.addEventListener("play", () => (dirty = true));
      frame.insertBefore(el, canvas);
    } catch (e) {
      stageMsg.hidden = false;
      stageMsg.textContent = e.message;
    }
    layout();
  }

  // ---------- layout + overlay ----------
  let fw = 0;
  let fh = 0;
  function layout() {
    const sw = stage.clientWidth;
    const sh = stage.clientHeight;
    if (!sw || !sh) return;
    const aspect = W / H;
    const padPx = 14;
    fw = Math.max(40, Math.min(sw - padPx * 2, (sh - padPx * 2) * aspect));
    fh = fw / aspect;
    Object.assign(frame.style, { width: `${fw}px`, height: `${fh}px`, left: `${(sw - fw) / 2}px`, top: `${(sh - fh) / 2}px` });
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(fw * dpr);
    canvas.height = Math.round(fh * dpr);
    if (composerEl.isConnected) positionComposer();
    dirty = true;
  }

  const hookNotes = () => notes.filter((n) => (n.hook || "A") === hookId);
  function visibleNotes() {
    const f = curFrame();
    const paused = P.paused();
    return hookNotes().filter((n) => (n.id === activeNoteId && Math.abs(n.frame - f) <= 1) || (paused && n.frame === f && !pending));
  }

  function drawOverlay() {
    const c = canvas.getContext("2d");
    const cw = canvas.width;
    const ch = canvas.height;
    c.clearRect(0, 0, cw, ch);
    const lw = Math.max(2 * (window.devicePixelRatio || 1), Math.min(cw, ch) * 0.006);
    for (const n of visibleNotes()) {
      n.shapes.forEach((s, i) => {
        drawShape(c, s, cw, ch, lw, s.color);
        if (selected && selected.owner === n.id && selected.index === i) drawSel(c, s, cw, ch);
      });
      if (n.tag || !n.shapes.length) {
        c.save();
        c.strokeStyle = STATUS[n.status] || ACCENT;
        c.lineWidth = lw * 1.4;
        c.strokeRect(lw, lw, cw - lw * 2, ch - lw * 2);
        c.restore();
      }
    }
    if (pending) {
      pending.shapes.forEach((s, i) => {
        drawShape(c, s, cw, ch, lw, s.color);
        if (selected && selected.owner === "pending" && selected.index === i) drawSel(c, s, cw, ch);
      });
      if (pending.tag && !pending.shapes.length) {
        c.save();
        c.strokeStyle = ACCENT;
        c.setLineDash([lw * 3, lw * 2]);
        c.lineWidth = lw * 1.4;
        c.strokeRect(lw, lw, cw - lw * 2, ch - lw * 2);
        c.restore();
      }
    }
    if (drawing) drawShape(c, drawing, cw, ch, lw, drawing.color);
  }
  function drawSel(c, s, cw, ch) {
    const b = bbox(s);
    c.save();
    c.setLineDash([6, 4]);
    c.lineWidth = 1.5 * (window.devicePixelRatio || 1);
    c.strokeStyle = "#ffffff";
    c.shadowColor = "rgba(0,0,0,0.6)";
    c.shadowBlur = 3;
    const m = 8;
    c.strokeRect(b.x0 * cw - m, b.y0 * ch - m, (b.x1 - b.x0) * cw + m * 2, (b.y1 - b.y0) * ch + m * 2);
    c.restore();
  }

  // ---------- pointer drawing ----------
  const norm = (e) => {
    const r = canvas.getBoundingClientRect();
    return [clamp((e.clientX - r.left) / r.width, 0, 1), clamp((e.clientY - r.top) / r.height, 0, 1)];
  };
  function hitTest(pt) {
    const r = canvas.getBoundingClientRect();
    const px = pt[0] * r.width;
    const py = pt[1] * r.height;
    let best = null;
    const tryShape = (owner, s, i) => {
      const d = shapeDist(s, px, py, r.width, r.height);
      if (d <= 10 && (!best || d < best.d)) best = { owner, index: i, d };
    };
    if (pending) pending.shapes.forEach((s, i) => tryShape("pending", s, i));
    for (const n of visibleNotes()) if (n.status === "draft") n.shapes.forEach((s, i) => tryShape(n.id, s, i));
    return best;
  }
  function grabFrame() {
    if (kind !== "video" || !el || el.readyState < 2) return null;
    try {
      const c = document.createElement("canvas");
      c.width = W;
      c.height = H;
      c.getContext("2d").drawImage(el, 0, 0, W, H);
      return c;
    } catch {
      return null;
    }
  }
  function startPending(tag = false) {
    if (pending) return;
    P.pause();
    const t = P.t();
    pending = { t, frame: Math.round(t * fps), tag, shapes: [], frameCanvas: grabFrame() };
  }

  canvas.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || !el) return;
    const pt = norm(e);
    if (tool === "select") {
      const hit = hitTest(pt);
      selected = hit ? { owner: hit.owner, index: hit.index } : null;
      if (!hit && !pending) togglePlay();
      dirty = true;
      return;
    }
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    startPending(false);
    drawing = { type: tool, points: tool === "pen" ? [pt] : [pt, pt], color: ACCENT };
    dirty = true;
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!drawing) return;
    const pt = norm(e);
    if (drawing.type === "pen") {
      const last = drawing.points[drawing.points.length - 1];
      if (Math.hypot((pt[0] - last[0]) * fw, (pt[1] - last[1]) * fh) >= 2) drawing.points.push(pt);
    } else drawing.points[1] = pt;
    dirty = true;
  });
  const finishDraw = () => {
    if (!drawing) return;
    const s = drawing;
    drawing = null;
    if (s.type !== "pen") {
      const [a, b] = s.points;
      const small = Math.abs(b[0] - a[0]) * fw < 6 && Math.abs(b[1] - a[1]) * fh < 6;
      if (small) {
        if (s.type === "arrow") {
          dirty = true;
          if (!pending.shapes.length && !pending.tag) cancelPending();
          return;
        }
        // A click with circle or box makes a standard size shape around the point.
        const rx = 0.07;
        const ry = (0.07 * fw) / fh;
        s.points = [
          [clamp(a[0] - rx, 0, 1), clamp(a[1] - ry, 0, 1)],
          [clamp(a[0] + rx, 0, 1), clamp(a[1] + ry, 0, 1)],
        ];
      }
    }
    s.points = s.points.map(([x, y]) => [Math.round(x * 10000) / 10000, Math.round(y * 10000) / 10000]);
    pending.shapes.push(s);
    pushUndo({ type: "pendingShape", shape: s });
    openComposer();
    dirty = true;
  };
  canvas.addEventListener("pointerup", finishDraw);
  canvas.addEventListener("pointercancel", finishDraw);

  // ---------- composer ----------
  const composerInput = h("textarea", { placeholder: "What should change here?", "aria-label": "Note text" });
  const composerEl = h(
    "div",
    { class: "composer", role: "dialog", "aria-label": "New note" },
    composerInput,
    h(
      "div",
      { class: "hint" },
      h("span", null, h("span", { class: "kbd" }, "Enter"), " adds, ", h("span", { class: "kbd" }, "Esc"), " cancels"),
      h("span", { class: "row", style: { gap: "4px" } }, h("button", { class: "btn sm ghost", onclick: () => cancelPending() }, "Cancel"), h("button", { class: "btn sm primary", onclick: () => commitPending() }, "Add note")),
    ),
  );
  composerInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      commitPending();
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      cancelPending();
    } else if ((e.ctrlKey || e.metaKey) && (e.key === "z" || e.key === "Z") && !composerInput.value) {
      e.preventDefault();
      undo();
    }
  });
  function openComposer() {
    if (!composerEl.isConnected) frame.appendChild(composerEl);
    positionComposer();
    setTimeout(() => composerInput.focus(), 0);
  }
  function positionComposer() {
    if (!pending) return;
    const cwid = Math.min(260, Math.max(180, fw - 16));
    composerEl.style.width = `${cwid}px`;
    let x;
    let y;
    const last = pending.shapes[pending.shapes.length - 1];
    if (last) {
      const b = bbox(last);
      x = b.x1 * fw + 10;
      y = b.y0 * fh;
      if (x + cwid > fw - 8) x = b.x0 * fw - cwid - 10;
      if (x < 8) {
        x = clamp(b.x0 * fw, 8, fw - cwid - 8);
        y = b.y1 * fh + 10;
      }
    } else {
      x = (fw - cwid) / 2;
      y = fh * 0.4;
    }
    const chh = composerEl.offsetHeight || 110;
    composerEl.style.left = `${clamp(x, 8, Math.max(8, fw - cwid - 8))}px`;
    composerEl.style.top = `${clamp(y, 8, Math.max(8, fh - chh - 8))}px`;
  }
  function closeComposer() {
    composerInput.value = "";
    composerEl.remove();
  }
  function cancelPending() {
    pending = null;
    drawing = null;
    if (selected?.owner === "pending") selected = null;
    undoStack = undoStack.filter((a) => a.type !== "pendingShape");
    redoStack = redoStack.filter((a) => a.type !== "pendingShape");
    closeComposer();
    drawToolbar();
    dirty = true;
  }
  function tagFrame() {
    if (!el) return;
    if (pending) return composerInput.focus();
    startPending(true);
    openComposer();
    dirty = true;
  }
  async function commitPending() {
    if (!pending) return;
    const text = composerInput.value.trim();
    if (!text) {
      composerInput.focus();
      composerInput.placeholder = "Type the note first";
      return;
    }
    const pd = pending;
    const note = {
      id: newNoteId(),
      round: project.round || 1,
      hook: hookId,
      status: "draft",
      t: Math.round(pd.t * 1000) / 1000,
      frame: pd.frame,
      tag: pd.shapes.length === 0,
      shapes: pd.shapes.map((s) => ({ type: s.type, points: s.points, color: s.color })),
      text,
      created: isoLocal(),
      submittedAt: null,
      updatedAt: null,
      approvedAt: null,
      reply: null,
      snapshot: null,
    };
    pending = null;
    if (selected?.owner === "pending") selected = null;
    undoStack = undoStack.filter((a) => a.type !== "pendingShape");
    redoStack = [];
    closeComposer();
    const ok = await putDraft(note);
    if (!ok) return;
    pushUndo({ type: "add", note });
    activeNoteId = note.id;
    drawNotes();
    snapNote(note, pd.frameCanvas);
  }

  // ---------- snaps ----------
  function snapNote(note, frameCanvas) {
    try {
      const lw = Math.max(3, Math.round(Math.min(W, H) * 0.006));
      const o = document.createElement("canvas");
      o.width = W;
      o.height = H;
      const oc = o.getContext("2d");
      for (const s of note.shapes) drawShape(oc, s, W, H, lw, s.color);
      const body = { overlay: o.toDataURL("image/png") };
      if (frameCanvas) {
        const c = document.createElement("canvas");
        c.width = W;
        c.height = H;
        const cc = c.getContext("2d");
        cc.drawImage(frameCanvas, 0, 0);
        cc.drawImage(o, 0, 0);
        if (note.tag) {
          cc.strokeStyle = ACCENT;
          cc.lineWidth = lw * 1.5;
          cc.strokeRect(lw, lw, W - lw * 2, H - lw * 2);
        }
        body.composite = c.toDataURL("image/png");
      }
      api("POST", `/api/projects/${encodeURIComponent(id)}/snap/${encodeURIComponent(note.id)}`, body)
        .then(() => pollNotes())
        .catch((e) => toast(`Snapshot not saved: ${e.message}`, "error"));
    } catch (e) {
      toast(`Snapshot not saved: ${e.message}`, "error");
    }
  }

  // ---------- notes API ----------
  function setNotes(list) {
    notes = Array.isArray(list) ? list : [];
    notesJson = JSON.stringify(notes);
    drawNotes();
    drawMarkers();
    drawHookTabs();
    drawButtons();
    dirty = true;
  }
  async function putDraft(note) {
    try {
      const r = await api("PUT", `/api/projects/${encodeURIComponent(id)}/notes`, { notes: [note] });
      if (r.skipped && !r.saved) toast("That note is no longer a draft, so it was not changed", "error");
      setNotes(r.notes);
      return !!r.saved;
    } catch (e) {
      toast(e.message, "error");
      return false;
    }
  }
  async function removeDraft(noteId) {
    try {
      const r = await api("PUT", `/api/projects/${encodeURIComponent(id)}/notes`, { notes: [], deleted: [noteId] });
      setNotes(r.notes);
      return r.removed > 0;
    } catch (e) {
      toast(e.message, "error");
      return false;
    }
  }
  async function pollNotes() {
    try {
      const r = await get(`/api/projects/${encodeURIComponent(id)}/notes`);
      const j = JSON.stringify(r.notes || []);
      if (j !== notesJson && !editingId) setNotes(r.notes);
    } catch {}
  }
  const findNote = (nid) => notes.find((n) => n.id === nid);
  const clone = (o) => JSON.parse(JSON.stringify(o));

  // ---------- undo / redo ----------
  function pushUndo(a) {
    undoStack.push(a);
    if (undoStack.length > 100) undoStack.shift();
    if (a.type !== "pendingShape") redoStack = [];
    drawToolbar();
  }
  async function applyAction(a, inverse) {
    if (a.type === "pendingShape") {
      if (inverse) {
        if (!pending) return false;
        const i = pending.shapes.indexOf(a.shape);
        if (i >= 0) pending.shapes.splice(i, 1);
        if (!pending.shapes.length && !pending.tag) {
          pending = null;
          closeComposer();
        } else positionComposer();
      } else {
        if (!pending) startPending(false);
        pending.shapes.push(a.shape);
        openComposer();
      }
      dirty = true;
      return true;
    }
    const doAdd = (n) => putDraft({ ...clone(n), status: "draft" });
    const cur = findNote(a.note?.id || a.before?.id);
    if (cur && cur.status !== "draft") {
      toast("Claude already has that note, so it cannot be undone here", "error");
      return false;
    }
    if (a.type === "add") return inverse ? removeDraft(a.note.id) : doAdd(a.note);
    if (a.type === "delete") return inverse ? doAdd(a.note) : removeDraft(a.note.id);
    if (a.type === "edit") {
      const n = inverse ? a.before : a.after;
      const ok = await doAdd(n);
      if (ok) snapNote(n, null);
      return ok;
    }
    return false;
  }
  async function undo() {
    const a = undoStack.pop();
    if (!a) return;
    const ok = await applyAction(a, true);
    if (ok) redoStack.push(a);
    drawToolbar();
  }
  async function redo() {
    const a = redoStack.pop();
    if (!a) return;
    const ok = await applyAction(a, false);
    if (ok) undoStack.push(a);
    drawToolbar();
  }
  async function deleteSelected() {
    if (!selected) return;
    if (selected.owner === "pending") {
      if (!pending) return (selected = null);
      const s = pending.shapes[selected.index];
      pending.shapes.splice(selected.index, 1);
      undoStack = undoStack.filter((a) => a.shape !== s);
      selected = null;
      if (!pending.shapes.length && !pending.tag) cancelPending();
      else positionComposer();
      dirty = true;
      drawToolbar();
      return;
    }
    const n = findNote(selected.owner);
    if (!n || n.status !== "draft") return;
    const before = clone(n);
    const after = clone(n);
    after.shapes.splice(selected.index, 1);
    selected = null;
    if (!after.shapes.length) {
      if (await removeDraft(n.id)) pushUndo({ type: "delete", note: before });
    } else {
      after.tag = false;
      if (await putDraft(after)) {
        pushUndo({ type: "edit", before, after });
        snapNote(after, null);
      }
    }
  }

  // ---------- notes panel ----------
  function drawNotes() {
    const list = hookNotes().sort((a, b) => a.t - b.t || String(a.created).localeCompare(String(b.created)));
    notesTitle.textContent = `Notes ${list.length}`;
    clear(notesList);
    if (!list.length) {
      notesList.appendChild(
        h(
          "div",
          { class: "empty", style: { padding: "18px" } },
          h("h3", null, "No notes yet"),
          h("p", { style: { margin: 0 } }, "Pause where something should change, draw on the frame (C, B, A or P) or press # for the whole frame, then type the note and press Enter."),
        ),
      );
      return;
    }
    for (const n of list) notesList.appendChild(noteCard(n));
  }
  function noteCard(n) {
    const colour = STATUS[n.status] || "#999";
    const card = h("div", {
      class: `note-card ${n.id === activeNoteId ? "active" : ""}`,
      style: { borderColor: colour },
      tabindex: "0",
      role: "button",
      "aria-label": `Note at ${timecode(n.t, fps)}, ${LABEL[n.status] || n.status}`,
      onclick: (e) => {
        if (e.target.closest("button, textarea")) return;
        goToNote(n);
      },
      onkeydown: (e) => {
        if ((e.key === "Enter" || e.key === " ") && e.target === card) {
          e.preventDefault();
          goToNote(n);
        }
      },
    });
    card.appendChild(
      h(
        "div",
        { class: "top" },
        h("span", { class: "tc" }, timecode(n.t, fps)),
        h("span", { class: "muted small mono" }, `f${n.frame}`),
        n.tag ? h("span", { class: "chip" }, "whole frame") : null,
        h("span", { class: "st", style: { color: colour } }, LABEL[n.status] || n.status),
      ),
    );
    if (editingId === n.id) {
      const ta = h("textarea", { "aria-label": "Edit note" });
      ta.value = n.text;
      const save = async () => {
        const text = ta.value.trim();
        if (!text) return ta.focus();
        const before = clone(n);
        const after = { ...clone(n), text };
        editingId = null;
        if (await putDraft(after)) pushUndo({ type: "edit", before, after });
        drawNotes();
      };
      ta.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          save();
        } else if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          editingId = null;
          drawNotes();
        }
      });
      card.append(ta, h("div", { class: "acts" }, h("button", { class: "btn sm ghost", onclick: () => ((editingId = null), drawNotes()) }, "Cancel"), h("button", { class: "btn sm primary", onclick: save }, "Save")));
      setTimeout(() => ta.focus(), 0);
      return card;
    }
    card.appendChild(h("div", { class: "text" }, n.text || h("span", { class: "muted" }, "(no text)")));
    if (n.reply) card.appendChild(h("div", { class: "reply" }, h("b", null, "Claude: "), n.reply));
    const acts = h("div", { class: "acts" });
    if (n.status === "draft") {
      acts.append(
        h("button", { class: "btn sm ghost", onclick: () => ((editingId = n.id), drawNotes()) }, "Edit"),
        h(
          "button",
          {
            class: "btn sm ghost",
            onclick: async () => {
              const before = clone(n);
              if (await removeDraft(n.id)) pushUndo({ type: "delete", note: before });
            },
          },
          "Delete",
        ),
      );
    }
    if (n.status === "updated") {
      acts.append(
        h(
          "button",
          {
            class: "btn sm",
            title: "Approve this change",
            onclick: async () => {
              try {
                await api("POST", `/api/projects/${encodeURIComponent(id)}/notes/${encodeURIComponent(n.id)}/approve`);
                await pollNotes();
              } catch (e) {
                toast(e.message, "error");
              }
            },
          },
          svg(ICONS.tick),
          "Approve",
        ),
      );
    }
    if (acts.childNodes.length) card.appendChild(acts);
    return card;
  }
  function goToNote(n) {
    cancelPending();
    activeNoteId = n.id;
    selected = null;
    P.pause();
    seekFrame(n.frame);
    drawNotes();
    drawMarkers();
    dirty = true;
  }

  // ---------- scrubber ----------
  function drawMarkers() {
    clear(markersBox);
    const d = P.dur();
    if (!d) return;
    for (const n of hookNotes()) {
      markersBox.appendChild(
        h("button", {
          class: `marker ${n.id === activeNoteId ? "active" : ""}`,
          style: { left: `${clamp(n.t / d, 0, 1) * 100}%`, background: STATUS[n.status] || "#999" },
          title: `${timecode(n.t, fps)} ${n.text}`,
          "aria-label": `Note at ${timecode(n.t, fps)}`,
          onpointerdown: (e) => e.stopPropagation(),
          onclick: (e) => {
            e.stopPropagation();
            goToNote(n);
          },
        }),
      );
    }
  }
  let scrubbing = false;
  const scrubTo = (e) => {
    const r = scrub.getBoundingClientRect();
    const f = clamp((e.clientX - r.left) / r.width, 0, 1);
    const d = P.dur();
    if (d) seekFrame(Math.round(f * d * fps));
  };
  scrub.addEventListener("pointerdown", (e) => {
    if (!el) return;
    scrubbing = true;
    activeNoteId = null;
    P.pause();
    scrub.setPointerCapture(e.pointerId);
    scrubTo(e);
  });
  scrub.addEventListener("pointermove", (e) => scrubbing && scrubTo(e));
  scrub.addEventListener("pointerup", () => (scrubbing = false));
  scrub.addEventListener("pointercancel", () => (scrubbing = false));
  scrub.addEventListener("keydown", (e) => {
    if (e.key === "Home") {
      e.preventDefault();
      seekFrame(0);
    } else if (e.key === "End") {
      e.preventDefault();
      seekFrame(P.dur() * fps);
    }
  });
  playBtn.addEventListener("click", () => togglePlay());

  // ---------- footer buttons ----------
  function drawButtons() {
    const drafts = notes.filter((n) => n.status === "draft").length;
    const open = notes.filter((n) => n.status === "draft" || n.status === "submitted").length;
    submitBtn.disabled = !drafts;
    submitBtn.textContent = drafts ? `Submit all ${drafts}` : "Submit all";
    const approvedState = ["approved", "rendering", "final"].includes(project.status);
    approveBtn.disabled = !!open || approvedState;
    approveBtn.title = open ? "Approve becomes available when no note is draft or submitted" : approvedState ? "This edit is approved" : "Approve the edit";
    clear(approveBtn);
    approveBtn.append(svg(ICONS.tick), approvedState ? "Approved" : "Approve");
    // render
    const running = !!renderState.running;
    if (!isLive) {
      renderBtn.disabled = true;
      qualitySel.disabled = true;
      renderInfo.textContent = "External route: export the final from your editor";
    } else {
      const can = ["approved", "final"].includes(project.status) || (project.status === "rendering" && !running);
      renderBtn.disabled = !can || running;
      qualitySel.disabled = running;
      renderInfo.textContent = running
        ? `Rendering ${renderState.quality}: ${renderState.pct || 0}% ${renderState.phase ? `(${String(renderState.phase).replace(/_/g, " ")})` : ""}`
        : renderState.error
          ? renderState.error
          : can
            ? "One final render of the approved edit."
            : "Approve the edit first, then render once.";
      renderInfo.classList.toggle("err", !running && !!renderState.error);
    }
    progress.hidden = !running;
    progress.firstChild.style.width = `${renderState.pct || 0}%`;
    clear(finalsBox);
    for (const f of project.finals || []) {
      finalsBox.appendChild(
        h(
          "div",
          null,
          h("a", { href: `/media/${encodeURIComponent(id)}/${String(f.file).split("/").map(encodeURIComponent).join("/")}`, target: "_blank", rel: "noopener" }, f.file),
          h("span", { class: "muted" }, ` ${f.quality || ""} · ${f.duration != null ? `${f.duration} s` : ""} · ${f.bytes ? fmtBytes(f.bytes) : ""} · ${fmtDate(f.at)}`),
        ),
      );
    }
    drawTitleChips();
  }
  async function submitAll() {
    try {
      const r = await api("POST", `/api/projects/${encodeURIComponent(id)}/submit`);
      toast(`Submitted ${r.count} note${r.count === 1 ? "" : "s"} (round ${r.round})`, "ok");
      undoStack = undoStack.filter((a) => a.type === "pendingShape");
      redoStack = [];
      drawToolbar();
      await Promise.all([pollNotes(), pollMessages(), refreshProject()]);
      ctx?.refreshState?.();
    } catch (e) {
      toast(e.message, "error");
    }
  }
  async function approveAll() {
    try {
      const r = await api("POST", `/api/projects/${encodeURIComponent(id)}/approve`);
      toast(`Edit approved${r.approved ? ` (${r.approved} change${r.approved === 1 ? "" : "s"})` : ""}`, "ok");
      await Promise.all([pollNotes(), pollMessages(), refreshProject()]);
      ctx?.refreshState?.();
    } catch (e) {
      toast(e.message, "error");
    }
  }
  async function startRender() {
    try {
      renderState = await api("POST", `/api/projects/${encodeURIComponent(id)}/render`, { quality: qualitySel.value, hook: hookId });
      drawButtons();
      watchRender();
    } catch (e) {
      toast(e.message, "error");
    }
  }
  function watchRender() {
    if (renderPoll) return;
    renderPoll = setInterval(async () => {
      try {
        renderState = await get(`/api/projects/${encodeURIComponent(id)}/render-status`);
      } catch {
        return;
      }
      drawButtons();
      if (!renderState.running) {
        clearInterval(renderPoll);
        renderPoll = null;
        await refreshProject();
        pollMessages();
        if (renderState.ok) toast(`Final render ready: ${renderState.output}`, "ok");
        else if (renderState.error) toast(renderState.error, "error");
        ctx?.refreshState?.();
      }
    }, 1000);
  }
  async function refreshProject() {
    try {
      const v = await get(`/api/projects/${encodeURIComponent(id)}`);
      const oldSrc = currentHook().preview.src;
      view = v;
      project = v.project;
      if (!renderPoll) renderState = v.render || renderState;
      if (!view.hooks.find((x) => x.id === hookId)) hookId = view.hooks[0].id;
      drawHookTabs();
      drawButtons();
      if (kind === "video" && currentHook().preview.src !== oldSrc) {
        toast("A new draft is ready", "ok");
        mountPlayer({ keepTime: true });
      }
      if (renderState.running) watchRender();
    } catch {}
  }

  // ---------- messages ----------
  function drawMessages() {
    const nearBottom = messagesBox.scrollHeight - messagesBox.scrollTop - messagesBox.clientHeight < 40;
    clear(messagesBox);
    if (!messages.length) messagesBox.appendChild(h("p", { class: "muted small" }, "Claude writes here when the edit is ready and after each round."));
    for (const m of messages) {
      const you = m.from === "you";
      messagesBox.appendChild(h("div", { class: `msg ${you ? "you" : ""}`, title: fmtDate(m.at) }, h("span", { class: "who" }, you ? "You" : m.from === "claude" ? "Claude" : String(m.from || "")), m.text));
    }
    if (nearBottom || messagesBox.dataset.first !== "1") {
      messagesBox.scrollTop = messagesBox.scrollHeight;
      messagesBox.dataset.first = "1";
    }
  }
  async function pollMessages() {
    try {
      const r = await get(`/api/projects/${encodeURIComponent(id)}/messages`);
      const j = JSON.stringify(r.messages || []);
      if (j !== msgsJson) {
        const hadSome = msgsJson !== "";
        const prevLen = messages.length;
        msgsJson = j;
        messages = r.messages || [];
        drawMessages();
        if (hadSome && messages.length > prevLen && messages[messages.length - 1].from === "claude" && room.classList.contains("narrow") && !showClaude) {
          switchBtn.textContent = "Claude (new)";
        }
      }
    } catch {}
  }
  async function sendMessage() {
    const text = msgInput.value.trim();
    if (!text) return;
    msgSend.disabled = true;
    try {
      await api("POST", `/api/projects/${encodeURIComponent(id)}/messages`, { text });
      msgInput.value = "";
      await pollMessages();
      ctx?.refreshState?.();
    } catch (e) {
      toast(e.message, "error");
    } finally {
      msgSend.disabled = false;
    }
  }
  msgInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  // ---------- keyboard ----------
  function onKey(e) {
    if (document.querySelector(".modal-back")) return;
    if (isTyping(e.target)) return;
    const k = e.key;
    const ctrl = e.ctrlKey || e.metaKey;
    if (ctrl && (k === "z" || k === "Z") && !e.shiftKey) {
      e.preventDefault();
      return undo();
    }
    if (ctrl && (k === "y" || k === "Y" || ((k === "z" || k === "Z") && e.shiftKey))) {
      e.preventDefault();
      return redo();
    }
    if (ctrl || e.altKey) return;
    if (k === " ") {
      e.preventDefault();
      return togglePlay();
    }
    if (k === "ArrowLeft" || k === "ArrowRight") {
      e.preventDefault();
      const dir = k === "ArrowLeft" ? -1 : 1;
      P.pause();
      return e.shiftKey ? seekFrame(curFrame() + dir * fps) : stepFrames(dir);
    }
    if (k === "#" || (e.shiftKey && e.code === "Digit3")) {
      e.preventDefault();
      return tagFrame();
    }
    if (k === "Delete" || k === "Backspace") {
      if (selected) {
        e.preventDefault();
        return deleteSelected();
      }
      return;
    }
    if (k === "Escape") {
      if (pending) return cancelPending();
      if (selected || activeNoteId) {
        selected = null;
        activeNoteId = null;
        drawNotes();
        dirty = true;
      }
      return;
    }
    const t = TOOLS.find((x) => x.key === String(k).toLowerCase());
    if (t && !e.shiftKey) {
      e.preventDefault();
      setTool(t.id);
    }
  }
  const onKeyUp = (e) => {
    if (e.key === " " && !isTyping(e.target) && !document.querySelector(".modal-back")) e.preventDefault();
  };
  document.addEventListener("keydown", onKey);
  document.addEventListener("keyup", onKeyUp);

  // ---------- live loop ----------
  function tick() {
    if (!alive) return;
    const t = P.t();
    const d = P.dur();
    if (t !== lastT || dirty) {
      lastT = t;
      const f = d ? clamp(t / d, 0, 1) : 0;
      scrubFill.style.width = `${f * 100}%`;
      scrubHead.style.left = `${f * 100}%`;
      scrub.setAttribute("aria-valuemax", String(Math.round(d * 100) / 100));
      scrub.setAttribute("aria-valuenow", String(Math.round(t * 100) / 100));
      scrub.setAttribute("aria-valuetext", timecode(t, fps));
      tcEl.textContent = timecode(t, fps);
      durEl.textContent = `/ ${timecode(d, fps)}`;
      frameEl.textContent = `frame ${Math.round(t * fps)}`;
      const paused = P.paused();
      if (playBtn.dataset.state !== (paused ? "p" : "r")) {
        playBtn.dataset.state = paused ? "p" : "r";
        clear(playBtn).appendChild(svg(paused ? ICONS.play : ICONS.pause));
        playBtn.setAttribute("aria-label", paused ? "Play" : "Pause");
      }
      if (markersBox.childNodes.length === 0 && d && hookNotes().length) drawMarkers();
      drawOverlay();
      dirty = false;
    }
    requestAnimationFrame(tick);
  }

  // ---------- hot reload ----------
  let reloadTimer = null;
  const offEvents = onServerEvent((ev) => {
    if (ev.type === "reload" && ev.project === id && (ev.hook || "A") === hookId && kind === "hyperframes") {
      clearTimeout(reloadTimer);
      reloadTimer = setTimeout(() => {
        if (pending) return; // do not lose a note being written; the next change reloads
        const t = P.t();
        const playing = !P.paused();
        if (!el) return;
        playerReady = false;
        const once = () => {
          el.removeEventListener("ready", once);
          P.seek(t);
          if (playing) P.play();
          toast("Preview updated", "ok");
        };
        el.addEventListener("ready", once);
        el.setAttribute("src", `${currentHook().preview.src}?v=${Date.now()}`);
      }, 250);
    }
    if (ev.type === "render" && ev.project === id) refreshProject();
  });

  // ---------- start ----------
  drawToolbar();
  drawTitleChips();
  drawHookTabs();
  drawButtons();
  await Promise.all([pollNotes(), pollMessages()]);
  if (!notesJson) setNotes([]);
  mountPlayer();
  requestAnimationFrame(tick);
  timers.push(setInterval(() => (pollNotes(), pollMessages()), 2000));
  timers.push(setInterval(() => refreshProject(), 4000));
  if (renderState.running) watchRender();

  return () => {
    alive = false;
    timers.forEach(clearInterval);
    if (renderPoll) clearInterval(renderPoll);
    clearTimeout(reloadTimer);
    offEvents();
    ro.disconnect();
    document.removeEventListener("keydown", onKey);
    document.removeEventListener("keyup", onKeyUp);
    if (el) {
      try {
        el.pause();
      } catch {}
      el.remove();
    }
  };
}
