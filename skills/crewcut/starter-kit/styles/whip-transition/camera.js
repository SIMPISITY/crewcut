/*
 * CrewCut starter style "whip-transition" (transition that moves the A-roll).
 * A directional whip across a cut: the outgoing shot accelerates sideways with a horizontal motion blur
 * for the last frames before the cut, the incoming shot arrives from the other side blurred and settles.
 * Both shots scale up slightly during the whip so the frame edge never shows.
 *
 * It must move the footage, so it works on the camera wrappers in index.html, not as an overlay.
 * Needs one SVG blur filter in index.html (copy it from block.html):
 *   <svg class="fx-defs" width="0" height="0" aria-hidden="true"><filter id="whip-blur" x="-25%" y="0"
 *     width="150%" height="100%" color-interpolation-filters="sRGB"><feGaussianBlur id="whip-blur-fe"
 *     stdDeviation="0 0" edgeMode="duplicate"/></filter></svg>
 * Browser: <script src="assets/camera/whip-transition.js"></script>, then
 *   CrewCam.whip(tl, "#cam-a03", "#cam-a04", 12.40, { direction: "left" });
 * Node:    const { whip } = require("./camera.js");
 *
 * opts: direction ("left" = the picture travels left, "right"), frames (7 in total), framesBefore (3 before the cut),
 *       distance (0.12 frame widths), scale (1.25 at the peak), blur (32 px horizontal at the peak),
 *       baseScale (1: the framing both wrappers sit at outside the whip), fps (30), width (1080),
 *       filter ("#whip-blur": the <filter>), blurNode ("#whip-blur-fe": its feGaussianBlur).
 */
(function (root) {
  "use strict";

  function whip(tl, outSel, inSel, cutAt, opts) {
    var o = Object.assign(
      {
        direction: "left",
        frames: 7,
        framesBefore: 3,
        distance: 0.12,
        scale: 1.25,
        blur: 32,
        baseScale: 1,
        fps: 30,
        width: 1080,
        filter: "#whip-blur",
        blurNode: "#whip-blur-fe",
      },
      opts || {},
    );
    var f = 1 / o.fps;
    var pre = Math.max(1, o.framesBefore) * f;
    var post = Math.max(1, o.frames - o.framesBefore) * f;
    var dir = o.direction === "right" ? 1 : -1;
    var dx = dir * o.distance * o.width;
    var peak = o.baseScale * o.scale;
    var url = "url(" + o.filter + ")";
    var start = cutAt - pre;
    var end = cutAt + post;

    // Outgoing: accelerates out (ease-in) and peaks half a frame before the cut, so the last frame shown
    // before the cut is the fastest one.
    var outDur = Math.max(f, pre - f / 2);
    tl.fromTo(
      outSel,
      { x: 0, scale: o.baseScale, transformOrigin: "50% 50%" },
      { x: dx, scale: peak, transformOrigin: "50% 50%", duration: outDur, ease: "power2.in", immediateRender: false },
      start,
    );
    // Incoming: arrives from the other side at full speed and settles (ease-out).
    tl.fromTo(
      inSel,
      { x: -dx, scale: peak, transformOrigin: "50% 50%" },
      { x: 0, scale: o.baseScale, transformOrigin: "50% 50%", duration: post, ease: "power3.out", immediateRender: false },
      cutAt,
    );
    // Horizontal blur only while the whip runs.
    tl.fromTo([outSel, inSel], { filter: "none" }, { filter: url, duration: 0, immediateRender: false }, start);
    tl.fromTo([outSel, inSel], { filter: url }, { filter: "none", duration: 0, immediateRender: false }, end);
    tl.fromTo(
      o.blurNode,
      { attr: { stdDeviation: "0 0" } },
      { attr: { stdDeviation: o.blur + " 0" }, duration: outDur, ease: "power2.in", immediateRender: false },
      start,
    );
    tl.fromTo(
      o.blurNode,
      { attr: { stdDeviation: o.blur + " 0" } },
      { attr: { stdDeviation: "0 0" }, duration: post, ease: "power3.out", immediateRender: false },
      cutAt,
    );
    return tl;
  }

  var ns = (root.CrewCam = root.CrewCam || {});
  ns.whip = whip;
  if (typeof module === "object" && module && module.exports) module.exports = { whip: whip };
})(typeof window !== "undefined" ? window : globalThis);
