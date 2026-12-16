// Projects, review notes, messages and snaps (shapes from reference/formats.md).
import fs from "node:fs";
import path from "node:path";
import { loadConfig } from "./config.mjs";
import { writeInboxEvent } from "./events.mjs";
import {
  HttpError,
  isoNow,
  stamp,
  readJson,
  writeJson,
  readJsonl,
  appendJsonl,
  exists,
  safeJoin,
} from "./util.mjs";

export const STATUS_COLOURS = {
  draft: "#f08a24",
  submitted: "#8b5cf6",
  updated: "#3b82f6",
  approved: "#16a34a",
};

export function projectsRoot() {
  return loadConfig().projects_root;
}

let idCache = new Map(); // id -> folder (absolute)

function scanProjects() {
  const root = projectsRoot();
  const out = [];
  let entries = [];
  try {
    entries = fs.readdirSync(root, { withFileTypes: true });
  } catch {
    return out;
  }
  const map = new Map();
  for (const e of entries) {
    if (!e.isDirectory()) continue;
    const dir = path.join(root, e.name);
    const pj = path.join(dir, "project.json");
    if (!exists(pj)) continue;
    const p = readJson(pj, null);
    if (!p || typeof p !== "object") continue;
    const id = String(p.id || e.name);
    if (!map.has(id)) map.set(id, dir);
    out.push({ id, dir, folder: e.name, project: p });
  }
  idCache = map;
  return out;
}

export function projectDir(id) {
  let dir = idCache.get(id);
  if (!dir || !exists(path.join(dir, "project.json"))) {
    scanProjects();
    dir = idCache.get(id);
  }
  if (!dir) throw new HttpError(404, `No project with id ${id}`);
  return dir;
}

export function readProject(id) {
  const dir = projectDir(id);
  const p = readJson(path.join(dir, "project.json"), null);
  if (!p) throw new HttpError(500, `project.json in ${dir} cannot be read`);
  if (!p.id) p.id = id;
  return { dir, project: p };
}

export function writeProject(dir, p) {
  p.updated = isoNow();
  writeJson(path.join(dir, "project.json"), p);
}

// Read, change and write project.json in one step.
export function updateProject(id, fn) {
  const { dir, project } = readProject(id);
  const r = fn(project);
  writeProject(dir, project);
  return r === undefined ? project : r;
}

export function aspectOf(p) {
  const w = Number(p.width) || 1080;
  const h = Number(p.height) || 1920;
  const r = w / h;
  const known = [
    ["9:16", 9 / 16],
    ["16:9", 16 / 9],
    ["4:5", 4 / 5],
    ["1:1", 1],
  ];
  let best = known[0];
  for (const k of known) if (Math.abs(k[1] - r) < Math.abs(best[1] - r)) best = k;
  return best[0];
}

function notesSummary(dir) {
  const n = readNotes(dir).notes;
  const c = { total: n.length, draft: 0, submitted: 0, updated: 0, approved: 0 };
  for (const x of n) if (x.status in c) c[x.status]++;
  return c;
}

export function hooksOf(p) {
  const hooks = Array.isArray(p.hooks) && p.hooks.length ? p.hooks : null;
  if (hooks) return hooks.map((h) => ({ ...h, id: String(h.id || "A") }));
  return [{ id: "A", label: "original", dir: p.edit?.dir || "working/edit", file: p.edit?.file, status: p.status }];
}

function previewFor(id, p, hook) {
  const kind = p.edit?.kind || "video";
  if (kind === "hyperframes") {
    const key = hook && hook.id !== "A" ? `${id}~${hook.id}` : id;
    return { kind, src: `/hfc/${encodeURIComponent(key)}/index.html`, key };
  }
  const file = hook?.file || p.edit?.file || "working/review/D1.mp4";
  return { kind: "video", src: `/media/${encodeURIComponent(id)}/${file.split("/").map(encodeURIComponent).join("/")}`, file };
}

export function listProjects() {
  return scanProjects().map(({ id, dir, folder, project: p }) => ({
    id,
    title: p.title || folder,
    folder,
    format: p.format || null,
    route: p.route || null,
    look: p.look || null,
    status: p.status || "draft",
    round: p.round || 1,
    width: p.width || null,
    height: p.height || null,
    fps: p.fps || null,
    duration: p.duration || null,
    aspect: aspectOf(p),
    edit_kind: p.edit?.kind || null,
    finals: Array.isArray(p.finals) ? p.finals.length : 0,
    hooks: Array.isArray(p.hooks) ? p.hooks.length : 0,
    created: p.created || null,
    updated: p.updated || null,
    demo: !!p.demo,
    notes: notesSummary(dir),
  }));
}

export function getProjectView(id) {
  const { dir, project: p } = readProject(id);
  const hooks = hooksOf(p).map((h) => ({ ...h, preview: previewFor(id, p, h) }));
  return {
    project: p,
    folder: path.basename(dir),
    dir,
    aspect: aspectOf(p),
    fps: Number(p.fps) || loadConfig().fps || 30,
    hooks,
    preview: hooks[0].preview,
    notes: notesSummary(dir),
  };
}

// Resolve the folder a hook previews (for the live route).
export function hookDir(id, hookId) {
  const { dir, project } = readProject(id);
  const hooks = hooksOf(project);
  const h = hookId ? hooks.find((x) => x.id === hookId) : hooks[0];
  if (!h) throw new HttpError(404, `No hook ${hookId} in ${id}`);
  const rel = h.dir || project.edit?.dir || "working/edit";
  const abs = safeJoin(dir, rel);
  return { dir: abs, projectDir: dir, project, hook: h };
}

// ---------- notes ----------
const notesPath = (dir) => path.join(dir, "working", "review", "notes.json");

export function readNotes(dir) {
  const j = readJson(notesPath(dir), null);
  if (!j || !Array.isArray(j.notes)) return { project: null, notes: [] };
  return j;
}

function writeNotes(dir, projectId, notes) {
  writeJson(notesPath(dir), { project: projectId, notes });
}

const num = (v, d = 0) => (Number.isFinite(Number(v)) ? Number(v) : d);
const clamp01 = (v) => Math.min(1, Math.max(0, num(v)));
const SHAPES = ["circle", "box", "arrow", "pen"];
const COLOUR_RE = /^#[0-9a-fA-F]{3,8}$/;

function cleanShapes(shapes) {
  if (!Array.isArray(shapes)) return [];
  const out = [];
  for (const s of shapes.slice(0, 50)) {
    if (!s || !SHAPES.includes(s.type) || !Array.isArray(s.points)) continue;
    const pts = s.points
      .slice(0, 2000)
      .filter((pt) => Array.isArray(pt) && pt.length >= 2)
      .map((pt) => [Math.round(clamp01(pt[0]) * 10000) / 10000, Math.round(clamp01(pt[1]) * 10000) / 10000]);
    if (pts.length < (s.type === "pen" ? 1 : 2)) continue;
    out.push({
      type: s.type,
      points: s.type === "pen" ? pts : pts.slice(0, 2),
      color: COLOUR_RE.test(s.color || "") ? s.color : "#ff5a36",
    });
  }
  return out;
}

// The browser saves drafts only. Anything Claude owns (submitted / updated / approved) is never overwritten.
export function putNotes(id, body) {
  const { dir, project } = readProject(id);
  const fps = Number(project.fps) || loadConfig().fps || 30;
  const cur = readNotes(dir).notes;
  const byId = new Map(cur.map((n) => [n.id, n]));
  const incoming = Array.isArray(body?.notes) ? body.notes : [];
  const deleted = new Set(Array.isArray(body?.deleted) ? body.deleted.map(String) : []);
  let saved = 0;
  let skipped = 0;
  for (const raw of incoming) {
    if (!raw || typeof raw !== "object") continue;
    if (raw.status && raw.status !== "draft") {
      skipped++;
      continue;
    }
    const nid = String(raw.id || "");
    if (!/^n_[A-Za-z0-9_]{4,60}$/.test(nid)) {
      skipped++;
      continue;
    }
    const prev = byId.get(nid);
    if (prev && prev.status !== "draft") {
      skipped++;
      continue;
    }
    const t = Math.max(0, num(raw.t));
    const shapes = cleanShapes(raw.shapes);
    const note = {
      id: nid,
      round: prev?.round ?? (Number(raw.round) || project.round || 1),
      hook: String(raw.hook || prev?.hook || "A"),
      status: "draft",
      t: Math.round(t * 1000) / 1000,
      frame: Number.isInteger(raw.frame) ? raw.frame : Math.round(t * fps),
      tag: !!raw.tag || shapes.length === 0,
      shapes,
      text: String(raw.text ?? "").slice(0, 4000),
      created: prev?.created || (typeof raw.created === "string" ? raw.created : isoNow()),
      submittedAt: null,
      updatedAt: null,
      approvedAt: null,
      reply: null,
      snapshot: prev?.snapshot ?? null,
    };
    if (prev) Object.assign(prev, note);
    else {
      cur.push(note);
      byId.set(nid, note);
    }
    saved++;
  }
  let removed = 0;
  const kept = cur.filter((n) => {
    if (deleted.has(n.id) && n.status === "draft") {
      removed++;
      for (const f of [`${n.id}.png`, `${n.id}-overlay.png`]) {
        try {
          fs.unlinkSync(path.join(dir, "working", "review", "snaps", f));
        } catch {}
      }
      return false;
    }
    return true;
  });
  writeNotes(dir, project.id || id, kept);
  return { saved, skipped, removed, notes: kept };
}

export function deleteDraft(id, noteId) {
  return putNotes(id, { notes: [], deleted: [noteId] });
}

export function submitNotes(id) {
  const { dir, project } = readProject(id);
  const all = readNotes(dir).notes;
  const drafts = all.filter((n) => n.status === "draft");
  if (!drafts.length) throw new HttpError(409, "There are no draft notes to submit");
  // Notes after final reopen the project as in_review with round + 1.
  if (project.status === "final") project.round = (Number(project.round) || 1) + 1;
  if (["final", "approved", "draft", "rendering"].includes(project.status) || !project.status) project.status = "in_review";
  const round = Number(project.round) || 1;
  const at = isoNow();
  for (const n of drafts) {
    n.status = "submitted";
    n.submittedAt = at;
    n.round = round;
  }
  writeNotes(dir, project.id || id, all);
  const ts = stamp();
  const batchRel = `working/review/inbox/${ts}.json`;
  writeJson(path.join(dir, ...batchRel.split("/")), { project: project.id || id, round, at, notes: drafts });
  writeProject(dir, project);
  const text = `Submitted ${drafts.length} note${drafts.length === 1 ? "" : "s"} (round ${round}).`;
  appendMessage(dir, { at, from: "you", text });
  const ev = writeInboxEvent(project.id || id, "notes", { round, count: drafts.length, batch: batchRel });
  return { count: drafts.length, round, batch: batchRel, event: path.basename(ev.file) };
}

export function approveNote(id, noteId) {
  const { dir, project } = readProject(id);
  const all = readNotes(dir).notes;
  const n = all.find((x) => x.id === noteId);
  if (!n) throw new HttpError(404, `No note ${noteId}`);
  if (n.status !== "updated") throw new HttpError(409, `Only an updated note can be approved (this one is ${n.status})`);
  n.status = "approved";
  n.approvedAt = isoNow();
  writeNotes(dir, project.id || id, all);
  return n;
}

export function approveEdit(id) {
  const { dir, project } = readProject(id);
  const all = readNotes(dir).notes;
  const open = all.filter((n) => n.status === "draft" || n.status === "submitted");
  if (open.length) throw new HttpError(409, `${open.length} note(s) are still draft or submitted`);
  const at = isoNow();
  let count = 0;
  for (const n of all) {
    if (n.status === "updated") {
      n.status = "approved";
      n.approvedAt = at;
      count++;
    }
  }
  writeNotes(dir, project.id || id, all);
  project.status = "approved";
  writeProject(dir, project);
  appendMessage(dir, { at, from: "you", text: `Approved the edit (round ${project.round || 1}).` });
  const ev = writeInboxEvent(project.id || id, "approved", { round: project.round || 1, count });
  return { approved: count, status: project.status, event: path.basename(ev.file) };
}

function decodePng(dataUrl) {
  const m = /^data:image\/png;base64,([A-Za-z0-9+/=\s]+)$/.exec(String(dataUrl || ""));
  if (!m) throw new HttpError(400, "Expected a PNG data URL");
  const buf = Buffer.from(m[1], "base64");
  if (buf.length < 8 || buf.readUInt32BE(0) !== 0x89504e47) throw new HttpError(400, "Not a PNG");
  return buf;
}

export function saveSnap(id, noteId, body) {
  if (!/^n_[A-Za-z0-9_]{4,60}$/.test(noteId)) throw new HttpError(400, "Bad note id");
  const { dir, project } = readProject(id);
  const snaps = path.join(dir, "working", "review", "snaps");
  fs.mkdirSync(snaps, { recursive: true });
  const out = {};
  if (body.overlay) {
    fs.writeFileSync(path.join(snaps, `${noteId}-overlay.png`), decodePng(body.overlay));
    out.overlay = `working/review/snaps/${noteId}-overlay.png`;
  }
  if (body.composite) {
    fs.writeFileSync(path.join(snaps, `${noteId}.png`), decodePng(body.composite));
    out.snapshot = `working/review/snaps/${noteId}.png`;
    const all = readNotes(dir).notes;
    const n = all.find((x) => x.id === noteId);
    if (n) {
      n.snapshot = out.snapshot;
      writeNotes(dir, project.id || id, all);
    }
  }
  if (!out.overlay && !out.snapshot) throw new HttpError(400, "Send overlay and/or composite");
  return out;
}

// ---------- messages ----------
const messagesPath = (dir) => path.join(dir, "working", "review", "messages.jsonl");

export function readMessages(id) {
  const dir = projectDir(id);
  return readJsonl(messagesPath(dir));
}

export function appendMessage(dir, msg) {
  appendJsonl(messagesPath(dir), msg);
}

export function postMessage(id, text) {
  const t = String(text || "").trim();
  if (!t) throw new HttpError(400, "Message is empty");
  if (t.length > 4000) throw new HttpError(400, "Message is too long");
  const { dir, project } = readProject(id);
  const msg = { at: isoNow(), from: "you", text: t };
  appendMessage(dir, msg);
  const ev = writeInboxEvent(project.id || id, "message", { round: project.round || 1, text: t });
  return { message: msg, event: path.basename(ev.file) };
}
