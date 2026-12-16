// Static files with Range support (video seeking) and no caching.
import fs from "node:fs";
import { HttpError, mimeFor, NO_CACHE } from "./util.mjs";

export function serveFile(req, res, abs, opts = {}) {
  let st;
  try {
    st = fs.statSync(abs);
  } catch {
    throw new HttpError(404, "Not found");
  }
  if (!st.isFile()) throw new HttpError(404, "Not found");
  const type = opts.type || mimeFor(abs);
  const size = st.size;
  const base = {
    "Content-Type": type,
    "Accept-Ranges": "bytes",
    "Last-Modified": st.mtime.toUTCString(),
    ...NO_CACHE,
  };
  if (opts.download) base["Content-Disposition"] = `attachment; filename="${encodeURIComponent(opts.download)}"`;
  const range = req.headers.range;
  if (range && size > 0) {
    const m = /^bytes=(\d*)-(\d*)$/.exec(String(range).trim());
    if (!m || (m[1] === "" && m[2] === "")) {
      res.writeHead(416, { ...base, "Content-Range": `bytes */${size}` });
      res.end();
      return;
    }
    let start;
    let end;
    if (m[1] === "") {
      const n = Number(m[2]);
      start = Math.max(0, size - n);
      end = size - 1;
    } else {
      start = Number(m[1]);
      end = m[2] === "" ? size - 1 : Math.min(Number(m[2]), size - 1);
    }
    if (start > end || start >= size) {
      res.writeHead(416, { ...base, "Content-Range": `bytes */${size}` });
      res.end();
      return;
    }
    res.writeHead(206, { ...base, "Content-Range": `bytes ${start}-${end}/${size}`, "Content-Length": end - start + 1 });
    if (req.method === "HEAD") return res.end();
    const s = fs.createReadStream(abs, { start, end });
    s.on("error", () => res.destroy());
    s.pipe(res);
    return;
  }
  res.writeHead(200, { ...base, "Content-Length": size });
  if (req.method === "HEAD") return res.end();
  const s = fs.createReadStream(abs);
  s.on("error", () => res.destroy());
  s.pipe(res);
}
