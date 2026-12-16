// CrewCut Studio: local server for the crewcut skill. Node built-ins only.
// Port: --port N, else CREWCUT_PORT, else config.json studio_port, else 4777. Listens on 127.0.0.1 only.
// Claude and the studio talk only through files (reference/formats.md).
import http from "node:http";
import path from "node:path";
import { HOME, ENGINE, PUBLIC_DIR, HF_VERSION, DEFAULT_PORT, ensureHome, loadConfig, saveConfig, engineVersion, UPDATE_CHECK_OPTIONS } from "./lib/config.mjs";
import { HttpError, sendJson, safeJoin, readJsonBody, writeJson } from "./lib/util.mjs";
import { serveFile } from "./lib/static.mjs";
import { sseHandler, pendingInboxCount } from "./lib/events.mjs";
import {
  listProjects,
  getProjectView,
  readProject,
  projectDir,
  readNotes,
  putNotes,
  deleteDraft,
  submitNotes,
  approveNote,
  approveEdit,
  saveSnap,
  readMessages,
  postMessage,
  STATUS_COLOURS,
} from "./lib/projects.mjs";
import { listStyles, styleFile, listLooks, getLook, listScripts, getScript, createScript, saveScript, getChangelog } from "./lib/library.mjs";
import { ensurePreview, previewStatus, proxyPreview, installPlayer, reapOrphans, stopAllPreviews, setStudioPort } from "./lib/hfpreview.mjs";
import { startRender, renderStatus, stopAllRenders } from "./lib/render.mjs";
import { getRadar, putRadarConfig, updateBacklog, startRadarRun, runStatus, ensureRadarFiles } from "./lib/radar.mjs";
import { storageReport, cleanStorage } from "./lib/storage.mjs";

const routes = [];
const route = (method, pattern, handler) => {
  const keys = [];
  const re = new RegExp(
    "^" +
      pattern.replace(/\/:([a-zA-Z]+)(\*)?/g, (_m, k, star) => {
        keys.push(k);
        return star ? "/(.*)" : "/([^/]+)";
      }) +
      "/?$",
  );
  routes.push({ method, re, keys, handler });
};

const dec = (s) => {
  try {
    return decodeURIComponent(s);
  } catch {
    throw new HttpError(400, "Bad URL encoding");
  }
};

// ---------- API ----------
route("GET", "/api/state", () => {
  const config = loadConfig();
  const projects = listProjects();
  return {
    app: "CrewCut Studio",
    config,
    engine_version: engineVersion(),
    home: HOME,
    engine: ENGINE,
    status_colours: STATUS_COLOURS,
    counts: {
      styles: listStyles().length,
      looks: listLooks().length,
      scripts: listScripts().length,
      projects: projects.length,
      in_review: projects.filter((p) => p.status === "in_review").length,
      inbox_pending: pendingInboxCount(),
    },
  };
});

route("GET", "/api/config", () => ({ config: loadConfig(), engine_version: engineVersion(), home: HOME, update_check_options: UPDATE_CHECK_OPTIONS }));
route("PUT", "/api/config", async (req) => ({ config: saveConfig(await readJsonBody(req)) }));

route("GET", "/api/library", () => ({ styles: listStyles() }));
route("GET", "/api/looks", () => ({ looks: listLooks() }));
route("GET", "/api/looks/:id", (_req, p) => getLook(p.id));

route("GET", "/api/scripts", () => ({ scripts: listScripts() }));
route("GET", "/api/scripts/:slug", (_req, p) => ({ slug: p.slug, text: getScript(p.slug) }));
route("POST", "/api/scripts", async (req) => createScript(await readJsonBody(req)));
route("PUT", "/api/scripts/:slug", async (req, p) => {
  const b = await readJsonBody(req);
  return saveScript(p.slug, b.text);
});

route("GET", "/api/projects", () => ({ projects: listProjects() }));
route("GET", "/api/projects/:id", (_req, p) => ({ ...getProjectView(p.id), render: renderStatus(p.id) }));
route("GET", "/api/projects/:id/notes", (_req, p) => {
  const dir = projectDir(p.id);
  const n = readNotes(dir);
  return { project: n.project || p.id, notes: n.notes };
});
route("PUT", "/api/projects/:id/notes", async (req, p) => {
  const r = putNotes(p.id, await readJsonBody(req));
  return { project: p.id, saved: r.saved, skipped: r.skipped, removed: r.removed, notes: r.notes };
});
route("DELETE", "/api/projects/:id/notes/:noteId", (_req, p) => {
  const r = deleteDraft(p.id, p.noteId);
  return { project: p.id, removed: r.removed, notes: r.notes };
});
route("POST", "/api/projects/:id/submit", (_req, p) => submitNotes(p.id));
route("POST", "/api/projects/:id/notes/:noteId/approve", (_req, p) => ({ note: approveNote(p.id, p.noteId) }));
route("POST", "/api/projects/:id/approve", (_req, p) => approveEdit(p.id));
route("POST", "/api/projects/:id/snap/:noteId", async (req, p) => saveSnap(p.id, p.noteId, await readJsonBody(req, 40 * 1024 * 1024)));
route("GET", "/api/projects/:id/messages", (_req, p) => ({ messages: readMessages(p.id) }));
route("POST", "/api/projects/:id/messages", async (req, p) => postMessage(p.id, (await readJsonBody(req)).text));

const previewKey = (id, url) => {
  const hook = url.searchParams.get("hook");
  return hook && hook !== "A" ? `${id}~${hook}` : id;
};
route("GET", "/api/projects/:id/preview", (req, p, url) => previewStatus(previewKey(p.id, url)));
route("POST", "/api/projects/:id/preview", async (req, p, url) => {
  const key = previewKey(p.id, url);
  await ensurePreview(key);
  return previewStatus(key);
});

route("POST", "/api/projects/:id/render", async (req, p) => startRender(p.id, await readJsonBody(req)));
route("GET", "/api/projects/:id/render-status", (_req, p) => renderStatus(p.id));

route("GET", "/api/radar", () => getRadar());
route("PUT", "/api/radar/config", async (req) => ({ config: putRadarConfig(await readJsonBody(req)) }));
route("POST", "/api/radar/backlog/:itemId", async (req, p) => updateBacklog(p.itemId, await readJsonBody(req)));
route("POST", "/api/radar/run", () => startRadarRun());
route("GET", "/api/radar/run-status", () => runStatus());

route("GET", "/api/changelog", () => getChangelog());

route("GET", "/api/storage", () => storageReport());
route("POST", "/api/storage/clean", async (req) => {
  const b = await readJsonBody(req);
  return cleanStorage(b.scope, b.level, { dryRun: !!(b.dry_run || b.dryRun) });
});

// ---------- server ----------
function allowedHost(req, port) {
  const h = String(req.headers.host || "").toLowerCase();
  return h === `127.0.0.1:${port}` || h === `localhost:${port}` || h === "127.0.0.1" || h === "localhost";
}

async function handle(req, res, port) {
  const url = new URL(req.url, `http://127.0.0.1:${port}`);
  const pathname = url.pathname;
  if (!allowedHost(req, port)) throw new HttpError(403, "Unknown host");

  if (pathname === "/api/events") return sseHandler(req, res);

  // Live preview proxy: /hfc/<key>/<rest>
  let m = /^\/hfc\/([^/]+)\/(.*)$/.exec(pathname);
  if (m) {
    const key = dec(m[1]);
    if (!/^[a-z0-9][a-z0-9._-]*(~[A-Za-z0-9_-]+)?$/i.test(key)) throw new HttpError(400, "Bad preview key");
    return proxyPreview(req, res, key, m[2], url.search);
  }
  if (/^\/hfc\/[^/]+$/.test(pathname)) {
    res.writeHead(302, { Location: `${pathname}/index.html` });
    return res.end();
  }

  // Project files: /media/<id>/<path>
  m = /^\/media\/([^/]+)\/(.+)$/.exec(pathname);
  if (m && (req.method === "GET" || req.method === "HEAD")) {
    const dir = projectDir(dec(m[1]));
    return serveFile(req, res, safeJoin(dir, dec(m[2])));
  }

  // Style files: /lib/<folder>/<file>
  m = /^\/lib\/([^/]+)\/(.+)$/.exec(pathname);
  if (m && (req.method === "GET" || req.method === "HEAD")) return serveFile(req, res, styleFile(dec(m[1]), dec(m[2])));

  if (pathname.startsWith("/api/")) {
    for (const r of routes) {
      if (r.method !== req.method) continue;
      const mm = r.re.exec(pathname);
      if (!mm) continue;
      const params = {};
      r.keys.forEach((k, i) => (params[k] = dec(mm[i + 1])));
      const out = await r.handler(req, params, url);
      return sendJson(res, 200, out ?? { ok: true });
    }
    const any = routes.some((r) => r.re.test(pathname));
    throw new HttpError(any ? 405 : 404, any ? "Method not allowed" : "No such API endpoint");
  }

  // App files (public/)
  if (req.method !== "GET" && req.method !== "HEAD") throw new HttpError(405, "Method not allowed");
  const rel = pathname === "/" ? "index.html" : dec(pathname.slice(1));
  return serveFile(req, res, safeJoin(PUBLIC_DIR, rel));
}

function resetStuckRenders() {
  for (const p of listProjects()) {
    if (p.status !== "rendering") continue;
    try {
      const { dir, project } = readProject(p.id);
      project.status = "approved";
      writeJson(path.join(dir, "project.json"), project);
    } catch {}
  }
}

// --port N or --port=N on the command line.
function portFromArgs() {
  const a = process.argv.slice(2);
  for (let i = 0; i < a.length; i++) {
    const m = /^--port(?:=(\d+))?$/.exec(a[i]);
    if (!m) continue;
    const n = Number(m[1] ?? a[i + 1]);
    if (Number.isInteger(n) && n >= 1024 && n <= 65535) return n;
    console.error(`Ignoring --port: it must be a number from 1024 to 65535`);
  }
  return 0;
}

async function main() {
  const config = ensureHome();
  engineVersion();
  ensureRadarFiles();
  const player = installPlayer(PUBLIC_DIR);
  const port = portFromArgs() || Number(process.env.CREWCUT_PORT) || Number(config.studio_port) || DEFAULT_PORT;
  setStudioPort(port);
  await reapOrphans();
  resetStuckRenders();

  const server = http.createServer((req, res) => {
    handle(req, res, port).catch((e) => {
      const status = e instanceof HttpError ? e.status : 500;
      if (status === 500) console.error(`[${new Date().toISOString()}] ${req.method} ${req.url}\n`, e);
      if (res.headersSent) {
        try {
          res.end();
        } catch {}
        return;
      }
      sendJson(res, status, { error: e.message || String(e), ...(e.extra ? { detail: e.extra } : {}) });
    });
  });
  server.keepAliveTimeout = 5000;
  server.on("error", (e) => {
    if (e.code === "EADDRINUSE") {
      console.log(`CrewCut Studio: port ${port} is already in use (the studio may already be running): http://127.0.0.1:${port}/`);
      process.exit(0);
    }
    console.error(e);
    process.exit(1);
  });
  server.listen(port, "127.0.0.1", () => {
    console.log(`CrewCut Studio running: http://127.0.0.1:${port}/`);
    console.log(`HOME ${HOME}`);
    console.log(`ENGINE ${ENGINE}`);
    console.log(`Projects ${config.projects_root}`);
    console.log(player.ok ? `Player ${player.copied ? "copied from " + player.source : "kept at " + player.dest}` : `Player NOT found in the npx cache (hyperframes ${HF_VERSION})`);
    console.log(`PID ${process.pid}`);
  });

  let closing = false;
  const shutdown = () => {
    if (closing) return;
    closing = true;
    stopAllRenders();
    stopAllPreviews();
  };
  process.on("exit", shutdown);
  for (const sig of ["SIGINT", "SIGTERM", "SIGBREAK", "SIGHUP"]) {
    process.on(sig, () => {
      shutdown();
      process.exit(0);
    });
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
