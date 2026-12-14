// Controlled diagnostic only. One perfect candidate per observation, no images.
import { BallTracker } from "../../public/js/ball.js";
import assert from "node:assert/strict";

for (const fps of [30, 60, 120, 240]) {
  const tr = new BallTracker({initGate: 76.8, gate: 26.88, minSpeed: 64});
  let first = null;
  for (let i = 0; i < fps; i++) {
    const t = i / fps;
    const hit = tr.update([{x: 100 + 350*t, y: 120, area: 8, bright: 240}], t);
    if (hit?.locked) first ??= i;
  }
  console.log({fps, firstLockedIndex: first, observedSpanMs: 1000*(tr.active.hist.at(-1).t-tr.active.hist[0].t)});
  assert.equal(first !== null, fps <= 60);
}
