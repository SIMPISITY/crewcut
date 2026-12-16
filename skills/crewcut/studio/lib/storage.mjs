// Storage: sizes per project and the three cleanup levels. Everything removed goes to the Recycle Bin or Trash.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { HOME, loadConfig } from "./config.mjs";
import { listProjects, projectDir } from "./projects.mjs";
import { writeInboxEvent } from "./events.mjs";
import { HttpError, isInside, isoNow, appendJsonl, humanBytes, rid } from "./util.mjs";

export const LEVELS = {
  cleanup: {
    label: "Clean up",
    goes: "Old review renders and in-between files: working/renders (logs kept), every D#.mp4 review draft except the newest, .hyperframes/artifacts (check reports and snapshots), *.tmp files and proxy files.",
    stays: "raw/, final/, the newest draft, the edit and its assets, .hyperframes history, notes, messages and snaps. You can reopen and re-render.",
  },
  raw: {
    label: "Delete raw",
    goes: "Everything in raw/ (camera, mic and screen copies).",
    stays: "final/ and working/. Re-rendering still works because the edit uses its own copies in working/edit/assets.",
  },
  "final-only": {
    label: "Final only",
    goes: "raw/, everything Clean up removes, and every media file under working/ (mp4, mov, mxf, wav, mp3, m4a, aac and render frame sequences), except working/thumbnail.",
    stays: "final/, the edit's code (html, css, js, json, md), .hyperframes history, notes, messages, snaps and the thumbnail.",
  },
};

const MEDIA_EXT = new Set([".mp4", ".mov", ".mxf", ".wav", ".mp3", ".m4a", ".aac", ".m4v", ".webm", ".mkv", ".avi", ".aif", ".aiff", ".flac"]);

function walk(root) {
  const out = [];
  const stack = [root];
  while (stack.length) {
    const d = stack.pop();
    let ents = [];
    try {
      ents = fs.readdirSync(d, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const e of ents) {
      const abs = path.join(d, e.name);
      if (e.isSymbolicLink()) continue; // never follow links or junctions
      if (e.isDirectory()) {
        stack.push(abs);
        continue;
      }
      if (!e.isFile()) continue;
      let st;
      try {
        st = fs.lstatSync(abs);
      } catch {
        continue;
      }
      out.push({ abs, rel: path.relative(root, abs).replace(/\\/g, "/"), size: st.size, mtime: st.mtimeMs });
    }
  }
  return out;
}

function classify(files) {
  const cleanup = new Set();
  const raw = new Set();
  const finalOnly = new Set();
  // Newest review draft (highest D number, then newest file) is kept by cleanup.
  const drafts = files
    .map((f) => ({ f, m: /^working\/review\/D(\d+)\.mp4$/i.exec(f.rel) }))
    .filter((x) => x.m)
    .sort((a, b) => Number(b.m[1]) - Number(a.m[1]) || b.f.mtime - a.f.mtime);
  const newestDraft = drafts[0]?.f.rel;
  for (const f of files) {
    const r = f.rel;
    const lower = r.toLowerCase();
    if (lower.startsWith("final/")) continue; // final/ is never touched
    const ext = path.extname(lower);
    const inWorking = lower.startsWith("working/");
    const isArtifacts = /^working\/(.*\/)?\.hyperframes\/artifacts\//.test(lower);
    const inHfOther = /^working\/(.*\/)?\.hyperframes\//.test(lower) && !isArtifacts;
    let isCleanup = false;
    if (lower.startsWith("working/renders/") && ext !== ".log") isCleanup = true;
    else if (/^working\/review\/d\d+\.mp4$/.test(lower) && r !== newestDraft) isCleanup = true;
    else if (isArtifacts) isCleanup = true;
    else if (ext === ".tmp" && !inHfOther) isCleanup = true;
    else if (/^working\/(.*\/)?proxy\//.test(lower) && !inHfOther) isCleanup = true;
    if (isCleanup) {
      cleanup.add(f);
      finalOnly.add(f);
    }
    if (lower.startsWith("raw/")) {
      raw.add(f);
      finalOnly.add(f);
    }
    if (inWorking && !lower.startsWith("working/thumbnail/") && !inHfOther) {
      if (MEDIA_EXT.has(ext)) finalOnly.add(f);
      else if (ext === ".png" && lower.startsWith("working/renders/")) finalOnly.add(f);
    }
  }
  return { cleanup, raw, "final-only": finalOnly };
}

const sum = (set) => {
  let b = 0;
  for (const f of set) b += f.size;
  return b;
};

export function projectStorage(id) {
  const dir = projectDir(id);
  const files = walk(dir);
  const bytes = { raw: 0, final: 0, working: 0, other: 0, total: 0 };
  for (const f of files) {
    const top = f.rel.split("/")[0].toLowerCase();
    if (top === "raw") bytes.raw += f.size;
    else if (top === "final") bytes.final += f.size;
    else if (top === "working") bytes.working += f.size;
    else bytes.other += f.size;
    bytes.total += f.size;
  }
  const sets = classify(files);
  const frees = {};
  for (const k of Object.keys(LEVELS)) frees[k] = { bytes: sum(sets[k]), files: sets[k].size };
  return { id, dir, bytes, frees, sets };
}

export function driveInfo(p) {
  try {
    const s = fs.statfsSync(p);
    const total = s.blocks * s.bsize;
    const free = s.bavail * s.bsize;
    return { path: p, total, free, used: total - s.bfree * s.bsize };
  } catch {
    return { path: p, total: 0, free: 0, used: 0 };
  }
}

export function storageReport() {
  const root = loadConfig().projects_root;
  const projects = listProjects().map((p) => {
    const s = projectStorage(p.id);
    return { id: p.id, title: p.title, folder: p.folder, status: p.status, demo: p.demo, bytes: s.bytes, frees: s.frees };
  });
  const all = { bytes: { raw: 0, final: 0, working: 0, other: 0, total: 0 }, frees: {} };
  for (const k of Object.keys(LEVELS)) all.frees[k] = { bytes: 0, files: 0 };
  for (const p of projects) {
    for (const k of Object.keys(all.bytes)) all.bytes[k] += p.bytes[k];
    for (const k of Object.keys(LEVELS)) {
      all.frees[k].bytes += p.frees[k].bytes;
      all.frees[k].files += p.frees[k].files;
    }
  }
  return { root, drive: driveInfo(root), trash: TRASH_NAME, levels: LEVELS, projects, all };
}

// Where removed files go on this system: they are always recoverable, nothing is hard-deleted.
export const TRASH_NAME = process.platform === "win32" ? "Recycle Bin" : "Trash";

// Windows: one PowerShell call per batch, the list passed through a UTF-8 temp file, each file sent to the Recycle Bin.
function recycleWindows(paths) {
  const failed = [];
  const BATCH = 400;
  for (let i = 0; i < paths.length; i += BATCH) {
    const batch = paths.slice(i, i + BATCH);
    const list = path.join(os.tmpdir(), `crewcut-recycle-${process.pid}-${rid(4)}.txt`);
    fs.writeFileSync(list, "\ufeff" + batch.join("\r\n") + "\r\n", "utf8");
    const lit = list.replace(/'/g, "''");
    const script = [
      "$ErrorActionPreference = 'Continue'",
      "Add-Type -AssemblyName Microsoft.VisualBasic",
      `$paths = Get-Content -LiteralPath '${lit}' -Encoding UTF8`,
      "foreach ($p in $paths) {",
      "  if (-not $p) { continue }",
      "  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { continue }",
      "  try { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($p,'OnlyErrorDialogs','SendToRecycleBin') }",
      "  catch { Write-Output ('ERR|' + $p + '|' + $_.Exception.Message) }",
      "}",
    ].join("\n");
    const enc = Buffer.from(script, "utf16le").toString("base64");
    const r = spawnSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc], {
      encoding: "utf8",
      windowsHide: true,
      timeout: 30 * 60 * 1000,
    });
    try {
      fs.unlinkSync(list);
    } catch {}
    for (const line of String(r.stdout || "").split(/\r?\n/)) {
      if (line.startsWith("ERR|")) {
        const [, p, msg] = line.split("|");
        failed.push({ path: p, error: msg });
      }
    }
    if (r.error) failed.push({ path: "(batch)", error: r.error.message });
  }
  return failed;
}

// A name that is free in dir: "clip.mp4", then "clip 2.mp4", "clip 3.mp4"...
function freeName(dir, name) {
  const ext = path.extname(name);
  const base = name.slice(0, name.length - ext.length);
  let n = name;
  for (let i = 2; fs.existsSync(path.join(dir, n)); i++) n = `${base} ${i}${ext}`;
  return n;
}

const which = (cmd) => spawnSync(process.platform === "win32" ? "where" : "which", [cmd], { encoding: "utf8" }).status === 0;

// macOS: rename into ~/.Trash; a file on another volume (EXDEV) goes through Finder instead, which uses that volume's Trash.
function recycleMac(paths) {
  const failed = [];
  const trash = path.join(os.homedir(), ".Trash");
  for (const p of paths) {
    if (!fs.existsSync(p)) continue;
    try {
      fs.renameSync(p, path.join(trash, freeName(trash, path.basename(p))));
      continue;
    } catch (e) {
      if (e.code !== "EXDEV" && e.code !== "EPERM" && e.code !== "EACCES") {
        failed.push({ path: p, error: e.message });
        continue;
      }
    }
    const esc = p.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
    const r = spawnSync("osascript", ["-e", `tell application "Finder" to delete (POSIX file "${esc}" as alias)`], { encoding: "utf8" });
    if (r.status !== 0) failed.push({ path: p, error: String(r.stderr || r.error?.message || "Finder could not move it to the Trash").trim() });
  }
  return failed;
}

// Linux: `gio trash` when it is there, else the freedesktop Trash in ~/.local/share/Trash (files/ + info/*.trashinfo).
function recycleLinux(paths) {
  const failed = [];
  if (which("gio")) {
    for (let i = 0; i < paths.length; i += 200) {
      const batch = paths.slice(i, i + 200).filter((p) => fs.existsSync(p));
      if (!batch.length) continue;
      spawnSync("gio", ["trash", "--", ...batch], { encoding: "utf8", timeout: 30 * 60 * 1000 });
    }
    for (const p of paths) if (fs.existsSync(p)) failed.push({ path: p, error: "gio trash did not move it" });
    return failed;
  }
  const base = path.join(process.env.XDG_DATA_HOME || path.join(os.homedir(), ".local", "share"), "Trash");
  const filesDir = path.join(base, "files");
  const infoDir = path.join(base, "info");
  fs.mkdirSync(filesDir, { recursive: true });
  fs.mkdirSync(infoDir, { recursive: true });
  for (const p of paths) {
    if (!fs.existsSync(p)) continue;
    const name = freeName(filesDir, path.basename(p));
    const info = path.join(infoDir, `${name}.trashinfo`);
    const when = isoNow().slice(0, 19);
    try {
      fs.writeFileSync(info, `[Trash Info]\nPath=${encodeURI(p)}\nDeletionDate=${when}\n`, { flag: "wx" });
      fs.renameSync(p, path.join(filesDir, name));
    } catch (e) {
      try { fs.unlinkSync(info); } catch {}
      // A file on another drive cannot be renamed into the home Trash: leave it and report it, never hard-delete.
      failed.push({ path: p, error: e.code === "EXDEV" ? "on another drive: move it to the Trash by hand" : e.message });
    }
  }
  return failed;
}

function recycle(paths) {
  if (process.platform === "win32") return recycleWindows(paths);
  if (process.platform === "darwin") return recycleMac(paths);
  return recycleLinux(paths);
}

export function planClean(scope, level) {
  if (!LEVELS[level]) throw new HttpError(400, "level must be cleanup, raw or final-only");
  const root = loadConfig().projects_root;
  const ids = scope === "all" ? listProjects().map((p) => p.id) : [String(scope || "")];
  if (!ids[0]) throw new HttpError(400, "scope must be a project id or all");
  const plan = [];
  for (const id of ids) {
    const s = projectStorage(id);
    const files = [...s.sets[level]].filter((f) => {
      if (!isInside(f.abs, root) || !isInside(f.abs, s.dir)) return false;
      try {
        return isInside(fs.realpathSync.native(f.abs), fs.realpathSync.native(root));
      } catch {
        return false;
      }
    });
    plan.push({ id, dir: s.dir, before: s.bytes.total, files });
  }
  return { root, plan };
}

export function cleanStorage(scope, level, { dryRun = false } = {}) {
  const { plan } = planClean(scope, level);
  const totalFiles = plan.reduce((a, p) => a + p.files.length, 0);
  const totalBytes = plan.reduce((a, p) => a + p.files.reduce((b, f) => b + f.size, 0), 0);
  if (dryRun) {
    return {
      dry_run: true,
      scope,
      level,
      files: totalFiles,
      bytes: totalBytes,
      projects: plan.map((p) => ({ id: p.id, files: p.files.map((f) => ({ path: f.rel, bytes: f.size })), bytes: p.files.reduce((b, f) => b + f.size, 0) })),
    };
  }
  const paths = plan.flatMap((p) => p.files.map((f) => f.abs));
  const failed = paths.length ? recycle(paths) : [];
  let freed = 0;
  let moved = 0;
  const items = [];
  for (const p of plan) {
    let pf = 0;
    for (const f of p.files) {
      if (!fs.existsSync(f.abs)) {
        pf += f.size;
        moved++;
      }
    }
    freed += pf;
    items.push({ what: p.id, before: humanBytes(p.before), now: humanBytes(p.before - pf), why: `${LEVELS[level].label}: ${LEVELS[level].goes}` });
  }
  const at = isoNow();
  appendJsonl(path.join(HOME, "changelog.jsonl"), {
    at,
    kind: "cleanup",
    project: scope,
    summary: `${LEVELS[level].label}: ${moved} file${moved === 1 ? "" : "s"} (${humanBytes(freed)}) moved to the ${TRASH_NAME}`,
    items,
  });
  writeInboxEvent(scope === "all" ? "all" : scope, "cleanup-done", { level, files: moved, freed_bytes: freed, failed: failed.length });
  return { dry_run: false, scope, level, files: moved, freed_bytes: freed, failed, trash: TRASH_NAME };
}
