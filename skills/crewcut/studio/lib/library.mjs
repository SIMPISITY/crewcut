// Style library, looks, scripts and the change log.
import fs from "node:fs";
import path from "node:path";
import { HOME, ENGINE } from "./config.mjs";
import { HttpError, readJson, readJsonl, exists, slugify, today, safeJoin } from "./util.mjs";

const homeStyles = () => path.join(HOME, "library", "styles");
const starterStyles = () => path.join(ENGINE, "starter-kit", "styles");
const homeLooks = () => path.join(HOME, "looks");
const starterLooks = () => path.join(ENGINE, "starter-kit", "looks");

function readStyleDir(base, origin) {
  const out = [];
  let entries = [];
  try {
    entries = fs.readdirSync(base, { withFileTypes: true });
  } catch {
    return out;
  }
  for (const e of entries) {
    if (!e.isDirectory()) continue;
    const dir = path.join(base, e.name);
    const s = readJson(path.join(dir, "style.json"), null);
    if (!s || typeof s !== "object") continue;
    const id = String(s.id || e.name);
    const files = s.files || {};
    const url = (f) => (f && exists(path.join(dir, f)) ? `/lib/${encodeURIComponent(e.name)}/${encodeURIComponent(f)}` : null);
    out.push({
      ...s,
      id,
      origin,
      folder: e.name,
      demo_url: url(files.demo || "demo.mp4"),
      thumb_url: url(files.thumb || "thumb.jpg"),
      block_url: url(files.block || "block.html"),
    });
  }
  return out;
}

export function listStyles() {
  const home = readStyleDir(homeStyles(), "home");
  const ids = new Set(home.map((s) => s.id));
  const starter = readStyleDir(starterStyles(), "starter").filter((s) => !ids.has(s.id));
  return [...home, ...starter].sort((a, b) => String(a.name || a.id).localeCompare(String(b.name || b.id)));
}

export function starterStyleCount() {
  return readStyleDir(starterStyles(), "starter").length;
}

// /lib/<folder>/<file>: HOME first, then the starter kit.
export function styleFile(folder, file) {
  if (!/^[^\\/]+$/.test(folder) || folder === "." || folder === "..") throw new HttpError(400, "Bad style folder");
  for (const base of [homeStyles(), starterStyles()]) {
    const dir = path.join(base, folder);
    if (!exists(path.join(dir, "style.json"))) continue;
    return safeJoin(dir, file);
  }
  throw new HttpError(404, "No such style file");
}

function readLookDir(base, origin) {
  const out = [];
  let entries = [];
  try {
    entries = fs.readdirSync(base, { withFileTypes: true });
  } catch {
    return out;
  }
  for (const e of entries) {
    if (!e.isDirectory()) continue;
    const s = readJson(path.join(base, e.name, "look.json"), null);
    if (!s || typeof s !== "object") continue;
    out.push({ ...s, id: String(s.id || e.name), origin });
  }
  return out;
}

export function listLooks() {
  const home = readLookDir(homeLooks(), "home");
  const ids = new Set(home.map((s) => s.id));
  const starter = readLookDir(starterLooks(), "starter").filter((s) => !ids.has(s.id));
  return [...home, ...starter]
    .map((s) => ({ ...s, style_count: Array.isArray(s.styles) ? s.styles.length : 0 }))
    .sort((a, b) => String(a.name || a.id).localeCompare(String(b.name || b.id)));
}

export function getLook(id) {
  const look = listLooks().find((s) => s.id === id);
  if (!look) throw new HttpError(404, `No look ${id}`);
  const styles = listStyles();
  const byId = new Map(styles.map((s) => [s.id, s]));
  const resolved = (look.styles || []).map((sid) => byId.get(sid) || { id: sid, name: sid, missing: true });
  return { ...look, style_objects: resolved };
}

// ---------- scripts ----------
const scriptsDir = () => path.join(HOME, "scripts");
export const SCRIPT_STATUSES = ["idea", "draft", "approved", "shot", "edited", "posted"];

function parseScalar(v) {
  let s = v.trim();
  if (!s) return null;
  if (s[0] === '"' || s[0] === "'") {
    const q = s[0];
    const end = s.indexOf(q, 1);
    if (end > 0) {
      const inner = s.slice(1, end);
      return q === '"' ? inner.replace(/\\"/g, '"').replace(/\\n/g, "\n") : inner.replace(/''/g, "'");
    }
  }
  const hash = s.search(/\s#/);
  if (hash >= 0) s = s.slice(0, hash).trim();
  if (s === "null" || s === "~" || s === "") return null;
  if (s === "true") return true;
  if (s === "false") return false;
  if (/^-?\d+(\.\d+)?$/.test(s)) return Number(s);
  return s;
}

export function parseFrontmatter(text) {
  const t = String(text || "").replace(/^﻿/, "");
  const m = /^---\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/.exec(t);
  if (!m) return { data: {}, body: t };
  const data = {};
  for (const line of m[1].split(/\r?\n/)) {
    const mm = /^([A-Za-z0-9_-]+)\s*:\s?(.*)$/.exec(line);
    if (mm) data[mm[1]] = parseScalar(mm[2]);
  }
  return { data, body: t.slice(m[0].length) };
}

export function listScripts() {
  let files = [];
  try {
    files = fs.readdirSync(scriptsDir()).filter((f) => f.toLowerCase().endsWith(".md"));
  } catch {}
  return files
    .map((f) => {
      const p = path.join(scriptsDir(), f);
      const text = fs.readFileSync(p, "utf8");
      const { data, body } = parseFrontmatter(text);
      const st = fs.statSync(p);
      return {
        slug: f.slice(0, -3),
        title: data.title || f.slice(0, -3),
        status: data.status || "idea",
        format: data.format || null,
        project: data.project ?? null,
        hook: data.hook ?? null,
        updated: data.updated || null,
        mtime: st.mtimeMs,
        words: body.split(/\s+/).filter(Boolean).length,
      };
    })
    .sort((a, b) => b.mtime - a.mtime);
}

function scriptPath(slug) {
  if (!/^[a-z0-9][a-z0-9-]{0,99}$/.test(slug)) throw new HttpError(400, "Bad script slug");
  return path.join(scriptsDir(), `${slug}.md`);
}

export function getScript(slug) {
  const p = scriptPath(slug);
  if (!exists(p)) throw new HttpError(404, `No script ${slug}`);
  return fs.readFileSync(p, "utf8");
}

const yamlString = (s) => `"${String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;

export function createScript(body) {
  const title = String(body?.title || "").trim();
  if (!title) throw new HttpError(400, "A script needs a title");
  const format = String(body?.format || "reel").trim() || "reel";
  let slug = slugify(title);
  let n = 2;
  while (exists(path.join(scriptsDir(), `${slug}.md`))) slug = `${slugify(title)}-${n++}`;
  const text =
    `---\n` +
    `title: ${title.replace(/\r?\n/g, " ")}\n` +
    `status: idea            # idea | draft | approved | shot | edited | posted\n` +
    `format: ${format}\n` +
    `project: null            # project id once it is edited\n` +
    `hook: ${body?.hook ? yamlString(body.hook) : '""'}\n` +
    `updated: ${today()}\n` +
    `---\n` +
    `The script, line by line.\n`;
  fs.mkdirSync(scriptsDir(), { recursive: true });
  fs.writeFileSync(path.join(scriptsDir(), `${slug}.md`), text, "utf8");
  return { slug, text };
}

export function saveScript(slug, text) {
  const p = scriptPath(slug);
  if (!exists(p)) throw new HttpError(404, `No script ${slug}`);
  if (typeof text !== "string") throw new HttpError(400, "Send the script text");
  // Keep `updated` in step with the save.
  let t = text;
  const m = /^---\r?\n([\s\S]*?)\r?\n---/.exec(t);
  if (m) {
    const fm = /(^|\n)updated:[^\n]*/.test(m[1])
      ? m[1].replace(/(^|\n)updated:[^\n]*/, `$1updated: ${today()}`)
      : `${m[1]}\nupdated: ${today()}`;
    t = t.replace(m[1], fm);
  }
  fs.writeFileSync(p, t, "utf8");
  return { slug, text: t };
}

// ---------- change log ----------
export function getChangelog() {
  const entries = readJsonl(path.join(HOME, "changelog.jsonl")).reverse();
  let engine = "";
  try {
    engine = fs.readFileSync(path.join(ENGINE, "CHANGELOG.md"), "utf8");
  } catch {}
  return { entries, engine };
}
