/*
 * CrewCut starter style "punch-in-hook" (camera).
 * A fast push (8-12 %) on the first word of the hook, scaled around the face point.
 *
 * Tween the untimed wrapper around an A-roll <video>, never the video itself (HyperFrames motion rule).
 * Browser: <script src="assets/camera/punch-in-hook.js"></script>, then before registering the timeline:
 *   CrewCam.punchIn(tl, "#cam-a01", 1.24, { scale: 1.1, originX: 0.5, originY: 0.36 });
 * Node:    const { punchIn } = require("./camera.js");
 *
 * opts: scale (1.10), from (1 = the framing before the push), duration (0.12 s), ease ("power3.out"),
 *       originX / originY (face point as frame fractions, default 0.5 / 0.36).
 */
(function (root) {
  "use strict";

  function punchIn(tl, wrapperSel, at, opts) {
    var o = Object.assign(
      { scale: 1.1, from: 1, duration: 0.12, ease: "power3.out", originX: 0.5, originY: 0.36 },
      opts || {},
    );
    var origin = o.originX * 100 + "% " + o.originY * 100 + "%";
    tl.fromTo(
      wrapperSel,
      { scale: o.from, transformOrigin: origin },
      { scale: o.scale, transformOrigin: origin, duration: o.duration, ease: o.ease, immediateRender: false },
      at,
    );
    return tl;
  }

  var ns = (root.CrewCam = root.CrewCam || {});
  ns.punchIn = punchIn;
  if (typeof module === "object" && module && module.exports) module.exports = { punchIn: punchIn };
})(typeof window !== "undefined" ? window : globalThis);
