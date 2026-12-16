/*
 * CrewCut starter style "subtle-push" (camera).
 * A slow push of +3-5 % over 1-2 s as a graphic lands, eased both ways, around the face point.
 *
 * Tween the untimed wrapper around an A-roll <video>, never the video itself.
 * Browser: <script src="assets/camera/subtle-push.js"></script>, then
 *   CrewCam.subtlePush(tl, "#cam-a02", 6.40, { to: 1.04, duration: 1.6 });
 * Node:    const { subtlePush } = require("./camera.js");
 *
 * opts: from (1 = current framing), to (1.04), duration (1.6 s), ease ("sine.inOut"),
 *       originX / originY (0.5 / 0.36).
 */
(function (root) {
  "use strict";

  function subtlePush(tl, wrapperSel, at, opts) {
    var o = Object.assign(
      { from: 1, to: 1.04, duration: 1.6, ease: "sine.inOut", originX: 0.5, originY: 0.36 },
      opts || {},
    );
    var origin = o.originX * 100 + "% " + o.originY * 100 + "%";
    tl.fromTo(
      wrapperSel,
      { scale: o.from, transformOrigin: origin },
      { scale: o.to, transformOrigin: origin, duration: o.duration, ease: o.ease, immediateRender: false },
      at,
    );
    return tl;
  }

  var ns = (root.CrewCam = root.CrewCam || {});
  ns.subtlePush = subtlePush;
  if (typeof module === "object" && module && module.exports) module.exports = { subtlePush: subtlePush };
})(typeof window !== "undefined" ? window : globalThis);
