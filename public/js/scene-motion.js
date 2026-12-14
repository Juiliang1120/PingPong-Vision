// A crowded gym produces hundreds of bright components even on a tripod.
// Vote on translation of textured patches spread over the picture. No evidence
// from blank walls, uniform brightness changes or an isolated moving subject.
export function globalShift(prev, now, w, h) {
  if (!prev || w < 96 || h < 72) return false;
  const votes = new Map();
  let textured = 0;
  const r = 6;
  for (let row = 0; row < 4; row++) for (let col = 0; col < 6; col++) {
    const x = Math.round(14 + (w-29)*col/5), y = Math.round(14 + (h-29)*row/3);
    const center = y*w+x;
    let lo = 255, hi = 0;
    // Centred differences cancel a uniform exposure shift.
    const cost = (offset) => {
      let sum = 0;
      for (let j = -6; j <= 6; j += 3) for (let i = -6; i <= 6; i += 3) {
        const a = center + j*w+i, b = a+offset;
        if (!offset) { lo = Math.min(lo,prev[a]); hi = Math.max(hi,prev[a]); }
        sum += Math.abs((prev[a+1]-prev[a-1])-(now[b+1]-now[b-1]));
        sum += Math.abs((prev[a+w]-prev[a-w])-(now[b+w]-now[b-w]));
      }
      return sum;
    };
    const initial = cost(0);
    if (hi-lo < 24) continue;
    textured++;
    if (initial < 250) continue;
    let best = initial, dx = 0, dy = 0;
    for (let j = -r; j <= r; j++) for (let i = -r; i <= r; i++) {
      const c = cost(j*w+i);
      if (c < best) { best = c; dx = i; dy = j; }
    }
    if (best > initial*0.55 || Math.hypot(dx,dy) < 2) continue;
    const key = dx + 20*dy;
    const vote = votes.get(key) || { count:0, regions:new Set() };
    vote.count++;
    vote.regions.add((row<2 ? 0 : 2)+(col<3 ? 0 : 1));
    votes.set(key,vote);
  }
  return [...votes.values()].some(v => v.count >= Math.max(6, textured*0.5) && v.regions.size >= 3);
}

export class MotionCheck {
  reset() {
    this.count = 0;
    this.last = -Infinity;
    this.until = -Infinity;
  }
  constructor() { this.reset(); }
  update(det, t) {
    if (t < this.last || t-this.last > 0.6) this.reset();
    // prev1 and prev2 are the latest and preceding luma planes after detect().
    if (det.frames >= 2 && t > this.last) {
      const moved = globalShift(det.prev2, det.prev1, det.w, det.h);
      this.count = moved ? this.count+1 : 0;
      if (this.count >= 2) this.until = t + 0.22;
      this.last = t;
    }
    return t < this.until;
  }
}
