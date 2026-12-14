"""Score the QA outputs against independent stroke labels and 2D bounce centers."""
import hashlib
import json
import math
import os
import re
import statistics
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[2])
raw = Path("evidence/raw/phase1")
labels = Path("data/videos/test_2")
digest = hashlib.sha256((labels/"strokes.json").read_bytes()).hexdigest()
if digest != "c966d06dbef07b35b57a53e44bd9b6d41c07d3a85de2cb7709fdfd8735b53252":
    raise ValueError("Expected Extended OpenTTGames at 36471a7")
strokes = {}
for frame, label in json.loads((labels/"strokes.json").read_text()).items():
    hit = re.match(r"(left|right)_(forehand|backhand)_", label)
    if hit:
        strokes[int(frame)] = {"left": "near", "right": "far"}[hit[1]]
ball = json.loads((labels/"ball_markup.json").read_text())
bounces = sorted(int(f) for f, label in json.loads((labels/"events_markup.json").read_text()).items()
                 if label == "bounce")


def score_shots(events, tol):
    shots = [e["shot"] for e in events if e["type"] == "shot"]
    candidates = sorted((abs(round(s["t"]*120) - f), i, f)
                        for i, s in enumerate(shots) for f, side in strokes.items()
                        if s["side"] == side)
    matched, used = set(), set()
    for dt, i, f in candidates:
        if dt <= tol and i not in matched and f not in used:
            matched.add(i)
            used.add(f)
    n, m, tp = len(shots), len(strokes), len(matched)
    return dict(toleranceFrames=tol, tp=tp, fp=n-tp, fn=m-tp,
                inferred=sum(bool(s.get("inferred")) for s in shots),
                precision=tp/n if n else None, recall=tp/m, f1=2*tp/(n+m))


def score_bounces(events, expected):
    detected = [e["bounce"] for e in events if e["type"] == "bounce"]
    used, errors = set(), []
    for f in bounces:
        dt, i = min(((abs(round(b["t"]*120) - f), i)
                     for i, b in enumerate(detected) if i not in used), default=(7, None))
        if dt > 6:
            continue
        used.add(i)
        g = ball.get(str(f))
        if g and g["x"] >= 0:
            b = detected[i]
            errors.append(math.hypot(b["x"] - g["x"], b["y"] - g["y"]))
    if len(used) != expected:
        raise ValueError("Bounce matches disagree with qa/score.mjs")
    return dict(pairs=len(errors), medianPx=statistics.median(errors) if errors else None,
                meanPx=statistics.mean(errors) if errors else None)


summary = json.loads((raw/"summary.json").read_text())
summary["sha256"]["strokes.json"] = digest
for run in summary["runs"]:
    tag = f'{run["width"]}-{run["rate"]}'
    events = json.loads((raw/f"{tag}.json").read_text())["events"]
    run["shot150ms"] = score_shots(events, 18)
    run["shot50ms"] = score_shots(events, 6)
    run["bounceCenter"] = score_bounces(events, run["bounce"]["tp"])
    print(tag, run["shot150ms"], run["shot50ms"], run["bounceCenter"])
if len(summary["runs"]) != 4:
    raise SystemExit("Waiting for all four upstream runs")
(raw/"baseline.json").write_text(json.dumps(summary, indent=2)+"\n")
