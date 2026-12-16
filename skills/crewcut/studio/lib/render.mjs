// One final render per project (live route): hyperframes render -> final/full-v<N>.mp4.
import fs from "node:fs";
import path from "node:path";
import { spawn, spawnSync } from "node:child_process";
import { HF_ENV, hfCommand, hfCachedDir, NPM_FAILURE } from "./config.mjs";
import { readProject, writeProject, appendMessage, hookDir } from "./projects.mjs";
import { writeInboxEvent, broadcast } from "./events.mjs";
import { HttpError, isoNow, stamp, humanBytes, killTree, TREE_SPAWN, shellQuote } from "./util.mjs";

const jobs = new Map(); // project id -> job
export const QUALITIES = ["draft", "1080p", "2k", "4k"];

function orientation(w, h) {
  if (w === h) return "square";
  return w > h ? "landscape" : "portrait";
}

// Map a studio quality to `hyperframes render` flags (checked against `render --help`; the version is ENGINE/HF_VERSION).
export function renderFlags(quality, p) {
  const w = Number(p.width) || 1080;
  const h = Number(p.height) || 1920;
  const o = orientation(w, h);
  const r = w / h;
  const presetAspect = Math.abs(r - 16 / 9) < 0.01 || Math.abs(r - 9 / 16) < 0.01 || Math.abs(r - 1) < 0.01;
  const notes = [];
  let flags;
  let post = null; // { width, height }: downscale the render to this size with ffmpeg
  const short = Math.min(w, h);
  const isInt = (x) => Math.abs(x - Math.round(x)) < 1e-6 && Math.round(x) >= 1;
  const preset4k = o === "square" ? "square-4k" : `${o}-4k`;
  if (quality === "draft") flags = ["--quality", "draft"];
  else if (quality === "1080p") flags = ["--quality", "delivery"];
  else if (quality === "2k" || quality === "4k") {
    flags = ["--quality", "delivery"];
    if (!presetAspect) notes.push(`No ${quality} preset for ${w}x${h}; rendering at the composition size.`);
    else if (quality === "4k") {
      if (isInt(2160 / short)) flags.push("--resolution", preset4k);
      else notes.push(`4K needs a whole-number scale from ${w}x${h}; rendering at the composition size.`);
    } else if (isInt(1440 / short)) flags.push("--resolution", `${o}-1440p`);
    else if (isInt(2160 / short)) {
      // HyperFrames refuses 1440p from a 1080 canvas (1.33x is not a whole number): render 4K, then downscale.
      flags.push("--resolution", preset4k);
      post = o === "landscape" ? { width: 2560, height: 1440 } : o === "portrait" ? { width: 1440, height: 2560 } : { width: 1440, height: 1440 };
      notes.push(`2K from ${w}x${h}: rendering at 4K, then downscaling to ${post.width}x${post.height} with ffmpeg.`);
    } else notes.push(`No whole-number 2K scale from ${w}x${h}; rendering at the composition size.`);
  } else throw new HttpError(400, "quality must be draft, 1080p, 2k or 4k");
  if (Number(p.fps)) flags.push("--fps", String(p.fps));
  return { flags, notes, post };
}

function downscale(src, dest, size, log) {
  return new Promise((resolve) => {
    const args = ["-hide_banner", "-y", "-i", src, "-vf", `scale=${size.width}:${size.height}:flags=lanczos`, "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", dest];
    log.write(`\n[downscale] ffmpeg ${args.join(" ")}\n`);
    const p = spawn("ffmpeg", args, { windowsHide: true, stdio: ["ignore", "ignore", "pipe"] });
    p.stderr.on("data", (b) => log.write(b));
    p.on("error", (e) => {
      log.write(`[downscale] ${e.message}\n`);
      resolve(1);
    });
    p.on("exit", (code) => resolve(code));
  });
}

function nextFinalName(projectDir, hookId) {
  const dir = path.join(projectDir, "final");
  fs.mkdirSync(dir, { recursive: true });
  const prefix = hookId && hookId !== "A" ? `hook-${hookId}-v` : "full-v";
  let max = 0;
  for (const f of fs.readdirSync(dir)) {
    const m = new RegExp(`^${prefix.replace(/[-]/g, "\\-")}(\\d+)\\.mp4$`, "i").exec(f);
    if (m) max = Math.max(max, Number(m[1]));
  }
  return `${prefix}${max + 1}.mp4`;
}

function ffprobe(file) {
  const r = spawnSync("ffprobe", ["-v", "error", "-show_entries", "format=duration,size", "-of", "json", file], {
    encoding: "utf8",
    windowsHide: true,
  });
  try {
    const j = JSON.parse(r.stdout);
    return { duration: Math.round(Number(j.format.duration) * 1000) / 1000, bytes: Number(j.format.size) };
  } catch {
    try {
      return { duration: null, bytes: fs.statSync(file).size };
    } catch {
      return { duration: null, bytes: null };
    }
  }
}

export function renderStatus(id) {
  const j = jobs.get(id);
  if (!j) return { running: false };
  return {
    running: j.running,
    pct: j.pct,
    phase: j.phase,
    quality: j.quality,
    output: j.outputRel,
    started: j.started,
    finished: j.finished || null,
    ok: j.ok ?? null,
    error: j.error || null,
    log: j.logRel,
    tail: j.tail.slice(-25),
    final: j.final || null,
  };
}

export function startRender(id, body = {}) {
  const quality = String(body.quality || "");
  if (!QUALITIES.includes(quality)) throw new HttpError(400, "quality must be draft, 1080p, 2k or 4k");
  const cur = jobs.get(id);
  if (cur && cur.running) throw new HttpError(409, "A render is already running for this project");
  const { dir: pdir, project } = readProject(id);
  if (project.route === "external" || project.edit?.kind !== "hyperframes")
    throw new HttpError(409, "External route: export the final from your editor");
  if (!["approved", "final", "rendering"].includes(project.status))
    throw new HttpError(409, "Approve the edit before the final render");
  const hookId = body.hook && body.hook !== "A" ? String(body.hook) : null;
  const { dir: editDir } = hookDir(id, hookId);
  const name = nextFinalName(pdir, hookId);
  const outAbs = path.join(pdir, "final", name);
  const outputRel = `final/${name}`;
  const { flags, notes, post } = renderFlags(quality, project);
  const ts = stamp();
  const logRel = `working/renders/render-${ts}.log`;
  const logAbs = path.join(pdir, "working", "renders", `render-${ts}.log`);
  fs.mkdirSync(path.dirname(logAbs), { recursive: true });
  const log = fs.createWriteStream(logAbs, { flags: "a" });
  // With a downscale step the render first lands in working/renders, then ffmpeg writes the final.
  const renderOut = post ? path.join(pdir, "working", "renders", `${name.replace(/\.mp4$/i, "")}-src-${ts}.mp4`) : outAbs;
  const renderArgs = ["render", ...flags, "-o", shellQuote(renderOut)];
  let offline = !!hfCachedDir();
  let cmd = hfCommand(renderArgs, offline);
  log.write(`[${isoNow()}] ${cmd}\n[cwd] ${editDir}\n`);
  for (const n of notes) log.write(`[note] ${n}\n`);
  const job = {
    id,
    running: true,
    pct: 0,
    phase: "starting",
    quality,
    outputRel,
    outAbs,
    logRel,
    tail: [...notes],
    started: isoNow(),
  };
  jobs.set(id, job);
  project.status = "rendering";
  writeProject(pdir, project);
  let npmOut = "";
  const onData = (b) => {
    const s = String(b);
    log.write(s);
    if (npmOut.length < 20000) npmOut += s;
    for (const raw of s.split(/\r?\n|\r/)) {
      const line = raw.trim();
      if (!line) continue;
      const m = /^@hf-progress\s+(\{.*\})/.exec(line);
      if (m) {
        try {
          const j = JSON.parse(m[1]);
          if (Number.isFinite(j.pct)) job.pct = Math.max(job.pct, j.pct);
          if (j.code) job.phase = j.code;
        } catch {}
        continue;
      }
      const pm = /(\d{1,3})%\s+(.+)$/.exec(line);
      if (pm && Number(pm[1]) <= 100) {
        job.pct = Math.max(job.pct, Number(pm[1]));
        job.phase = pm[2].trim();
      }
      if (/^\[INFO\] \[Render:trace\]/.test(line)) continue;
      job.tail.push(line.length > 300 ? line.slice(0, 300) + "..." : line);
      if (job.tail.length > 80) job.tail.shift();
    }
  };
  const launch = () => {
    const proc = spawn(cmd, {
      cwd: editDir,
      shell: true,
      ...TREE_SPAWN,
      stdio: ["ignore", "pipe", "pipe"],
      env: { ...process.env, ...HF_ENV },
    });
    job.proc = proc;
    proc.stdout.on("data", onData);
    proc.stderr.on("data", onData);
    proc.on("exit", onExit);
  };
  const onExit = async (code) => {
    log.write(`\n[${isoNow()}] exit ${code}\n`);
    // The npx cache could not serve the pinned version: run the same render online once.
    if (offline && code !== 0 && job.pct === 0 && NPM_FAILURE.test(npmOut)) {
      offline = false;
      npmOut = "";
      cmd = hfCommand(renderArgs, false);
      log.write(`[${isoNow()}] npx cache miss, retrying online: ${cmd}\n`);
      launch();
      return;
    }
    if (post && code === 0 && fs.existsSync(renderOut)) {
      job.phase = "downscale";
      job.pct = Math.max(job.pct, 96);
      code = await downscale(renderOut, outAbs, post, log);
      log.write(`\n[${isoNow()}] downscale exit ${code}\n`);
      if (code === 0) {
        try {
          fs.unlinkSync(renderOut);
        } catch {}
      }
    }
    log.end();
    job.running = false;
    job.finished = isoNow();
    let p;
    let d;
    try {
      ({ dir: d, project: p } = readProject(id));
    } catch {
      return;
    }
    const ok = code === 0 && fs.existsSync(outAbs) && fs.statSync(outAbs).size > 0;
    job.ok = ok;
    if (ok) {
      const probe = ffprobe(outAbs);
      const final = { file: outputRel, quality, at: isoNow(), duration: probe.duration, bytes: probe.bytes };
      if (hookId) final.hook = hookId;
      p.finals = Array.isArray(p.finals) ? p.finals : [];
      p.finals.push(final);
      p.status = "final";
      if (probe.duration && !p.duration) p.duration = probe.duration;
      writeProject(d, p);
      job.pct = 100;
      job.phase = "done";
      job.final = final;
      appendMessage(d, {
        at: final.at,
        from: "you",
        text: `Rendered ${outputRel} at ${quality} (${probe.duration ?? "?"} s, ${humanBytes(probe.bytes)}).`,
      });
      writeInboxEvent(p.id || id, "render-done", { round: p.round || 1, file: outputRel, quality, duration: probe.duration, bytes: probe.bytes, log: logRel });
    } else {
      job.error = `Render failed (exit ${code}). See ${logRel}.`;
      p.status = "approved";
      writeProject(d, p);
      appendMessage(d, { at: isoNow(), from: "you", text: `The ${quality} render failed. Log: ${logRel}.` });
      writeInboxEvent(p.id || id, "render-failed", { round: p.round || 1, quality, error: job.error, log: logRel });
    }
    broadcast({ type: "render", project: id, ok });
  };
  launch();
  return renderStatus(id);
}

export function stopAllRenders() {
  for (const j of jobs.values()) {
    if (j.running && j.proc?.pid) killTree(j.proc.pid);
  }
}
