// Studio -> Claude events (HOME/inbox) and studio -> browser events (SSE).
import fs from "node:fs";
import path from "node:path";
import { HOME } from "./config.mjs";
import { isoNow, stamp, writeJson, exists } from "./util.mjs";

// HOME/inbox/<yyyymmddThhmmss>-<project>-<kind>.json. A clash in the same second moves the stamp on by a second.
export function writeInboxEvent(project, kind, fields = {}) {
  const dir = path.join(HOME, "inbox");
  fs.mkdirSync(dir, { recursive: true });
  let d = new Date();
  let file;
  for (let i = 0; i < 120; i++) {
    file = path.join(dir, `${stamp(d)}-${project}-${kind}.json`);
    if (!exists(file) && !exists(path.join(dir, "done", path.basename(file)))) break;
    d = new Date(d.getTime() + 1000);
  }
  const ev = { at: isoNow(), project, kind, ...fields };
  writeJson(file, ev);
  broadcast({ type: "inbox", project, kind });
  return { file, event: ev };
}

export function pendingInboxCount() {
  try {
    return fs
      .readdirSync(path.join(HOME, "inbox"), { withFileTypes: true })
      .filter((e) => e.isFile() && e.name.toLowerCase().endsWith(".json")).length;
  } catch {
    return 0;
  }
}

// ---- Server-sent events ----
const clients = new Set();

export function sseHandler(req, res) {
  res.writeHead(200, {
    "Content-Type": "text/event-stream; charset=utf-8",
    "Cache-Control": "no-store",
    Connection: "keep-alive",
    "X-Accel-Buffering": "no",
  });
  res.write(`retry: 2000\n\n`);
  res.write(`data: ${JSON.stringify({ type: "hello", at: isoNow() })}\n\n`);
  const c = { res };
  clients.add(c);
  const hb = setInterval(() => {
    try {
      res.write(`: ping\n\n`);
    } catch {}
  }, 20000);
  req.on("close", () => {
    clearInterval(hb);
    clients.delete(c);
  });
}

export function broadcast(obj) {
  const line = `data: ${JSON.stringify(obj)}\n\n`;
  for (const c of clients) {
    try {
      c.res.write(line);
    } catch {
      clients.delete(c);
    }
  }
}
