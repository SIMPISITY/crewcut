/*
 * CrewCut starter style "punch-out-reset" (camera).
 * Back to the wide framing (1.0) when a new idea starts after a punch-in. Default is a hard cut
 * (duration 0); set duration 0.1 for a short ease instead.
 *
 * Tween the untimed wrapper around an A-roll <video>, never the video itself.
 * Browser: <script src="assets/camera/punch-out-reset.js"></script>, then
 *   CrewCam.punchOut(tl, "#cam-a01", 3.80, { from: 1.1 });
 * Node:    const { punchOut } = require("./camera.js");
 *
 * opts: from (the punched scale it leaves, 1.10), to (1), duration (0 = hard cut; 0.1 = eased),
 *       ease ("power2.out", used only when duration > 0), originX / originY (0.5 / 0.36).
 */
(function (root) {
  "use strict";

  function punchOut(tl, wrapperSel, at, opts) {
    var o = Object.assign(
      { from: 1.1, to: 1, duration: 0, ease: "power2.out", originX: 0.5, originY: 0.36 },
      opts || {},
    );
    var origin = o.originX * 100 + "% " + o.originY * 100 + "%";
    var d = Math.max(0, Number(o.duration) || 0);
    tl.fromTo(
      wrapperSel,
      { scale: o.from, transformOrigin: origin },
      { scale: o.to, transformOrigin: origin, duration: d, ease: d > 0 ? o.ease : "none", immediateRender: false },
      at,
    );
    return tl;
  }

  var ns = (root.CrewCam = root.CrewCam || {});
  ns.punchOut = punchOut;
  if (typeof module === "object" && module && module.exports) module.exports = { punchOut: punchOut };
})(typeof window !== "undefined" ? window : globalThis);
