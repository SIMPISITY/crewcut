// CrewCut Studio shell: sidebar, hash routing and the simpler pages.
import {
  api,
  get,
  h,
  clear,
  svg,
  ICONS,
  toast,
  openModal,
  confirmDialog,
  fmtBytes,
  fmtDate,
  fmtDay,
  md,
  chip,
  statusChip,
  inkOn,
  emptyState,
  cap,
} from "./core.js";
import { reviewPage } from "./review.js";
import { radarPage } from "./radar.js";

const side = document.getElementById("side");
const main = document.getElementById("main");
let state = null;
let cleanup = null;

const NAV = [
  { key: "library", label: "Library", count: "styles" },
  { key: "looks", label: "Looks", count: "looks" },
  { key: "scripts", label: "Scripts", count: "scripts" },
  { key: "projects", label: "Projects", count: "projects" },
  { key: "review", label: "Review", count: "in_review" },
  { key: "radar", label: "Trend Radar" },
  { sep: true },
  { key: "changelog", label: "Change log" },
  { key: "storage", label: "Storage" },
  { key: "settings", label: "Settings" },
];

function renderSide(active) {
  clear(side);
  side.appendChild(h("div", { class: "brand" }, h("span", { class: "brand-mark", "aria-hidden": "true" }, "CC"), h("span", { class: "brand-name" }, "CrewCut Studio")));
  for (const n of NAV) {
    if (n.sep) {
      side.appendChild(h("div", { class: "nav-sep" }));
      continue;
    }
    const c = n.count && state ? state.counts[n.count] : null;
    side.appendChild(
      h(
        "a",
        { class: `nav-item ${active === n.key ? "active" : ""}`, href: `#/${n.key}`, title: n.label, "aria-current": active === n.key ? "page" : null },
        svg(ICONS[n.key]),
        h("span", { class: "label" }, n.label),
        c != null ? h("span", { class: "count" }, String(c)) : null,
      ),
    );
  }
  const pending = state ? state.counts.inbox_pending : 0;
  side.appendChild(
    h(
      "div",
      { class: "side-foot", title: `${pending} event${pending === 1 ? "" : "s"} waiting for Claude in the inbox` },
      h("span", { class: `badge ${pending ? "" : "zero"}` }, String(pending)),
      h("span", { class: "label" }, pending === 1 ? "event for Claude" : "events for Claude"),
    ),
  );
}

async function refreshState() {
  try {
    state = await get("/api/state");
  } catch {
    return;
  }
  renderSide(currentKey());
}

function currentKey() {
  return (location.hash.replace(/^#\/?/, "").split("/")[0] || "library").split("?")[0];
}

async function router() {
  if (cleanup) {
    try {
      cleanup();
    } catch {}
    cleanup = null;
  }
  const parts = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  const key = parts[0] || "library";
  renderSide(key);
  clear(main);
  main.scrollTop = 0;
  const page = h("div", { class: "page" });
  main.appendChild(page);
  try {
    switch (key) {
      case "library":
        cleanup = await libraryPage(page);
        break;
      case "looks":
        cleanup = parts[1] ? await lookPage(page, parts[1]) : await looksPage(page);
        break;
      case "scripts":
        cleanup = parts[1] ? await scriptPage(page, parts[1]) : await scriptsPage(page);
        break;
      case "projects":
        cleanup = await projectsPage(page);
        break;
      case "review":
        if (parts[1]) {
          page.className = "page full";
          cleanup = await reviewPage(page, parts[1], { state, refreshState });
        } else cleanup = await reviewPicker(page);
        break;
      case "radar":
        cleanup = await radarPage(page, parts[1] || "today");
        break;
      case "changelog":
        cleanup = await changelogPage(page);
        break;
      case "storage":
        cleanup = await storagePage(page);
        break;
      case "settings":
        cleanup = await settingsPage(page);
        break;
      default:
        page.appendChild(emptyState("Page not found", "Use the menu on the left."));
    }
  } catch (e) {
    console.error(e);
    page.appendChild(h("div", { class: "empty" }, h("h3", null, "Something went wrong"), h("p", { class: "err" }, e.message)));
  }
}

const head = (title, ...extra) => h("div", { class: "page-head" }, h("h1", null, title), h("div", { class: "spacer" }), ...extra);

// ---------- Library ----------
const KIND_FILTERS = [
  ["all", "All"],
  ["camera", "Camera"],
  ["transition", "Transitions"],
  ["visual", "Visuals"],
  ["text", "Text"],
  ["caption", "Captions"],
  ["sound", "Sound"],
  ["background", "Backgrounds"],
  ["template", "Templates"],
];
let libFilter = "all";

function styleMedia(s, { hover = true } = {}) {
  const box = h("div", { class: "style-media" });
  if (s.thumb_url) box.appendChild(h("img", { src: s.thumb_url, alt: "", loading: "lazy" }));
  if (s.demo_url) {
    const v = h("video", { src: s.demo_url, muted: true, loop: true, playsInline: true, preload: "metadata" });
    v.muted = true;
    if (s.thumb_url) {
      v.style.position = "absolute";
      v.style.inset = "0";
      v.style.opacity = "0";
    }
    box.appendChild(v);
    if (hover) {
      box.addEventListener("mouseenter", () => {
        v.style.opacity = "1";
        v.play().catch(() => {});
      });
      box.addEventListener("mouseleave", () => {
        v.pause();
        if (s.thumb_url) v.style.opacity = "0";
      });
    }
  }
  if (!s.thumb_url && !s.demo_url) box.appendChild(h("div", { class: "no-demo" }, "no demo yet"));
  return box;
}

function paramsTable(obj) {
  if (!obj || typeof obj !== "object" || !Object.keys(obj).length) return h("p", { class: "muted small" }, "None");
  return h(
    "table",
    { class: "tbl" },
    h("tbody", null, Object.entries(obj).map(([k, v]) => h("tr", null, h("th", null, k.replace(/_/g, " ")), h("td", { class: "mono" }, typeof v === "object" ? JSON.stringify(v) : String(v))))),
  );
}

function openStyle(s) {
  const media = s.demo_url
    ? h("video", { src: s.demo_url, controls: true, autoplay: true, muted: true, loop: true, playsInline: true })
    : h("div", { class: "style-media", style: { borderRadius: "8px" } }, h("div", { class: "no-demo" }, "no demo yet"));
  openModal({
    title: s.name || s.id,
    wide: true,
    body: h(
      "div",
      { class: "style-detail" },
      media,
      h(
        "div",
        null,
        h("div", { class: "row", style: { marginBottom: "10px" } }, chip(s.kind || "style"), s.source ? chip(s.source) : null, s.origin === "starter" ? chip("starter kit") : null),
        s.description ? h("p", null, s.description) : null,
        h("dl", { class: "kv", style: { margin: "12px 0" } }, h("dt", null, "Fires"), h("dd", null, s.fires || "Not set"), h("dt", null, "Source"), h("dd", null, s.source || "Not set"), h("dt", null, "Added"), h("dd", null, s.added ? fmtDay(s.added) : "Not set"), h("dt", null, "Id"), h("dd", { class: "mono" }, s.id), s.version ? [h("dt", null, "Version"), h("dd", null, String(s.version))] : null),
        h("h3", null, "Params"),
        paramsTable(s.params),
      ),
    ),
  });
}

async function libraryPage(page) {
  const { styles } = await get("/api/library");
  page.appendChild(head("Library", h("span", { class: "muted" }, `${styles.length} style${styles.length === 1 ? "" : "s"}`)));
  const chipsBox = h("div", { class: "chips", role: "toolbar", "aria-label": "Filter by kind" });
  const grid = h("div", { class: "grid" });
  page.append(chipsBox, grid);
  const draw = () => {
    clear(chipsBox);
    for (const [k, label] of KIND_FILTERS) {
      const n = k === "all" ? styles.length : styles.filter((s) => s.kind === k).length;
      chipsBox.appendChild(
        h(
          "button",
          {
            class: "chip",
            "aria-pressed": String(libFilter === k),
            onclick: () => {
              libFilter = k;
              draw();
            },
          },
          `${label} ${n}`,
        ),
      );
    }
    clear(grid);
    const list = styles.filter((s) => libFilter === "all" || s.kind === libFilter);
    if (!styles.length) {
      grid.replaceWith(
        emptyState("Your library is empty", "Styles land here when Claude adds them: from the starter kit, a Style Lens study, or one you ask for."),
      );
      return;
    }
    if (!list.length) grid.appendChild(h("p", { class: "muted" }, "No styles of this kind yet."));
    for (const s of list) {
      grid.appendChild(
        h(
          "button",
          { class: "card style-card", onclick: () => openStyle(s), "aria-label": `Open ${s.name || s.id}` },
          styleMedia(s),
          h("div", { class: "style-info" }, h("div", { class: "row" }, h("span", { class: "name" }, s.name || s.id)), h("div", { class: "row" }, chip(s.kind || "style"), s.source === "demo" ? chip("demo") : null), s.description ? h("div", { class: "desc" }, s.description) : null),
        ),
      );
    }
  };
  draw();
}

// ---------- Looks ----------
async function looksPage(page) {
  const { looks } = await get("/api/looks");
  page.appendChild(head("Looks", h("span", { class: "muted" }, `${looks.length}`)));
  if (!looks.length) {
    page.appendChild(emptyState("No looks yet", "A look is a whole edit style: its styles plus the rules for when each one fires. Ask Claude to build one from your library."));
    return;
  }
  const grid = h("div", { class: "grid", style: { gridTemplateColumns: "repeat(auto-fill, minmax(min(210px, 100%), 1fr))", rowGap: "22px" } });
  for (const s of looks) {
    const bg = /^#[0-9a-f]{6}$/i.test(s.colour || "") ? s.colour : "#3a3a40";
    grid.appendChild(
      h(
        "button",
        { class: "folder", style: { background: bg, color: inkOn(bg) }, onclick: () => (location.hash = `#/looks/${encodeURIComponent(s.id)}`) },
        h("span", { class: "name" }, s.name || s.id),
        h("span", { class: "meta" }, `${s.style_count} style${s.style_count === 1 ? "" : "s"}${s.for ? ` · for ${s.for}` : ""}`),
      ),
    );
  }
  page.appendChild(grid);
}

function settingsTable(title, obj) {
  if (!obj || typeof obj !== "object") return null;
  return h("div", { class: "card pad" }, h("h3", null, title), paramsTable(obj));
}

async function lookPage(page, id) {
  const s = await get(`/api/looks/${encodeURIComponent(id)}`);
  const bg = /^#[0-9a-f]{6}$/i.test(s.colour || "") ? s.colour : "#3a3a40";
  page.appendChild(
    h(
      "div",
      { class: "look-head" },
      h("a", { class: "btn ghost sm", href: "#/looks" }, "Back"),
      h("span", { class: "swatch", style: { background: bg } }),
      h("div", null, h("h1", { style: { margin: 0, fontSize: "20px" } }, s.name || s.id), h("div", { class: "muted" }, [s.description, s.for ? `For ${s.for}` : null, s.updated ? `Updated ${fmtDay(s.updated)}` : null].filter(Boolean).join(" · "))),
    ),
  );
  page.appendChild(h("h2", null, `Styles ${s.style_objects.length}`));
  const grid = h("div", { class: "big-grid", style: { marginBottom: "22px" } });
  for (const st of s.style_objects) {
    grid.appendChild(
      h(
        "div",
        { class: "card", style: { overflow: "hidden" } },
        st.demo_url ? h("video", { src: st.demo_url, controls: true, muted: true, loop: true, playsInline: true, preload: "metadata" }) : h("div", { class: "style-media" }, h("div", { class: "no-demo" }, st.missing ? "not in the library" : "no demo yet")),
        h("div", { class: "style-info" }, h("span", { class: "name" }, st.name || st.id), h("div", { class: "row" }, st.kind ? chip(st.kind) : null), st.description ? h("div", { class: "desc" }, st.description) : null),
      ),
    );
  }
  if (!s.style_objects.length) grid.appendChild(h("p", { class: "muted" }, "No styles in this look yet."));
  page.appendChild(grid);
  page.appendChild(h("h2", null, "Rules"));
  const rules = Array.isArray(s.rules) ? s.rules : [];
  page.appendChild(
    rules.length
      ? h("div", { class: "card", style: { marginBottom: "22px", overflow: "hidden" } }, h("table", { class: "tbl" }, h("thead", null, h("tr", null, h("th", null, "Style"), h("th", null, "When"))), h("tbody", null, rules.map((r) => h("tr", null, h("td", { class: "mono" }, r.style), h("td", null, r.when))))))
      : h("p", { class: "muted" }, "No rules yet."),
  );
  page.appendChild(h("h2", null, "Settings"));
  page.appendChild(h("div", { class: "two-col" }, settingsTable("Captions", s.captions), settingsTable("Cuts", s.cuts), settingsTable("Sound", s.sound), settingsTable("Camera", s.camera)));
  if (s.notes) page.appendChild(h("div", { class: "card pad", style: { marginTop: "16px" } }, h("h3", null, "Notes"), h("p", { style: { margin: 0, whiteSpace: "pre-wrap" } }, s.notes)));
}

// ---------- Scripts ----------
const SCRIPT_STATUSES = ["idea", "draft", "approved", "shot", "edited", "posted"];

async function scriptsPage(page) {
  const { scripts } = await get("/api/scripts");
  const title = h("input", { type: "text", placeholder: "Title of the new script", "aria-label": "New script title", style: { width: "260px" } });
  const create = async () => {
    const t = title.value.trim();
    if (!t) return title.focus();
    try {
      const r = await api("POST", "/api/scripts", { title: t });
      location.hash = `#/scripts/${r.slug}`;
    } catch (e) {
      toast(e.message, "error");
    }
  };
  title.addEventListener("keydown", (e) => e.key === "Enter" && create());
  page.appendChild(head("Scripts", title, h("button", { class: "btn primary", onclick: create }, "New script")));
  if (!scripts.length) {
    page.appendChild(emptyState("No scripts yet", "Type a title above and press New script, or ask Claude to write one with you."));
    return;
  }
  const counts = h("div", { class: "chips" }, SCRIPT_STATUSES.map((s) => chip(`${cap(s)} ${scripts.filter((x) => x.status === s).length}`, `st-${s}`)));
  page.appendChild(counts);
  page.appendChild(
    h(
      "div",
      { class: "card", style: { overflow: "hidden" } },
      h(
        "table",
        { class: "tbl" },
        h("thead", null, h("tr", null, h("th", null, "Title"), h("th", null, "Status"), h("th", null, "Format"), h("th", null, "Words"), h("th", null, "Updated"))),
        h(
          "tbody",
          null,
          scripts.map((s) =>
            h(
              "tr",
              null,
              h("td", null, h("a", { href: `#/scripts/${s.slug}`, style: { fontWeight: 600 } }, s.title), s.hook ? h("div", { class: "muted small" }, s.hook) : null),
              h("td", null, statusChip(s.status)),
              h("td", null, s.format || ""),
              h("td", { class: "mono" }, String(s.words)),
              h("td", null, s.updated ? fmtDay(s.updated) : ""),
            ),
          ),
        ),
      ),
    ),
  );
}

function splitFrontmatter(text) {
  const m = /^---\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/.exec(text);
  if (!m) return { fm: [], body: text };
  const fm = m[1]
    .split(/\r?\n/)
    .map((l) => /^([A-Za-z0-9_-]+)\s*:\s?(.*)$/.exec(l))
    .filter(Boolean)
    .map((x) => [x[1], x[2].replace(/\s+#.*$/, "").replace(/^"(.*)"$/, "$1")]);
  return { fm, body: text.slice(m[0].length) };
}

async function scriptPage(page, slug) {
  const { text } = await get(`/api/scripts/${encodeURIComponent(slug)}`);
  let saved = text;
  const ta = h("textarea", { "aria-label": "Script text", spellcheck: true });
  ta.value = text;
  const preview = h("div", { class: "card preview-pane prose" });
  const dirty = h("span", { class: "muted small" }, "");
  const statusRow = h("div", { class: "chips", style: { margin: 0 } });
  const draw = () => {
    const { fm, body } = splitFrontmatter(ta.value);
    preview.innerHTML = "";
    if (fm.length) preview.appendChild(h("table", { class: "tbl fm-table" }, h("tbody", null, fm.map(([k, v]) => h("tr", null, h("th", null, k), h("td", null, v))))));
    const b = h("div");
    b.innerHTML = md(body);
    preview.appendChild(b);
    dirty.textContent = ta.value === saved ? "Saved" : "Unsaved changes";
    const cur = (fm.find(([k]) => k === "status") || [])[1];
    clear(statusRow);
    for (const s of SCRIPT_STATUSES) {
      statusRow.appendChild(
        h(
          "button",
          {
            class: "chip",
            "aria-pressed": String(cur === s),
            onclick: () => {
              if (/^---[\s\S]*?\nstatus:[^\n]*/.test(ta.value)) ta.value = ta.value.replace(/(\n)status:[^\n]*/, `$1status: ${s}`);
              draw();
            },
          },
          cap(s),
        ),
      );
    }
  };
  const save = async () => {
    try {
      const r = await api("PUT", `/api/scripts/${encodeURIComponent(slug)}`, { text: ta.value });
      saved = r.text;
      ta.value = r.text;
      draw();
      toast("Script saved", "ok");
    } catch (e) {
      toast(e.message, "error");
    }
  };
  ta.addEventListener("input", draw);
  const onKey = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      save();
    }
  };
  document.addEventListener("keydown", onKey);
  page.appendChild(head(slug, statusRow, dirty, h("a", { class: "btn ghost", href: "#/scripts" }, "All scripts"), h("button", { class: "btn primary", onclick: save, title: "Ctrl+S" }, "Save")));
  page.appendChild(h("div", { class: "editor" }, ta, preview));
  draw();
  const beforeUnload = (e) => {
    if (ta.value !== saved) {
      e.preventDefault();
      e.returnValue = "";
    }
  };
  window.addEventListener("beforeunload", beforeUnload);
  return () => {
    document.removeEventListener("keydown", onKey);
    window.removeEventListener("beforeunload", beforeUnload);
  };
}

// ---------- Projects ----------
function projectCard(p) {
  const n = p.notes || {};
  return h(
    "button",
    { class: "card proj-card", onclick: () => (location.hash = `#/review/${encodeURIComponent(p.id)}`) },
    h("div", { class: "row" }, h("span", { class: "title" }, p.title), h("span", { style: { marginLeft: "auto" } }, statusChip(p.status))),
    h("div", { class: "row" }, p.format ? chip(p.format) : null, p.route ? chip(p.route === "external" ? "external route" : "live route") : null, p.look ? chip(p.look) : null, chip(p.aspect), p.demo ? chip("demo") : null),
    h("div", { class: "muted small" }, `Round ${p.round} · ${p.finals} final${p.finals === 1 ? "" : "s"} · ${n.total || 0} note${n.total === 1 ? "" : "s"}${n.draft ? `, ${n.draft} draft` : ""}${n.updated ? `, ${n.updated} updated` : ""}`),
    h("div", { class: "muted small" }, p.updated ? `Updated ${fmtDate(p.updated)}` : ""),
  );
}

async function projectsPage(page) {
  const { projects } = await get("/api/projects");
  page.appendChild(head("Projects", h("span", { class: "muted" }, `${projects.length}`)));
  if (!projects.length) {
    page.appendChild(emptyState("No projects yet", "Projects appear here when Claude starts an edit. Ask Claude in the chat to edit something."));
    return;
  }
  projects.sort((a, b) => String(b.updated || "").localeCompare(String(a.updated || "")));
  page.appendChild(h("div", { class: "grid", style: { gridTemplateColumns: "repeat(auto-fill, minmax(min(250px, 100%), 1fr))" } }, projects.map(projectCard)));
}

async function reviewPicker(page) {
  const { projects } = await get("/api/projects");
  const inReview = projects.filter((p) => p.status === "in_review").sort((a, b) => String(b.updated || "").localeCompare(String(a.updated || "")));
  if (inReview.length === 1) {
    location.replace(`#/review/${encodeURIComponent(inReview[0].id)}`);
    return;
  }
  page.appendChild(head("Review"));
  if (!projects.length) {
    page.appendChild(emptyState("Nothing to review", "When Claude has an edit ready it shows up here."));
    return;
  }
  page.appendChild(h("h2", null, inReview.length ? "Waiting for your review" : "No edits are waiting for review"));
  if (inReview.length) page.appendChild(h("div", { class: "grid", style: { gridTemplateColumns: "repeat(auto-fill, minmax(min(250px, 100%), 1fr))", marginBottom: "22px" } }, inReview.map(projectCard)));
  const others = projects.filter((p) => p.status !== "in_review");
  if (others.length) {
    page.appendChild(h("h2", null, "Other projects"));
    page.appendChild(h("div", { class: "grid", style: { gridTemplateColumns: "repeat(auto-fill, minmax(min(250px, 100%), 1fr))" } }, others.map(projectCard)));
  }
}

// ---------- Change log ----------
async function changelogPage(page) {
  const { entries, engine } = await get("/api/changelog");
  page.appendChild(head("Change log", h("span", { class: "muted" }, `${entries.length} entr${entries.length === 1 ? "y" : "ies"}`)));
  if (!entries.length) page.appendChild(emptyState("Nothing learned yet", "After each video Claude writes here what it learned about your taste, and every style, rule or cleanup change."));
  const tl = h("div", { class: "timeline" });
  for (const e of entries) {
    const items = Array.isArray(e.items) ? e.items : [];
    const hasTable = items.some((i) => i && ("before" in i || "now" in i));
    tl.appendChild(
      h(
        "div",
        { class: "card tl-card" },
        h("div", { class: "meta" }, chip(String(e.kind || "change").replace(/-/g, " ")), e.project ? h("span", null, e.project) : null, h("span", null, fmtDate(e.at))),
        h("div", { class: "summary" }, e.summary || ""),
        hasTable
          ? h(
              "table",
              { class: "tbl", style: { marginTop: "8px" } },
              h("thead", null, h("tr", null, h("th", null, "What"), h("th", null, "Before"), h("th", null, "Now"), h("th", null, "Why"))),
              h("tbody", null, items.map((i) => h("tr", null, h("td", null, i.what || ""), h("td", null, i.before ?? ""), h("td", null, i.now ?? ""), h("td", null, i.why || "")))),
            )
          : items.length
            ? h("ul", { style: { margin: "6px 0 0", paddingLeft: "18px" } }, items.map((i) => h("li", null, typeof i === "string" ? i : i.what || JSON.stringify(i))))
            : null,
      ),
    );
  }
  page.appendChild(tl);
  page.appendChild(h("h2", { style: { marginTop: "28px" } }, "Engine versions"));
  const eng = h("div", { class: "card pad prose" });
  if (engine.trim()) eng.innerHTML = md(engine);
  else eng.appendChild(h("p", { class: "muted", style: { margin: 0 } }, "No engine change log yet."));
  page.appendChild(eng);
}

// ---------- Storage ----------
let trashName = "Recycle Bin"; // "Trash" on macOS and Linux, from /api/storage
async function storagePage(page) {
  const r = await get("/api/storage");
  trashName = r.trash || trashName;
  page.appendChild(head("Storage", h("button", { class: "btn", onclick: () => router() }, "Refresh")));
  const d = r.drive;
  const pct = d.total ? Math.round((d.used / d.total) * 100) : 0;
  page.appendChild(
    h(
      "div",
      { class: "card pad", style: { marginBottom: "16px" } },
      h("div", { class: "row" }, h("strong", null, `${fmtBytes(d.used)} of ${fmtBytes(d.total)} used`), h("span", { class: "muted" }, `${fmtBytes(d.free)} free`), h("span", { class: "muted small", style: { marginLeft: "auto" } }, r.root)),
      h("div", { class: "drive-bar", role: "progressbar", "aria-valuenow": String(pct), "aria-valuemin": "0", "aria-valuemax": "100", "aria-label": "Drive used" }, h("div", { style: { width: `${pct}%` } })),
      h("div", { class: "muted small" }, `Projects use ${fmtBytes(r.all.bytes.total)}: raw ${fmtBytes(r.all.bytes.raw)}, final ${fmtBytes(r.all.bytes.final)}, working ${fmtBytes(r.all.bytes.working)}. Every clean moves files to the ${trashName} first.`),
    ),
  );
  const actions = (scope, frees, title) =>
    h(
      "div",
      { class: "st-actions" },
      ["cleanup", "raw", "final-only"].map((lv) =>
        h(
          "button",
          { class: "btn sm", disabled: !frees[lv].files, onclick: () => cleanFlow(scope, lv, title, r.levels[lv]) },
          h("span", null, r.levels[lv].label),
          h("span", { class: "frees" }, frees[lv].files ? `frees ${fmtBytes(frees[lv].bytes)}` : "nothing to free"),
        ),
      ),
    );
  const rows = r.projects.map((p) =>
    h(
      "tr",
      null,
      h("td", null, h("a", { href: `#/review/${encodeURIComponent(p.id)}`, style: { fontWeight: 600 } }, p.title), p.demo ? h("span", null, " ", chip("demo")) : null),
      h("td", { class: "mono" }, fmtBytes(p.bytes.raw)),
      h("td", { class: "mono" }, fmtBytes(p.bytes.final)),
      h("td", { class: "mono" }, fmtBytes(p.bytes.working)),
      h("td", { class: "mono" }, fmtBytes(p.bytes.total)),
      h("td", null, actions(p.id, p.frees, p.title)),
    ),
  );
  page.appendChild(
    h(
      "div",
      { class: "card", style: { overflow: "auto" } },
      h(
        "table",
        { class: "tbl" },
        h("thead", null, h("tr", null, h("th", null, "Project"), h("th", null, "Raw"), h("th", null, "Final"), h("th", null, "Working"), h("th", null, "Total"), h("th", null, "Free up"))),
        h(
          "tbody",
          null,
          rows.length ? rows : h("tr", null, h("td", { colspan: "6", class: "muted" }, "No projects yet.")),
          r.projects.length > 1 || r.projects.length === 1
            ? h(
                "tr",
                { style: { background: "#faf9f6" } },
                h("td", null, h("strong", null, "All projects")),
                h("td", { class: "mono" }, fmtBytes(r.all.bytes.raw)),
                h("td", { class: "mono" }, fmtBytes(r.all.bytes.final)),
                h("td", { class: "mono" }, fmtBytes(r.all.bytes.working)),
                h("td", { class: "mono" }, fmtBytes(r.all.bytes.total)),
                h("td", null, actions("all", r.all.frees, "all projects")),
              )
            : null,
        ),
      ),
    ),
  );
}

async function cleanFlow(scope, level, title, info) {
  let plan;
  try {
    plan = await api("POST", "/api/storage/clean", { scope, level, dry_run: true });
  } catch (e) {
    return toast(e.message, "error");
  }
  const files = plan.projects.flatMap((p) => p.files.map((f) => `${scope === "all" ? p.id + "/" : ""}${f.path}  ${fmtBytes(f.bytes)}`));
  const body = h(
    "div",
    null,
    h("p", { style: { marginTop: 0 } }, `${plan.files} file${plan.files === 1 ? "" : "s"}, ${fmtBytes(plan.bytes)}, from ${title}.`),
    h("div", { class: "what-box goes" }, h("strong", null, "What goes: "), info.goes),
    h("div", { class: "what-box stays" }, h("strong", null, "What stays: "), info.stays),
    h("p", null, `Everything goes to the ${trashName} first, so you can restore it from there until you empty it.`),
    files.length ? h("details", null, h("summary", null, "Show the files"), h("div", { class: "list-files" }, files.slice(0, 500).map((f) => h("div", null, f)), files.length > 500 ? h("div", null, `and ${files.length - 500} more`) : null)) : null,
  );
  const ok = await confirmDialog({ title: `${info.label}: ${title}`, body, confirmLabel: `Move to the ${trashName}`, danger: true });
  if (!ok) return;
  try {
    const r = await api("POST", "/api/storage/clean", { scope, level });
    toast(`${r.files} file${r.files === 1 ? "" : "s"} (${fmtBytes(r.freed_bytes)}) moved to the ${r.trash || trashName}${r.failed.length ? `, ${r.failed.length} could not be moved` : ""}`, r.failed.length ? "error" : "ok");
    refreshState();
    router();
  } catch (e) {
    toast(e.message, "error");
  }
}

// ---------- Settings ----------
async function settingsPage(page) {
  const r = await get("/api/config");
  const c = r.config;
  const f = {};
  const sel = (name, value, options) => (f[name] = h("select", { name }, options.map(([v, l]) => h("option", { value: v, selected: v === value }, l))));
  const routeOpts = [
    ["live", "Live (HyperFrames preview and one render)"],
    ["external", "External (edited in any editor, a draft reviewed here)"],
  ];
  page.appendChild(head("Settings"));
  const form = h(
    "form",
    { class: "card pad", onsubmit: (e) => e.preventDefault() },
    h(
      "div",
      { class: "form-grid" },
      h("label", { class: "field", style: { gridColumn: "1 / -1" } }, h("span", null, "Projects folder"), (f.projects_root = h("input", { type: "text", value: c.projects_root }))),
      h("label", { class: "field" }, h("span", null, "Studio port"), (f.studio_port = h("input", { type: "number", min: "1024", max: "65535", value: String(c.studio_port) })), "Applies after the studio restarts."),
      h("label", { class: "field" }, h("span", null, "Frame rate (fps)"), (f.fps = h("input", { type: "number", min: "1", max: "240", value: String(c.fps) }))),
      h("label", { class: "field" }, h("span", null, "Default route for new projects"), sel("route", c.route, routeOpts)),
      h(
        "label",
        { class: "field" },
        h("span", null, "Final render quality"),
        sel("render_quality", c.render_quality, [
          ["draft", "Draft"],
          ["1080p", "1080p"],
          ["2k", "2K (1440p)"],
          ["4k", "4K"],
        ]),
      ),
      h(
        "label",
        { class: "field" },
        h("span", null, "Engine update check"),
        sel(
          "update_check",
          c.update_check,
          (r.update_check_options || ["daily-ask"]).map((o) => [o, o.replace(/-/g, " ")]),
        ),
      ),
    ),
    h(
      "div",
      { class: "row", style: { marginTop: "16px" } },
      h(
        "button",
        {
          class: "btn primary",
          type: "submit",
          onclick: async () => {
            try {
              await api("PUT", "/api/config", {
                projects_root: f.projects_root.value.trim(),
                studio_port: Number(f.studio_port.value),
                fps: Number(f.fps.value),
                route: f.route.value,
                render_quality: f.render_quality.value,
                update_check: f.update_check.value,
              });
              toast("Settings saved", "ok");
              refreshState();
            } catch (e) {
              toast(e.message, "error");
            }
          },
        },
        "Save settings",
      ),
    ),
  );
  page.appendChild(form);
  page.appendChild(
    h(
      "div",
      { class: "card pad", style: { marginTop: "16px" } },
      h("h3", null, "About"),
      h("dl", { class: "kv" }, h("dt", null, "Engine version"), h("dd", { class: "mono" }, r.engine_version), h("dt", null, "HOME"), h("dd", { class: "mono" }, r.home), h("dt", null, "Last update check"), h("dd", null, c.last_update_check ? fmtDate(c.last_update_check) : "Never")),
      h("p", { class: "muted", style: { marginBottom: 0 } }, "Engine updates never touch HOME: your config, taste, rules, library, looks, scripts, radar, change log and projects stay exactly as they are."),
    ),
  );
}

// ---------- boot ----------
window.addEventListener("hashchange", router);
await refreshState();
router();
setInterval(refreshState, 5000);
