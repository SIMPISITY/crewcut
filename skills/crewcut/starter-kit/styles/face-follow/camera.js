/*
 * CrewCut starter style "face-follow" (camera).
 * Keeps the talent's face point at a target position while they move, from face samples
 * [[t, fx, fy], ...] (seconds on the edit timeline, face point as frame fractions, e.g. from a face detector's boxes).
 * The path is resampled, smoothed (centred moving average), clamped so the frame edge never shows,
 * and speed-limited, then laid on the timeline as short linear segments (seek-safe fromTo).
 * Never use it on hand-held shots (the camera already moves) or on a locked shot where the talent barely moves.
 *
 * Put it on its OWN wrapper (outer), and keep punch moves on an inner wrapper, so two tweens never own one property:
 *   <div class="cam" id="follow-a03"><div class="cam" id="cam-a03"><video id="a03" ...></video></div></div>
 * Browser: <script src="assets/camera/face-follow.js"></script>, then
 *   CrewCam.faceFollow(tl, "#follow-a03", samples, { scale: 1.15, target: [0.5, 0.36] });
 * Node:    const { faceFollow, planFaceFollow } = require("./camera.js");
 *
 * opts: target ([0.5, 0.36] frame fractions), scale (1.15: the room to move; max shift = (scale-1)/2 of the frame),
 *       fromScale (1: the wrapper scale before the follow starts), width/height (1080/1920), smooth (0.5 s window),
 *       maxSpeed (0.2 frame widths per second), step (1/15 s), start/end (seconds; default first/last sample),
 *       rampIn (0 = the follow framing starts on a cut; > 0 eases into it over that many seconds).
 */
(function (root) {
  "use strict";

  function interp(s, t) {
    if (t <= s[0][0]) return [s[0][1], s[0][2]];
    var last = s[s.length - 1];
    if (t >= last[0]) return [last[1], last[2]];
    for (var i = 1; i < s.length; i++) {
      if (t <= s[i][0]) {
        var a = s[i - 1];
        var b = s[i];
        var span = b[0] - a[0];
        var k = span > 0 ? (t - a[0]) / span : 1;
        return [a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
      }
    }
    return [last[1], last[2]];
  }

  function round3(n) {
    return Math.round(n * 1000) / 1000;
  }

  function planFaceFollow(samples, opts) {
    var o = Object.assign(
      {
        target: [0.5, 0.36],
        scale: 1.15,
        width: 1080,
        height: 1920,
        smooth: 0.5,
        maxSpeed: 0.2,
        step: 1 / 15,
        start: null,
        end: null,
      },
      opts || {},
    );
    var s = (samples || [])
      .filter(function (p) {
        return Array.isArray(p) && p.length >= 3 && isFinite(p[0]) && isFinite(p[1]) && isFinite(p[2]);
      })
      .map(function (p) {
        return [Number(p[0]), Number(p[1]), Number(p[2])];
      })
      .sort(function (a, b) {
        return a[0] - b[0];
      });
    if (s.length === 0) return [];
    var t0 = o.start != null ? Number(o.start) : s[0][0];
    var t1 = o.end != null ? Number(o.end) : s[s.length - 1][0];
    var step = Math.max(1 / 60, Number(o.step) || 1 / 15);
    var n = Math.max(1, Math.round((t1 - t0) / step));
    var raw = [];
    for (var i = 0; i <= n; i++) {
      var t = t0 + ((t1 - t0) * i) / n;
      raw.push([t].concat(interp(s, t)));
    }
    // Centred moving average over `smooth` seconds.
    var half = Math.max(0, Math.round(Number(o.smooth) / step / 2));
    var sm = raw.map(function (p, idx) {
      var lo = Math.max(0, idx - half);
      var hi = Math.min(raw.length - 1, idx + half);
      var sx = 0;
      var sy = 0;
      for (var j = lo; j <= hi; j++) {
        sx += raw[j][1];
        sy += raw[j][2];
      }
      var c = hi - lo + 1;
      return [p[0], sx / c, sy / c];
    });
    var W = o.width;
    var H = o.height;
    var sc = Math.max(1, Number(o.scale));
    var maxX = ((sc - 1) * W) / 2;
    var maxY = ((sc - 1) * H) / 2;
    var clamp = function (v, m) {
      return Math.max(-m, Math.min(m, v));
    };
    // Translation that puts the face point on the target, scale around the frame centre.
    var plan = sm.map(function (p) {
      var tx = o.target[0] * W - W / 2 - sc * (p[1] * W - W / 2);
      var ty = o.target[1] * H - H / 2 - sc * (p[2] * H - H / 2);
      return [p[0], clamp(tx, maxX), clamp(ty, maxY)];
    });
    // Speed limit (frame widths per second).
    var lim = Math.max(0, Number(o.maxSpeed)) * W * ((t1 - t0) / n);
    for (var k = 1; k < plan.length && lim > 0; k++) {
      var dx = plan[k][1] - plan[k - 1][1];
      var dy = plan[k][2] - plan[k - 1][2];
      var d = Math.sqrt(dx * dx + dy * dy);
      if (d > lim) {
        plan[k][1] = plan[k - 1][1] + (dx * lim) / d;
        plan[k][2] = plan[k - 1][2] + (dy * lim) / d;
      }
    }
    return plan.map(function (p) {
      return [round3(p[0]), round3(p[1]), round3(p[2])];
    });
  }

  function faceFollow(tl, wrapperSel, samples, opts) {
    var o = Object.assign({ scale: 1.15, fromScale: 1, rampIn: 0 }, opts || {});
    var plan = planFaceFollow(samples, o);
    if (plan.length === 0) return tl;
    var ramp = Math.max(0, Number(o.rampIn) || 0);
    // The ramp (or the hard cut when rampIn is 0) lands on the first plan point at or after start + rampIn.
    var r = 0;
    while (r < plan.length - 1 && plan[r][0] < plan[0][0] + ramp) r++;
    var land = plan[r];
    tl.fromTo(
      wrapperSel,
      { scale: o.fromScale, x: 0, y: 0, transformOrigin: "50% 50%" },
      {
        scale: o.scale,
        x: land[1],
        y: land[2],
        transformOrigin: "50% 50%",
        duration: land[0] - plan[0][0],
        ease: "power2.inOut",
        immediateRender: false,
      },
      plan[0][0],
    );
    for (var i = r + 1; i < plan.length; i++) {
      var a = plan[i - 1];
      var b = plan[i];
      tl.fromTo(
        wrapperSel,
        { x: a[1], y: a[2] },
        { x: b[1], y: b[2], duration: b[0] - a[0], ease: "none", immediateRender: false },
        a[0],
      );
    }
    return tl;
  }

  var ns = (root.CrewCam = root.CrewCam || {});
  ns.faceFollow = faceFollow;
  ns.planFaceFollow = planFaceFollow;
  if (typeof module === "object" && module && module.exports) {
    module.exports = { faceFollow: faceFollow, planFaceFollow: planFaceFollow };
  }
})(typeof window !== "undefined" ? window : globalThis);
