// Shared helpers: time stamps, JSON files, safe paths, HTTP replies.
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import crypto from "node:crypto";
import { spawnSync } from "node:child_process";

export class HttpError extends Error {
  constructor(status, message, extra) {
    super(message);
    this.status = status;
    this.extra = extra || null;
  }
}

const pad = (n, w = 2) => String(n).padStart(w, "0");

// Every time in CrewCut files is your computer's local time with its offset (reference/formats.md).
export const TZ_OFFSET_MIN = -new Date().getTimezoneOffset();
const localShift = (d) => new Date(d.getTime() + TZ_OFFSET_MIN * 60000); // read with getUTC*

// ISO 8601 with the local offset, e.g. 2026-11-27T10:15:00+04:00
export function isoNow(d = new Date()) {
  const q = localShift(d);
  const a = Math.abs(TZ_OFFSET_MIN);
  return (
    `${q.getUTCFullYear()}-${pad(q.getUTCMonth() + 1)}-${pad(q.getUTCDate())}` +
    `T${pad(q.getUTCHours())}:${pad(q.getUTCMinutes())}:${pad(q.getUTCSeconds())}` +
    `${TZ_OFFSET_MIN >= 0 ? "+" : "-"}${pad(Math.floor(a / 60))}:${pad(a % 60)}`
  );
}

// yyyymmddThhmmss (local time)
export function stamp(d = new Date()) {
  const q = localShift(d);
  return (
    `${q.getUTCFullYear()}${pad(q.getUTCMonth() + 1)}${pad(q.getUTCDate())}` +
    `T${pad(q.getUTCHours())}${pad(q.getUTCMinutes())}${pad(q.getUTCSeconds())}`
  );
}

export function today(d = new Date()) {
  const q = localShift(d);
  return `${q.getUTCFullYear()}-${pad(q.getUTCMonth() + 1)}-${pad(q.getUTCDate())}`;
}

export function rid(bytes = 2) {
  return crypto.randomBytes(bytes).toString("hex");
}

export function slugify(s) {
  return (
    String(s || "")
      .normalize("NFKD")
      .replace(/[̀-ͯ]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 80) || "untitled"
  );
}

export function fileSafe(s) {
  return String(s || "Untitled")
    .replace(/[<>:"/\\|?*\x00-\x1f]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/[. ]+$/g, "") || "Untitled";
}

export function exists(p) {
  try {
    fs.accessSync(p);
    return true;
  } catch {
    return false;
  }
}

export function readJson(p, fallback = null) {
  try {
    let txt = fs.readFileSync(p, "utf8");
    if (txt.charCodeAt(0) === 0xfeff) txt = txt.slice(1);
    return JSON.parse(txt);
  } catch {
    return fallback;
  }
}

// Atomic-ish JSON write: temp file then rename (rename replaces on Windows too).
export function writeJson(p, obj) {
  fs.mkdirSync(path.dirname(p), { recursive: true });
  const tmp = `${p}.${process.pid}.${rid(3)}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(obj, null, 2) + "\n", "utf8");
  for (let i = 0; i < 5; i++) {
    try {
      fs.renameSync(tmp, p);
      return;
    } catch (e) {
      if (i === 4) {
        try { fs.unlinkSync(tmp); } catch {}
        throw e;
      }
      const until = Date.now() + 40;
      while (Date.now() < until) { /* brief spin while another writer holds the file */ }
    }
  }
}

export function readJsonl(p) {
  let txt = "";
  try {
    txt = fs.readFileSync(p, "utf8");
  } catch {
    return [];
  }
  const out = [];
  for (const line of txt.split(/\r?\n/)) {
    const s = line.trim();
    if (!s) continue;
    try {
      out.push(JSON.parse(s));
    } catch {
      /* skip a broken line */
    }
  }
  return out;
}

export function appendJsonl(p, obj) {
  fs.mkdirSync(path.dirname(p), { recursive: true });
  let prefix = "";
  try {
    const st = fs.statSync(p);
    if (st.size > 0) {
      const fd = fs.openSync(p, "r");
      const b = Buffer.alloc(1);
      fs.readSync(fd, b, 0, 1, st.size - 1);
      fs.closeSync(fd);
      if (b[0] !== 0x0a) prefix = "\n";
    }
  } catch {}
  fs.appendFileSync(p, prefix + JSON.stringify(obj) + "\n", "utf8");
}

const norm = (p) => (process.platform === "win32" ? path.resolve(p).toLowerCase() : path.resolve(p));

export function isInside(child, parent) {
  const c = norm(child);
  const r = norm(parent);
  if (c === r) return true;
  const rel = path.relative(r, c);
  return !!rel && !rel.startsWith("..") && !path.isAbsolute(rel);
}

// Join a URL-ish relative path onto a base dir and refuse anything that escapes it.
export function safeJoin(base, rel) {
  let decoded = String(rel || "");
  if (decoded.includes("\0")) throw new HttpError(400, "Bad path");
  decoded = decoded.replace(/\\/g, "/").replace(/^\/+/, "");
  const target = path.resolve(base, decoded);
  if (!isInside(target, base)) throw new HttpError(403, "Path outside the allowed folder");
  // Also refuse a link or junction that points outside.
  try {
    const real = fs.realpathSync.native(target);
    const realBase = fs.realpathSync.native(base);
    if (!isInside(real, realBase)) throw new HttpError(403, "Path outside the allowed folder");
  } catch (e) {
    if (e instanceof HttpError) throw e;
  }
  return target;
}

export function readBody(req, limit = 25 * 1024 * 1024) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on("data", (c) => {
      size += c.length;
      if (size > limit) {
        reject(new HttpError(413, "Request body too large"));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

export async function readJsonBody(req, limit) {
  const buf = await readBody(req, limit);
  if (!buf.length) return {};
  try {
    return JSON.parse(buf.toString("utf8"));
  } catch {
    throw new HttpError(400, "Body is not valid JSON");
  }
}

export const NO_CACHE = {
  "Cache-Control": "no-store, no-cache, must-revalidate",
  Pragma: "no-cache",
  Expires: "0",
};

export function sendJson(res, status, obj) {
  const body = Buffer.from(JSON.stringify(obj));
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": body.length,
    ...NO_CACHE,
  });
  res.end(body);
}

export function sendText(res, status, text, type = "text/plain; charset=utf-8") {
  const body = Buffer.from(String(text));
  res.writeHead(status, { "Content-Type": type, "Content-Length": body.length, ...NO_CACHE });
  res.end(body);
}

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".htm": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".jsonl": "application/x-ndjson; charset=utf-8",
  ".md": "text/markdown; charset=utf-8",
  ".txt": "text/plain; charset=utf-8",
  ".log": "text/plain; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".gif": "image/gif",
  ".webp": "image/webp",
  ".avif": "image/avif",
  ".ico": "image/x-icon",
  ".mp4": "video/mp4",
  ".m4v": "video/mp4",
  ".mov": "video/quicktime",
  ".webm": "video/webm",
  ".mkv": "video/x-matroska",
  ".mp3": "audio/mpeg",
  ".wav": "audio/wav",
  ".m4a": "audio/mp4",
  ".aac": "audio/aac",
  ".ogg": "audio/ogg",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
  ".ttf": "font/ttf",
  ".otf": "font/otf",
};

export function mimeFor(p) {
  return MIME[path.extname(p).toLowerCase()] || "application/octet-stream";
}

export function humanBytes(n) {
  if (!Number.isFinite(n)) return "0 B";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let v = n;
  while (v >= 1000 && i < u.length - 1) {
    v /= 1000;
    i++;
  }
  return `${v >= 100 || i === 0 ? Math.round(v) : v.toFixed(1)} ${u[i]}`;
}

export async function listDir(p) {
  try {
    return await fsp.readdir(p, { withFileTypes: true });
  } catch {
    return [];
  }
}

// Stop a process and everything it started. Windows: taskkill /T. Elsewhere the child must have been spawned with
// { detached: true } (its own process group), so the whole group gets the signal; the single pid is the fallback.
export function killTree(pid) {
  if (!pid) return;
  if (process.platform === "win32") {
    try {
      spawnSync("taskkill", ["/PID", String(pid), "/T", "/F"], { windowsHide: true, stdio: "ignore" });
    } catch {}
    return;
  }
  try {
    process.kill(-pid, "SIGTERM");
  } catch {
    try { process.kill(pid, "SIGTERM"); } catch {}
  }
}

// Spawn options that make killTree work on every system.
export const TREE_SPAWN = process.platform === "win32" ? { windowsHide: true } : { detached: true };

// Quote one argument for a shell command line (cmd.exe on Windows, sh elsewhere).
export function shellQuote(s) {
  s = String(s);
  if (process.platform === "win32") return `"${s.replace(/"/g, '""')}"`;
  return `'${s.replace(/'/g, "'\\''")}'`;
}
