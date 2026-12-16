// HOME, ENGINE, config.json (shape from reference/formats.md) and the pinned HyperFrames command.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { readJson, writeJson, exists, HttpError } from "./util.mjs";

export const STUDIO_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const ENGINE = path.resolve(STUDIO_DIR, "..");
export const PUBLIC_DIR = path.join(STUDIO_DIR, "public");
const expandHome = (p) => (p && p.startsWith("~") ? path.join(os.homedir(), p.slice(1)) : p);
export const HOME = path.resolve(expandHome(process.env.CREWCUT_HOME) || path.join(os.homedir(), "CrewCut"));
export const HF_VERSION = (() => { try { return fs.readFileSync(new URL("../../HF_VERSION", import.meta.url), "utf8").trim() || "0.9.102"; } catch { return "0.9.102"; } })();
// The Python that runs tools/radar.py: the one `crew.py open` was started with, else the usual name per system.
export const PYTHON = process.env.CREWCUT_PYTHON || (process.platform === "win32" ? "python" : "python3");

export const ROUTES = ["live", "external"];
export const DEFAULT_PORT = 4777;

export function defaultConfig() {
  return {
    engine_version: "1.0.0",
    projects_root: path.join(HOME, "AI Edited Content"),
    studio_port: DEFAULT_PORT,
    route: "live",
    render_quality: "2k",
    fps: 30,
    update_check: "daily-ask",
    last_update_check: null,
  };
}

// "route" is "live" or "external"; an older object form ({ own: ... }) reads as its "own" value.
export function normaliseRoute(r) {
  if (r && typeof r === "object") r = r.own || r.default;
  return ROUTES.includes(r) ? r : "live";
}

export const HOME_DIRS = [
  "inbox",
  "inbox/done",
  "library/styles",
  "looks",
  "scripts",
  "research",
  "radar",
  "radar/runs",
  "queue",
];

export function ensureHome() {
  fs.mkdirSync(HOME, { recursive: true });
  for (const d of HOME_DIRS) fs.mkdirSync(path.join(HOME, d), { recursive: true });
  const cfgPath = path.join(HOME, "config.json");
  if (!exists(cfgPath)) {
    const cfg = defaultConfig();
    cfg.engine_version = engineVersion();
    writeJson(cfgPath, cfg);
  }
  const cfg = loadConfig();
  fs.mkdirSync(cfg.projects_root, { recursive: true });
  return cfg;
}

export function loadConfig() {
  const d = defaultConfig();
  const c = readJson(path.join(HOME, "config.json"), {}) || {};
  const out = { ...d, ...c };
  out.route = normaliseRoute(c.route ?? d.route);
  out.projects_root = path.resolve(expandHome(out.projects_root) || d.projects_root);
  return out;
}

const QUALITIES = ["draft", "1080p", "2k", "4k"];
const UPDATE_CHECKS = ["daily-ask", "weekly-ask", "ask", "never", "auto"];

// Merge a patch from the Settings page, validating every field it touches.
export function saveConfig(patch) {
  const cur = readJson(path.join(HOME, "config.json"), null) || defaultConfig();
  const next = { ...cur };
  if ("projects_root" in patch) {
    const p = String(patch.projects_root || "").trim();
    if (!p || !path.isAbsolute(expandHome(p))) throw new HttpError(400, "projects_root must be an absolute folder path");
    next.projects_root = expandHome(p);
  }
  if ("studio_port" in patch) {
    const n = Number(patch.studio_port);
    if (!Number.isInteger(n) || n < 1024 || n > 65535) throw new HttpError(400, "studio_port must be 1024 to 65535");
    next.studio_port = n;
  }
  if ("route" in patch) {
    if (!ROUTES.includes(patch.route)) throw new HttpError(400, `route must be ${ROUTES.join(" or ")}`);
    next.route = patch.route;
  }
  if ("render_quality" in patch) {
    if (!QUALITIES.includes(patch.render_quality)) throw new HttpError(400, "render_quality must be draft, 1080p, 2k or 4k");
    next.render_quality = patch.render_quality;
  }
  if ("fps" in patch) {
    const n = Number(patch.fps);
    if (!Number.isFinite(n) || n < 1 || n > 240) throw new HttpError(400, "fps must be 1 to 240");
    next.fps = n;
  }
  if ("update_check" in patch) {
    const v = String(patch.update_check);
    if (!UPDATE_CHECKS.includes(v)) throw new HttpError(400, `update_check must be one of ${UPDATE_CHECKS.join(", ")}`);
    next.update_check = v;
  }
  writeJson(path.join(HOME, "config.json"), next);
  if (next.projects_root) fs.mkdirSync(next.projects_root, { recursive: true });
  return loadConfig();
}

export function engineVersion() {
  const p = path.join(ENGINE, "VERSION");
  try {
    return fs.readFileSync(p, "utf8").trim() || "1.0.0";
  } catch {
    return "1.0.0";
  }
}

export const UPDATE_CHECK_OPTIONS = UPDATE_CHECKS;

// ---------- HyperFrames: npx -y hyperframes@<HF_VERSION>, --offline only when that version is cached ----------
function npmCacheDirs() {
  const out = [];
  const env = process.env.npm_config_cache || process.env.NPM_CONFIG_CACHE;
  if (env) out.push(env);
  if (process.platform === "win32") out.push(path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"), "npm-cache"));
  out.push(path.join(os.homedir(), ".npm"));
  return out;
}

// The hyperframes package folder for HF_VERSION in the npx cache, or null.
export function hfCachedDir() {
  for (const base of npmCacheDirs()) {
    const npx = path.join(base, "_npx");
    let entries = [];
    try {
      entries = fs.readdirSync(npx);
    } catch {
      continue;
    }
    for (const d of entries) {
      const pkgDir = path.join(npx, d, "node_modules", "hyperframes");
      try {
        if (JSON.parse(fs.readFileSync(path.join(pkgDir, "package.json"), "utf8")).version === HF_VERSION) return pkgDir;
      } catch {}
    }
  }
  return null;
}

// A shell command line for `npx [--offline] -y hyperframes@<v> <args...>` (args already quoted where needed).
export function hfCommand(args, offline = !!hfCachedDir()) {
  return ["npx", ...(offline ? ["--offline"] : []), "-y", `hyperframes@${HF_VERSION}`, ...args].join(" ");
}

// npm (not HyperFrames) failed: the offline cache could not serve the package, so the caller retries online once.
export const NPM_FAILURE = /ENOTCACHED|only-if-cached|npm (ERR!|error)/i;

export const HF_ENV = { HYPERFRAMES_TELEMETRY: "0", HYPERFRAMES_NO_TELEMETRY: "1", DO_NOT_TRACK: "1", NO_COLOR: "1" };
