// Trend Radar: config, latest run, backlog, calendar, my posts, and running tools/radar.py.
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { HOME, ENGINE, PYTHON } from "./config.mjs";
import { HttpError, readJson, writeJson, isoNow, exists } from "./util.mjs";

const R = (f) => path.join(HOME, "radar", f);

export function defaultRadarConfig() {
  return {
    niche: "",
    handles: { tiktok: [], youtube: [], instagram: [] },
    mine: { tiktok: null, youtube: null, instagram: null },
    min_outlier: 3.0,
    lookback_days: 7,
    per_handle: 30,
    every_hours: 12,
    cookies_file: null,
    notify: { toast: true, discord_webhook: null },
  };
}

let run = null; // { running, started, finished, code, tail[] }

export function getRadar() {
  const configExists = exists(R("config.json"));
  const config = { ...defaultRadarConfig(), ...(readJson(R("config.json"), {}) || {}) };
  const latest = readJson(R("latest.json"), null);
  const backlog = readJson(R("backlog.json"), { items: [] }) || { items: [] };
  const calendar = readJson(R("calendar.json"), { plan: [] }) || { plan: [] };
  const mine = readJson(R("mine.json"), null);
  let items = [];
  if (latest && Array.isArray(latest.items)) {
    const minO = Number(config.min_outlier) || 0;
    const maxAge = (Number(config.lookback_days) || 7) * 24;
    items = latest.items
      .filter((i) => (Number(i.outlier) || 0) >= minO && (i.age_h == null || Number(i.age_h) <= maxAge))
      .sort((a, b) => (Number(b.views_per_h) || 0) - (Number(a.views_per_h) || 0));
  }
  const status = new Map((backlog.items || []).map((b) => [b.id, b]));
  return {
    config,
    config_exists: configExists,
    latest: latest ? { ...latest, items: items.map((i) => ({ ...i, backlog: status.get(i.id) || null })) } : null,
    backlog,
    calendar,
    mine,
    last_run: latest ? { run_at: latest.run_at || null, took_s: latest.took_s ?? null, errors: latest.errors || [] } : null,
    tool: exists(path.join(ENGINE, "tools", "radar.py")),
    run: runStatus(),
  };
}

const lines = (v) =>
  (Array.isArray(v) ? v : String(v || "").split(/\r?\n|,/))
    .map((s) => String(s).trim())
    .filter(Boolean);

export function putRadarConfig(body) {
  const cur = { ...defaultRadarConfig(), ...(readJson(R("config.json"), {}) || {}) };
  const next = { ...cur };
  if ("niche" in body) next.niche = String(body.niche || "").slice(0, 300);
  if (body.handles) {
    next.handles = { ...cur.handles };
    for (const k of Object.keys(body.handles)) next.handles[k] = lines(body.handles[k]);
  }
  if (body.mine) {
    next.mine = { ...cur.mine };
    for (const k of Object.keys(body.mine)) {
      const v = String(body.mine[k] ?? "").trim();
      next.mine[k] = v || null;
    }
  }
  const numField = (k, min, max) => {
    if (!(k in body)) return;
    const n = Number(body[k]);
    if (!Number.isFinite(n) || n < min || n > max) throw new HttpError(400, `${k} must be ${min} to ${max}`);
    next[k] = n;
  };
  numField("min_outlier", 1, 1000);
  numField("lookback_days", 1, 90);
  numField("per_handle", 1, 200);
  numField("every_hours", 1, 168);
  if ("cookies_file" in body) next.cookies_file = String(body.cookies_file || "").trim() || null;
  if (body.notify) next.notify = { ...cur.notify, ...body.notify };
  writeJson(R("config.json"), next);
  return next;
}

// Change a backlog item's status / date and keep calendar.json in step.
export function updateBacklog(itemId, body) {
  const STATUSES = ["new", "planned", "remaking", "remade", "skipped"];
  const backlog = readJson(R("backlog.json"), { items: [] }) || { items: [] };
  backlog.items = Array.isArray(backlog.items) ? backlog.items : [];
  let item = backlog.items.find((b) => b.id === itemId);
  if (!item) {
    const latest = readJson(R("latest.json"), null);
    const src = latest?.items?.find((i) => i.id === itemId);
    if (!src) throw new HttpError(404, `No radar item ${itemId}`);
    item = { ...src, status: "new", planned_for: null, remake_project: null, added: isoNow() };
    backlog.items.push(item);
  }
  if (body.status != null) {
    if (!STATUSES.includes(body.status)) throw new HttpError(400, `status must be one of ${STATUSES.join(", ")}`);
    item.status = body.status;
  }
  if ("planned_for" in body) {
    const d = body.planned_for ? String(body.planned_for) : null;
    if (d && !/^\d{4}-\d{2}-\d{2}$/.test(d)) throw new HttpError(400, "planned_for must be YYYY-MM-DD");
    item.planned_for = d;
  }
  if ("remake_project" in body) item.remake_project = body.remake_project || null;
  const calendar = readJson(R("calendar.json"), { plan: [] }) || { plan: [] };
  calendar.plan = Array.isArray(calendar.plan) ? calendar.plan : [];
  let entry = calendar.plan.find((p) => p.item === itemId);
  if (body.posted === true) {
    if (!entry) {
      entry = { date: item.planned_for || isoNow().slice(0, 10), item: itemId, slot: body.slot || null, status: "posted" };
      calendar.plan.push(entry);
    }
    entry.status = "posted";
    if (["planned", "remaking", "new"].includes(item.status)) item.status = "remade";
  } else if (["planned", "remaking", "remade"].includes(item.status) && item.planned_for) {
    if (!entry) {
      entry = { date: item.planned_for, item: itemId, slot: body.slot ?? null, status: "planned" };
      calendar.plan.push(entry);
    }
    entry.date = item.planned_for;
    if ("slot" in body) entry.slot = body.slot || null;
    if (body.posted === false) entry.status = "planned";
  } else if (item.status === "skipped" || item.status === "new" || !item.planned_for) {
    if (entry && entry.status !== "posted") calendar.plan = calendar.plan.filter((p) => p !== entry);
  }
  calendar.plan.sort((a, b) => String(a.date).localeCompare(String(b.date)));
  writeJson(R("backlog.json"), backlog);
  writeJson(R("calendar.json"), calendar);
  return { item, calendar };
}

export function runStatus() {
  if (!run) return { running: false };
  return {
    running: run.running,
    started: run.started,
    finished: run.finished || null,
    code: run.code ?? null,
    tail: run.tail.slice(-30),
    result: run.result || null,
  };
}

// The JSON result radar.py prints on stdout with --json, boiled down for the Setup tab.
function summarise(stdout) {
  try {
    const j = JSON.parse(stdout);
    const r = j.run || {};
    return {
      ok: j.ok !== false,
      config_created: !!j.config_created,
      run_at: r.run_at || null,
      took_s: r.took_s ?? null,
      items: Array.isArray(r.items) ? r.items.length : null,
      errors: Array.isArray(r.errors) ? r.errors : [],
      error: j.error || null,
    };
  } catch {
    return null;
  }
}

export function startRadarRun() {
  const script = path.join(ENGINE, "tools", "radar.py");
  if (!exists(script)) throw new HttpError(501, `The radar tool is not installed yet (${script} is missing). Ask Claude to set up the Trend Radar.`);
  if (run && run.running) throw new HttpError(409, "A radar run is already going");
  run = { running: true, started: isoNow(), tail: [], result: null };
  const cur = run;
  // --json: progress lines on stderr (shown live), one JSON result on stdout.
  const proc = spawn(PYTHON, [script, "run", "--home", HOME, "--json"], {
    cwd: path.dirname(script),
    windowsHide: true,
    stdio: ["ignore", "pipe", "pipe"],
    env: { ...process.env, PYTHONIOENCODING: "utf-8", PYTHONUNBUFFERED: "1" },
  });
  const push = (b) => {
    for (const l of String(b).split(/\r?\n/)) {
      if (!l.trim()) continue;
      cur.tail.push(l.slice(0, 400));
      if (cur.tail.length > 200) cur.tail.shift();
    }
  };
  let stdout = "";
  proc.stdout.on("data", (b) => {
    if (stdout.length < 20 * 1024 * 1024) stdout += String(b);
  });
  proc.stderr.on("data", push);
  proc.on("error", (e) => {
    push(`Could not start ${PYTHON}: ${e.message}`);
  });
  proc.on("exit", (code) => {
    cur.result = summarise(stdout);
    if (!cur.result && stdout.trim()) push(stdout.trim().slice(-400));
    cur.running = false;
    cur.code = code;
    cur.finished = isoNow();
  });
  return runStatus();
}

// Make sure the file exists so the Setup form has something to show.
export function ensureRadarFiles() {
  fs.mkdirSync(path.join(HOME, "radar", "runs"), { recursive: true });
}
