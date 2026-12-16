// Live HyperFrames preview: one `hyperframes play` per project (or hook), a reverse proxy at /hfc/<key>/,
// and hot reload over SSE when files in the edit folder change.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import http from "node:http";
import net from "node:net";
import { spawn, execFileSync } from "node:child_process";
import { HF_ENV, hfCommand, hfCachedDir, NPM_FAILURE } from "./config.mjs";
import { hookDir } from "./projects.mjs";
import { broadcast } from "./events.mjs";
import { HttpError, NO_CACHE, exists, killTree, TREE_SPAWN, shellQuote } from "./util.mjs";

const PORT_MIN = 3100;
const PORT_MAX = 3199;
const previews = new Map(); // key -> { key, id, hook, dir, port, proc, ready, readyPromise, log[], watcher }
// One state file per studio port, so two studios never stop each other's previews.
let STATE_FILE = path.join(os.tmpdir(), "crewcut-studio-previews-4777.json");
export function setStudioPort(port) {
  STATE_FILE = path.join(os.tmpdir(), `crewcut-studio-previews-${port}.json`);
}

function saveState() {
  try {
    const list = [...previews.values()].map((p) => ({ port: p.port, pid: p.proc?.pid, dir: p.dir }));
    fs.writeFileSync(STATE_FILE, JSON.stringify(list), "utf8");
  } catch {}
}

function parseKey(key) {
  const i = key.indexOf("~");
  return i < 0 ? { id: key, hook: null } : { id: key.slice(0, i), hook: key.slice(i + 1) };
}

function probe(port, timeout = 800) {
  return new Promise((resolve) => {
    const req = http.get({ host: "127.0.0.1", port, path: "/", timeout }, (res) => {
      let body = "";
      res.setEncoding("utf8");
      res.on("data", (c) => {
        if (body.length < 4000) body += c;
      });
      res.on("end", () => resolve({ status: res.statusCode, body }));
    });
    req.on("timeout", () => {
      req.destroy();
      resolve(null);
    });
    req.on("error", () => resolve(null));
  });
}

function portFree(port) {
  return new Promise((resolve) => {
    const s = net.createServer();
    s.once("error", () => resolve(false));
    s.listen(port, "127.0.0.1", () => s.close(() => resolve(true)));
  });
}

async function freePort() {
  const used = new Set([...previews.values()].map((p) => p.port));
  for (let p = PORT_MIN; p <= PORT_MAX; p++) {
    if (used.has(p)) continue;
    if (!(await portFree(p))) continue;
    if (await probe(p, 300)) continue; // something answers on ::1 / localhost
    return p;
  }
  throw new HttpError(503, "No free preview port between 3100 and 3199");
}

// PIDs listening on a local TCP port (Windows: netstat; macOS and Linux: lsof when it is installed).
function listeners(port) {
  try {
    if (process.platform === "win32") {
      const out = execFileSync("netstat", ["-ano", "-p", "TCP"], { encoding: "utf8", windowsHide: true });
      const re = new RegExp(`(?:127\\.0\\.0\\.1|0\\.0\\.0\\.0|\\[::1\\]|\\[::\\]):${port}\\s+\\S+\\s+LISTENING\\s+(\\d+)`, "g");
      const pids = [];
      let m;
      while ((m = re.exec(out))) pids.push(Number(m[1]));
      return pids;
    }
    const out = execFileSync("lsof", ["-nP", `-iTCP:${port}`, "-sTCP:LISTEN", "-t"], { encoding: "utf8" });
    return out.split(/\s+/).filter(Boolean).map(Number).filter((n) => n > 0);
  } catch {
    return [];
  }
}

// On start, stop play servers a previous studio left behind (only ports that still serve a HyperFrames player).
export async function reapOrphans() {
  let list = [];
  try {
    list = JSON.parse(fs.readFileSync(STATE_FILE, "utf8"));
  } catch {
    return;
  }
  for (const o of list) {
    const r = await probe(o.port, 600);
    if (!r || !/hyperframes play|HyperFrames Player/i.test(r.body)) continue;
    for (const pid of listeners(o.port)) killTree(pid);
  }
  try {
    fs.unlinkSync(STATE_FILE);
  } catch {}
}

function watchDir(entry) {
  let timer = null;
  let last = "";
  try {
    entry.watcher = fs.watch(entry.dir, { recursive: true }, (_ev, file) => {
      const f = String(file || "").replace(/\\/g, "/");
      if (/(^|\/)(\.hyperframes|node_modules|renders|\.git)(\/|$)/.test(f) || /\.(tmp|log|swp)$|~$/.test(f)) return;
      last = f;
      clearTimeout(timer);
      timer = setTimeout(() => {
        broadcast({ type: "reload", key: entry.key, project: entry.id, hook: entry.hook || "A", file: last });
      }, 350);
    });
    entry.watcher.on("error", () => {});
  } catch {}
}

export async function ensurePreview(key) {
  const cur = previews.get(key);
  if (cur && !cur.exited) return cur.readyPromise;
  const { id, hook } = parseKey(key);
  const { dir } = hookDir(id, hook);
  if (!exists(path.join(dir, "index.html"))) throw new HttpError(404, `No index.html in ${dir}`);
  const port = await freePort();
  const entry = { key, id, hook, dir, port, ready: false, exited: false, log: [], startedAt: Date.now() };
  const push = (b) => {
    for (const line of String(b).split(/\r?\n/)) {
      if (!line.trim()) continue;
      entry.log.push(line);
      if (entry.log.length > 200) entry.log.shift();
    }
  };
  // --offline when the pinned version is cached; if npm cannot serve it from the cache, start once more online.
  let offline = !!hfCachedDir();
  const start = () => {
    const cmd = hfCommand(["play", shellQuote(dir), "--port", String(port), "--no-open"], offline);
    const proc = spawn(cmd, {
      cwd: dir,
      shell: true,
      ...TREE_SPAWN,
      stdio: ["ignore", "pipe", "pipe"],
      env: { ...process.env, ...HF_ENV },
    });
    entry.proc = proc;
    entry.exited = false;
    proc.stdout.on("data", push);
    proc.stderr.on("data", push);
    proc.on("exit", (code) => {
      if (entry.proc !== proc) return;
      if (offline && !entry.ready && code !== 0 && NPM_FAILURE.test(entry.log.join("\n"))) {
        offline = false;
        push("[the npx cache could not serve hyperframes; starting it online]");
        start();
        return;
      }
      entry.exited = true;
      entry.ready = false;
      push(`[play exited with code ${code}]`);
      try {
        entry.watcher?.close();
      } catch {}
      if (previews.get(key) === entry) previews.delete(key);
      saveState();
    });
  };
  start();
  previews.set(key, entry);
  saveState();
  entry.readyPromise = (async () => {
    const until = Date.now() + 90000;
    while (Date.now() < until) {
      if (entry.exited) throw new HttpError(502, `The preview stopped: ${entry.log.slice(-5).join(" | ")}`);
      const r = await probe(port, 800);
      if (r && r.status && r.status < 500) {
        entry.ready = true;
        watchDir(entry);
        return entry;
      }
      await new Promise((res) => setTimeout(res, 300));
    }
    killTree(entry.proc?.pid);
    throw new HttpError(504, "The preview did not start within 90 s");
  })();
  entry.readyPromise.catch(() => {});
  return entry.readyPromise;
}

export function previewStatus(key) {
  const p = previews.get(key);
  if (!p) return { key, running: false, ready: false };
  return { key, running: !p.exited, ready: p.ready, port: p.port, dir: p.dir, log: p.log.slice(-20) };
}

export function stopPreview(key) {
  const p = previews.get(key);
  if (!p) return false;
  killTree(p.proc?.pid);
  previews.delete(key);
  saveState();
  return true;
}

export function stopAllPreviews() {
  for (const p of previews.values()) {
    try {
      p.watcher?.close();
    } catch {}
    killTree(p.proc?.pid);
  }
  previews.clear();
  try {
    fs.unlinkSync(STATE_FILE);
  } catch {}
}

const HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-connection",
  "transfer-encoding",
  "upgrade",
  "te",
  "trailer",
  "host",
  "accept-encoding",
  "if-none-match",
  "if-modified-since",
  "cookie",
  "origin",
  "referer",
]);

// /hfc/<key>/<rest> -> http://127.0.0.1:<port>/composition/<rest>; /hfc/<key>/__hf/<x> -> /<x> (the injected runtime).
export async function proxyPreview(req, res, key, rest, search) {
  const entry = await ensurePreview(key);
  const upstreamPath = rest.startsWith("__hf/") ? `/${rest.slice(5)}` : `/composition/${rest}`;
  const headers = {};
  for (const [k, v] of Object.entries(req.headers)) if (!HOP.has(k.toLowerCase())) headers[k] = v;
  headers.host = `127.0.0.1:${entry.port}`;
  await new Promise((resolve) => {
    const up = http.request(
      { host: "127.0.0.1", port: entry.port, method: req.method, path: upstreamPath + (search || ""), headers },
      (ur) => {
        const type = String(ur.headers["content-type"] || "");
        const out = {};
        for (const [k, v] of Object.entries(ur.headers)) if (!HOP.has(k.toLowerCase())) out[k] = v;
        if (type.includes("text/html") && req.method !== "HEAD") {
          const chunks = [];
          ur.on("data", (c) => chunks.push(c));
          ur.on("end", () => {
            const prefix = `/hfc/${encodeURIComponent(key)}/__hf/`;
            const html = Buffer.concat(chunks)
              .toString("utf8")
              .replace(/(\s(?:src|href)\s*=\s*["'])\/(?!\/|hfc\/)/gi, `$1${prefix}`);
            const body = Buffer.from(html, "utf8");
            delete out.etag;
            delete out["content-encoding"];
            delete out["last-modified"];
            delete out["cache-control"];
            out["content-length"] = body.length;
            res.writeHead(ur.statusCode || 200, { ...out, ...NO_CACHE });
            res.end(body);
            resolve();
          });
          ur.on("error", () => {
            res.destroy();
            resolve();
          });
          return;
        }
        res.writeHead(ur.statusCode || 200, out);
        ur.pipe(res);
        ur.on("end", resolve);
        ur.on("error", resolve);
      },
    );
    up.on("error", (e) => {
      if (!res.headersSent) {
        res.writeHead(502, { "Content-Type": "text/plain; charset=utf-8" });
        res.end(`Preview proxy error: ${e.message}`);
      } else res.destroy();
      resolve();
    });
    req.on("aborted", () => up.destroy());
    if (req.method === "GET" || req.method === "HEAD") up.end();
    else req.pipe(up);
  });
}

// Copy the player web component from the npx cache (the copy whose package.json says HF_VERSION).
export function installPlayer(publicDir) {
  const dest = path.join(publicDir, "vendor", "hyperframes-player.js");
  const pkgDir = hfCachedDir();
  const src = pkgDir && path.join(pkgDir, "dist", "hyperframes-player.global.js");
  const found = src && exists(src) ? src : null;
  if (!found) return { ok: exists(dest), copied: false, source: null, dest };
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.copyFileSync(found, dest);
  return { ok: true, copied: true, source: found, dest };
}
