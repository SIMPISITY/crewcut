// Trend Radar: Today, Reels to remake, Calendar, Analytics, Setup.
import { api, get, h, clear, toast, openModal, fmtDate, fmtDay, fmtNum, chip, statusChip, emptyState, todayYmd, cap } from "./core.js";

const TABS = [
  ["today", "Today"],
  ["remake", "Reels to remake"],
  ["calendar", "Calendar"],
  ["analytics", "Analytics"],
  ["setup", "Setup"],
];
const PLATFORMS = ["tiktok", "youtube", "instagram"];
const PLATFORM_LABEL = { tiktok: "TikTok", youtube: "YouTube", instagram: "Instagram" };
const BACKLOG_STATUSES = ["new", "planned", "remaking", "remade", "skipped"];

const fmtAge = (hrs) => {
  const v = Number(hrs);
  if (!isFinite(v)) return "";
  if (v < 1) return `${Math.max(1, Math.round(v * 60))} min old`;
  if (v < 48) return `${Math.round(v)} h old`;
  return `${Math.round(v / 24)} d old`;
};
const outlierText = (o) => `${Number(o) >= 10 ? Math.round(Number(o)) : (Math.round(Number(o) * 10) / 10).toString()}x`;
const hasHandles = (cfg) => PLATFORMS.some((p) => (cfg.handles?.[p] || []).length);

export async function radarPage(page, tab) {
  if (!TABS.find((t) => t[0] === tab)) tab = "today";
  let data = await get("/api/radar");
  let runTimer = null;
  const body = h("div");
  page.appendChild(h("div", { class: "page-head" }, h("h1", null, "Trend Radar"), h("div", { class: "spacer" }), data.last_run?.run_at ? h("span", { class: "muted small" }, `Last run ${fmtDate(data.last_run.run_at)}`) : null));
  page.appendChild(
    h(
      "div",
      { class: "tabs", role: "tablist" },
      TABS.map(([k, l]) => h("a", { class: "tab", role: "tab", href: `#/radar/${k}`, "aria-selected": String(k === tab), style: { textDecoration: "none" } }, l)),
    ),
  );
  page.appendChild(body);

  const reload = async () => {
    data = await get("/api/radar");
    draw();
  };
  const setBacklog = async (itemId, patch) => {
    try {
      await api("POST", `/api/radar/backlog/${encodeURIComponent(itemId)}`, patch);
      await reload();
    } catch (e) {
      toast(e.message, "error");
    }
  };

  function draw() {
    clear(body);
    if (tab === "today") today();
    else if (tab === "remake") remake();
    else if (tab === "calendar") calendar();
    else if (tab === "analytics") analytics();
    else setup();
  }

  // ---------- Today ----------
  function today() {
    const items = data.latest?.items || [];
    if (!hasHandles(data.config)) {
      body.appendChild(emptyState("Nothing on the radar yet", "Add the accounts you watch in Setup, then press Run now. The radar lists their posts that beat their own usual views.", h("a", { class: "btn primary", href: "#/radar/setup" }, "Open Setup")));
      return;
    }
    if (!data.latest) {
      body.appendChild(emptyState("No run yet", "Press Run now in Setup to look at the accounts you watch.", h("a", { class: "btn primary", href: "#/radar/setup" }, "Open Setup")));
      return;
    }
    if (!items.length) {
      body.appendChild(emptyState("No outliers in this run", `Nothing beat ${data.config.min_outlier}x the account's median in the last ${data.config.lookback_days} days. Lower the minimum outlier in Setup or add more accounts.`));
      return;
    }
    if (data.last_run?.errors?.length) body.appendChild(h("p", { class: "err small" }, `${data.last_run.errors.length} handle${data.last_run.errors.length === 1 ? "" : "s"} could not be read. See Setup.`));
    const grid = h("div", { class: "radar-grid" });
    for (const it of items) grid.appendChild(radarCard(it));
    body.appendChild(grid);
  }
  function radarCard(it) {
    const b = it.backlog;
    const actions = h("div", { class: "row" });
    const drawActions = () => {
      clear(actions);
      if (b && b.status !== "new") {
        actions.append(...[statusChip(b.status), b.planned_for ? h("span", { class: "muted small" }, fmtDay(b.planned_for)) : null].filter(Boolean));
        if (b.status === "skipped") actions.append(h("button", { class: "btn sm ghost", onclick: () => setBacklog(it.id, { status: "new", planned_for: null }) }, "Undo skip"));
        else actions.append(h("button", { class: "btn sm ghost", onclick: () => remakeForm() }, "Change date"));
        return;
      }
      actions.append(h("button", { class: "btn sm primary", onclick: () => remakeForm() }, "Remake"), h("button", { class: "btn sm", onclick: () => setBacklog(it.id, { status: "skipped" }) }, "Skip"));
    };
    const remakeForm = () => {
      clear(actions);
      const d = h("input", { type: "date", value: b?.planned_for || todayYmd(1), "aria-label": "Plan the remake for", style: { width: "auto" } });
      actions.append(d, h("button", { class: "btn sm primary", onclick: () => setBacklog(it.id, { status: b && ["remaking", "remade"].includes(b.status) ? b.status : "planned", planned_for: d.value }) }, "Plan"), h("button", { class: "btn sm ghost", onclick: drawActions }, "Cancel"));
      d.focus();
    };
    drawActions();
    const img = it.thumb ? h("img", { src: it.thumb, alt: "", loading: "lazy", referrerpolicy: "no-referrer", onerror: (e) => e.target.remove() }) : null;
    return h(
      "div",
      { class: "card radar-card" },
      h("div", { class: "radar-thumb" }, img, h("span", { class: "outlier", title: "Views compared with this account's median" }, outlierText(it.outlier))),
      h(
        "div",
        { class: "radar-body" },
        h("div", { class: "handle" }, `${it.handle || ""} · ${PLATFORM_LABEL[it.platform] || it.platform || ""}`),
        it.url ? h("a", { class: "rtitle", href: it.url, target: "_blank", rel: "noopener noreferrer" }, it.title || it.url) : h("div", { class: "rtitle" }, it.title || ""),
        h("div", null, h("div", { class: "vph" }, `${fmtNum(it.views_per_h)} views/h`), h("div", { class: "cph" }, `${fmtNum(it.comments_per_h)} comments/h`)),
        h("div", { class: "muted small" }, `${fmtNum(it.views)} views · ${fmtAge(it.age_h)} · median ${fmtNum(it.median_views)}`),
        actions,
      ),
    );
  }

  // ---------- Reels to remake ----------
  let filter = "planned";
  let sortKey = "planned_for";
  let sortDir = 1;
  function remake() {
    const all = data.backlog?.items || [];
    const chips = h("div", { class: "chips" });
    for (const s of ["all", ...BACKLOG_STATUSES]) {
      const n = s === "all" ? all.length : all.filter((x) => x.status === s).length;
      chips.appendChild(h("button", { class: "chip", "aria-pressed": String(filter === s), onclick: () => ((filter = s), draw()) }, `${cap(s)} ${n}`));
    }
    body.appendChild(chips);
    if (!all.length) {
      body.appendChild(emptyState("The backlog is empty", hasHandles(data.config) ? "Every outlier the radar finds lands here. Press Remake on one in Today to plan it." : "Add the accounts you watch in Setup; every outlier the radar finds lands here."));
      return;
    }
    const list = all.filter((x) => filter === "all" || x.status === filter);
    const val = (x) => {
      const v = x[sortKey];
      return v == null ? (sortDir > 0 ? "￿" : "") : v;
    };
    list.sort((a, b) => {
      const A = val(a);
      const B = val(b);
      return (typeof A === "number" && typeof B === "number" ? A - B : String(A).localeCompare(String(B))) * sortDir;
    });
    const th = (k, l) =>
      h(
        "th",
        {
          class: "sortable",
          "aria-sort": sortKey === k ? (sortDir > 0 ? "ascending" : "descending") : "none",
          tabindex: "0",
          onclick: () => {
            if (sortKey === k) sortDir = -sortDir;
            else {
              sortKey = k;
              sortDir = k === "outlier" || k === "views_per_h" ? -1 : 1;
            }
            draw();
          },
        },
        `${l}${sortKey === k ? (sortDir > 0 ? " (up)" : " (down)") : ""}`,
      );
    body.appendChild(
      h(
        "div",
        { class: "card", style: { overflow: "auto" } },
        h(
          "table",
          { class: "tbl" },
          h("thead", null, h("tr", null, th("title", "Reel"), th("handle", "Account"), th("outlier", "Outlier"), th("views_per_h", "Views/h"), th("planned_for", "Planned for"), th("status", "Status"), th("added", "Added"))),
          h(
            "tbody",
            null,
            list.length
              ? list.map((x) => {
                  const st = h("select", { "aria-label": "Status", style: { width: "auto" }, onchange: (e) => setBacklog(x.id, { status: e.target.value, ...(e.target.value === "planned" && !x.planned_for ? { planned_for: todayYmd(1) } : {}) }) }, BACKLOG_STATUSES.map((s) => h("option", { value: s, selected: s === x.status }, cap(s))));
                  const dt = h("input", { type: "date", value: x.planned_for || "", "aria-label": "Planned for", style: { width: "auto" }, onchange: (e) => setBacklog(x.id, { planned_for: e.target.value || null, ...(e.target.value && x.status === "new" ? { status: "planned" } : {}) }) });
                  return h(
                    "tr",
                    null,
                    h("td", null, x.url ? h("a", { href: x.url, target: "_blank", rel: "noopener noreferrer" }, x.title || x.id) : x.title || x.id),
                    h("td", null, `${x.handle || ""}`, h("div", { class: "muted small" }, PLATFORM_LABEL[x.platform] || x.platform || "")),
                    h("td", { class: "mono" }, outlierText(x.outlier)),
                    h("td", { class: "mono" }, fmtNum(x.views_per_h)),
                    h("td", null, dt),
                    h("td", null, st),
                    h("td", { class: "small" }, x.added ? fmtDate(x.added, false) : ""),
                  );
                })
              : h("tr", null, h("td", { colspan: "7", class: "muted" }, "Nothing with this status.")),
          ),
        ),
      ),
    );
  }

  // ---------- Calendar ----------
  let month = (() => {
    const d = new Date();
    return { y: d.getFullYear(), m: d.getMonth() };
  })();
  function calendar() {
    // calendar.json first; planned backlog items it does not list yet still show on their date.
    const plan = (data.calendar?.plan || []).slice();
    const listed = new Set(plan.map((p) => p.item));
    for (const b of data.backlog?.items || []) {
      if (b.planned_for && !listed.has(b.id) && ["planned", "remaking", "remade"].includes(b.status)) {
        plan.push({ date: b.planned_for, item: b.id, slot: null, status: b.status === "remade" ? "posted" : "planned" });
      }
    }
    const byId = new Map((data.backlog?.items || []).map((b) => [b.id, b]));
    const first = new Date(month.y, month.m, 1);
    const label = first.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
    body.appendChild(
      h(
        "div",
        { class: "row", style: { marginBottom: "12px" } },
        h("button", { class: "btn sm", onclick: () => ((month = month.m === 0 ? { y: month.y - 1, m: 11 } : { y: month.y, m: month.m - 1 }), draw()) }, "Previous"),
        h("strong", { style: { minWidth: "140px", textAlign: "center" } }, label),
        h("button", { class: "btn sm", onclick: () => ((month = month.m === 11 ? { y: month.y + 1, m: 0 } : { y: month.y, m: month.m + 1 }), draw()) }, "Next"),
        h("button", { class: "btn sm ghost", onclick: () => ((month = { y: new Date().getFullYear(), m: new Date().getMonth() }), draw()) }, "This month"),
        h("span", { class: "muted small", style: { marginLeft: "auto" } }, `${plan.filter((p) => p.status !== "posted").length} planned, ${plan.filter((p) => p.status === "posted").length} posted`),
      ),
    );
    const grid = h("div", { class: "cal" });
    for (const d of ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]) grid.appendChild(h("div", { class: "cal-h" }, d));
    const startOffset = (first.getDay() + 6) % 7;
    const start = new Date(month.y, month.m, 1 - startOffset);
    const p2 = (n) => String(n).padStart(2, "0");
    const todayStr = todayYmd(0);
    for (let i = 0; i < 42; i++) {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      const ymd = `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`;
      const cell = h("div", { class: `cal-d ${d.getMonth() !== month.m ? "other" : ""} ${ymd === todayStr ? "today" : ""}` }, h("span", { class: "dn" }, String(d.getDate())));
      for (const p of plan.filter((x) => x.date === ymd)) {
        const it = byId.get(p.item) || { id: p.item, title: p.item };
        cell.appendChild(h("button", { class: `cal-item ${p.status === "posted" ? "posted" : ""}`, title: `${it.title || it.id}${p.slot ? ` at ${p.slot}` : ""}`, onclick: () => calItem(p, it) }, `${p.slot ? p.slot + " " : ""}${it.title || it.id}`));
      }
      grid.appendChild(cell);
      if (i >= 34 && d.getMonth() !== month.m && (i + 1) % 7 === 0) break;
    }
    body.appendChild(grid);
    if (!plan.length) body.appendChild(h("p", { class: "muted", style: { marginTop: "12px" } }, "Nothing planned yet. Press Remake on a reel in Today, or set a date in Reels to remake."));
  }
  function calItem(p, it) {
    const d = h("input", { type: "date", value: p.date, "aria-label": "Date" });
    const slot = h("input", { type: "text", value: p.slot || "", placeholder: "18:30", "aria-label": "Time slot", style: { width: "100px" } });
    openModal({
      title: it.title || it.id,
      body: h(
        "div",
        null,
        h("p", { class: "muted", style: { marginTop: 0 } }, `${it.handle || ""} ${PLATFORM_LABEL[it.platform] || ""}`, it.url ? h("span", null, " · ", h("a", { href: it.url, target: "_blank", rel: "noopener noreferrer" }, "Open the original")) : null),
        h("div", { class: "row" }, h("label", { class: "field" }, h("span", null, "Date"), d), h("label", { class: "field" }, h("span", null, "Slot"), slot)),
        h("p", null, "Status: ", statusChip(p.status)),
      ),
      actions: [
        (close) => h("button", { class: "btn", onclick: async () => (close(), setBacklog(p.item, { status: "new", planned_for: null })) }, "Unplan"),
        (close) => h("button", { class: "btn", onclick: async () => (close(), setBacklog(p.item, { posted: p.status !== "posted" ? true : false, planned_for: d.value, slot: slot.value || null })) }, p.status === "posted" ? "Mark not posted" : "Mark posted"),
        (close) => h("button", { class: "btn primary", onclick: async () => (close(), setBacklog(p.item, { planned_for: d.value, slot: slot.value || null, ...(it.status === "new" || !it.status ? { status: "planned" } : {}) })) }, "Save date"),
      ],
    });
  }

  // ---------- Analytics ----------
  // mine.json: { updated, handles: {platform: handle}, median_views: {"platform:handle": n}, errors: [], posts: [ {..., x, remake} ] }
  function analytics() {
    const mine = data.mine;
    const posts = mine && Array.isArray(mine.posts) ? mine.posts : [];
    const mineHandles = PLATFORMS.filter((p) => data.config.mine?.[p]);
    if (!posts.length) {
      body.appendChild(
        emptyState(
          "No posts of yours yet",
          mineHandles.length
            ? "Your handles are set. The next radar run collects your posts so you can see which remakes beat your usual."
            : "Add your own handles in Setup. The next radar run collects your posts so you can see which remakes beat your usual.",
          mineHandles.length ? null : h("a", { class: "btn primary", href: "#/radar/setup" }, "Open Setup"),
        ),
      );
      if (mine?.errors?.length) body.appendChild(h("ul", { class: "small err" }, mine.errors.map((e) => h("li", null, typeof e === "string" ? e : `${PLATFORM_LABEL[e.platform] || e.platform || ""} ${e.handle || ""}: ${e.error || JSON.stringify(e)}`))));
      return;
    }
    const medians = Object.entries(mine.median_views || {});
    const rows = posts.slice().sort((a, b) => String(b.posted_at || "").localeCompare(String(a.posted_at || "")));
    const remakes = rows.filter((p) => p.remake === true);
    const beat = remakes.filter((p) => Number(p.x) > 1).length;
    const stat = (label, value) => h("div", { class: "card pad" }, h("div", { class: "muted small" }, label), h("div", { class: "vph" }, value));
    body.appendChild(
      h(
        "div",
        { class: "row", style: { marginBottom: "10px", gap: "14px", alignItems: "stretch" } },
        medians.map(([key, n]) => {
          const [plat, ...rest] = key.split(":");
          return stat(`Your median, ${PLATFORM_LABEL[plat] || plat} ${rest.join(":")}`, fmtNum(n));
        }),
        stat("Posts", String(rows.length)),
        stat("Remakes that beat your median", `${beat} of ${remakes.length}`),
      ),
    );
    if (mine.updated) body.appendChild(h("p", { class: "muted small", style: { margin: "0 0 10px" } }, `Updated ${fmtDate(mine.updated)}`));
    if (mine.errors?.length) body.appendChild(h("ul", { class: "small err" }, mine.errors.map((e) => h("li", null, typeof e === "string" ? e : `${PLATFORM_LABEL[e.platform] || e.platform || ""} ${e.handle || ""}: ${e.error || JSON.stringify(e)}`))));
    body.appendChild(
      h(
        "div",
        { class: "card", style: { overflow: "auto" } },
        h(
          "table",
          { class: "tbl" },
          h("thead", null, h("tr", null, h("th", null, "Post"), h("th", null, "Posted"), h("th", null, "Views"), h("th", null, "Comments"), h("th", null, "x your median"), h("th", null, "Remake"))),
          h(
            "tbody",
            null,
            rows.map((p) => {
              const x = Number(p.x);
              const hasX = p.x != null && isFinite(x);
              return h(
                "tr",
                null,
                h(
                  "td",
                  null,
                  p.url ? h("a", { href: p.url, target: "_blank", rel: "noopener noreferrer" }, p.title || p.id) : p.title || p.id,
                  h("div", { class: "muted small" }, `${PLATFORM_LABEL[p.platform] || p.platform || ""} ${p.handle || ""}`),
                ),
                h("td", { class: "small" }, p.posted_at ? fmtDate(p.posted_at, false) : ""),
                h("td", { class: "mono" }, fmtNum(p.views)),
                h("td", { class: "mono" }, p.comments != null ? fmtNum(p.comments) : ""),
                h("td", { class: "mono", style: { color: !hasX ? "" : x >= 1 ? "#146c34" : "#8a4a0c", fontWeight: 650 } }, hasX ? `${x.toFixed(2)}x` : ""),
                h("td", null, p.remake === true ? chip("remake", "st-planned") : h("span", { class: "muted" }, "no")),
              );
            }),
          ),
        ),
      ),
    );
  }

  // ---------- Setup ----------
  function setup() {
    const c = data.config;
    const f = {};
    const handleBoxes = PLATFORMS.map((p) =>
      h("label", { class: "field" }, h("span", null, `${PLATFORM_LABEL[p]} accounts`), (f[`h_${p}`] = h("textarea", { rows: 5, placeholder: p === "instagram" ? "someone" : "@someone" }, (c.handles?.[p] || []).join("\n"))), "One handle per line"),
    );
    handleBoxes.forEach((lb) => {
      const ta = lb.querySelector("textarea");
      ta.value = ta.textContent;
    });
    const mineBoxes = PLATFORMS.map((p) => h("label", { class: "field" }, h("span", null, `My ${PLATFORM_LABEL[p]}`), (f[`m_${p}`] = h("input", { type: "text", value: c.mine?.[p] || "", placeholder: "@me" }))));
    const num = (k, label, step, min, max) => h("label", { class: "field" }, h("span", null, label), (f[k] = h("input", { type: "number", value: String(c[k] ?? ""), step: String(step), min: String(min), max: String(max) })));
    const runBox = h("div", { class: "card pad", style: { marginTop: "16px" } });
    const save = async () => {
      const handles = {};
      const mineH = {};
      for (const p of PLATFORMS) {
        handles[p] = f[`h_${p}`].value;
        mineH[p] = f[`m_${p}`].value;
      }
      try {
        await api("PUT", "/api/radar/config", {
          niche: f.niche.value,
          handles,
          mine: mineH,
          min_outlier: Number(f.min_outlier.value),
          lookback_days: Number(f.lookback_days.value),
          per_handle: Number(f.per_handle.value),
          every_hours: Number(f.every_hours.value),
        });
        toast("Radar settings saved", "ok");
        await reload();
      } catch (e) {
        toast(e.message, "error");
      }
    };
    body.appendChild(
      h(
        "form",
        { class: "card pad", onsubmit: (e) => (e.preventDefault(), save()) },
        h("div", { class: "form-grid" }, h("label", { class: "field", style: { gridColumn: "1 / -1" } }, h("span", null, "Niche"), (f.niche = h("input", { type: "text", value: c.niche || "", placeholder: "home cooking for busy parents" })))),
        h("h3", { style: { marginTop: "16px" } }, "Accounts you watch"),
        h("div", { class: "form-grid" }, handleBoxes),
        h("h3", { style: { marginTop: "16px" } }, "Your own handles"),
        h("div", { class: "form-grid" }, mineBoxes),
        h("h3", { style: { marginTop: "16px" } }, "Rules"),
        h("div", { class: "form-grid" }, num("min_outlier", "Minimum outlier (x median)", 0.5, 1, 1000), num("lookback_days", "Look back (days)", 1, 1, 90), num("per_handle", "Posts per handle", 1, 1, 200), num("every_hours", "Run every (hours)", 1, 1, 168)),
        h("div", { class: "row", style: { marginTop: "16px" } }, h("button", { class: "btn primary", type: "submit" }, "Save")),
      ),
    );
    body.appendChild(runBox);
    const drawRun = (st) => {
      clear(runBox);
      const lr = data.last_run;
      runBox.append(
        ...[
        h(
          "div",
          { class: "row" },
          h("h3", { style: { margin: 0 } }, "Run"),
          h("span", { style: { flex: 1 } }),
          h("button", { class: "btn primary", disabled: !!st?.running, onclick: runNow }, st?.running ? "Running" : "Run now"),
        ),
        !data.tool ? h("p", { class: "muted small" }, "The radar tool (tools/radar.py) is not installed yet, so Run now explains what is missing.") : null,
        lr
          ? h("dl", { class: "kv", style: { marginTop: "10px" } }, h("dt", null, "Last run"), h("dd", null, fmtDate(lr.run_at)), h("dt", null, "Took"), h("dd", null, lr.took_s != null ? `${lr.took_s} s` : ""), h("dt", null, "Errors"), h("dd", null, lr.errors.length ? String(lr.errors.length) : "None"))
          : h("p", { class: "muted small" }, "No run yet."),
        lr?.errors?.length ? h("ul", { class: "small err" }, lr.errors.map((e) => h("li", null, `${PLATFORM_LABEL[e.platform] || e.platform} ${e.handle}: ${e.error}`))) : null,
        st?.result && !st.running
          ? h(
              "p",
              { class: st.result.ok ? "small" : "small err" },
              st.result.ok
                ? `This run: ${st.result.items ?? 0} outlier${st.result.items === 1 ? "" : "s"} in ${st.result.took_s ?? "?"} s${st.result.errors.length ? `, ${st.result.errors.length} handle${st.result.errors.length === 1 ? "" : "s"} could not be read` : ""}.`
                : `The run failed: ${st.result.error || "see the log below"}`,
            )
          : null,
        st && (st.running || st.tail?.length) ? h("div", { class: "list-files" }, (st.tail || []).map((l) => h("div", null, l)), st.running ? h("div", null, "Working") : h("div", null, `Finished with code ${st.code}`)) : null,
        ].filter(Boolean),
      );
    };
    const runNow = async () => {
      try {
        const st = await api("POST", "/api/radar/run");
        drawRun(st);
        pollRun();
      } catch (e) {
        toast(e.message, "error");
        drawRun(null);
        runBox.appendChild(h("p", { class: "err small" }, e.message));
      }
    };
    const pollRun = () => {
      clearInterval(runTimer);
      runTimer = setInterval(async () => {
        const st = await get("/api/radar/run-status").catch(() => null);
        if (!st) return;
        if (!st.running) {
          clearInterval(runTimer);
          data = await get("/api/radar");
          toast(st.code === 0 ? "Radar run finished" : `Radar run ended with code ${st.code}`, st.code === 0 ? "ok" : "error");
        }
        drawRun(st);
      }, 1500);
    };
    drawRun(data.run);
    if (data.run?.running) pollRun();
  }

  draw();
  return () => clearInterval(runTimer);
}
