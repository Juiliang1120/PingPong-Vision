"""Run the unmodified upstream QA tools on the pinned OpenTTGames test_2."""
import hashlib
import json
import math
import os
import platform
import subprocess as sp
import sys
import time
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[2])
raw = Path("evidence/raw/phase1")
raw.mkdir(parents=True, exist_ok=True)
sample = next(v for v in json.loads(Path("qa/eval-set.json").read_text())["videos"]
              if v["name"] == "test_2")
video = Path(sample["video"])
markup = Path(sample["markup"])
corners = json.dumps(sample["corners"], separators=(",", ":"))


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def output(*args):
    return sp.check_output(args, text=True).strip()


hashes = {p.name: digest(p) for p in
          [video, markup/"ball_markup.json", markup/"events_markup.json"]}
if hashes != {
    "test_2.mp4": "91df783ab4d26bf350faffaefabe9fb6c172584dfd053a866729b11cc3261c43",
    "ball_markup.json": "db79a74c3fc2299d84668b7bcc98e4a925ccdee839e6ca00a28c16bc91d85c74",
    "events_markup.json": "3b92f5bf459c63bb21dfabd7b68d8cbca215d215ce5a7fc79812cd55453b0e22",
}:
    raise ValueError("Unexpected test_2 inputs")
probe = json.loads(output("ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=codec_name,width,height,time_base,nb_frames,duration,r_frame_rate,avg_frame_rate:frame=pts",
                          "-of", "json", video))
stream = probe["streams"][0]
pts = [f["pts"] for f in probe["frames"]]
if stream["time_base"] != "1/15360" or pts != list(range(0, 3600*128, 128)):
    raise ValueError("Expected 3600 equally spaced 120 Hz source PTS")
gt = json.loads((markup/"ball_markup.json").read_text())
report = dict(platform=platform.platform(), bun=output("bun", "--version"),
              ffmpeg=output("ffmpeg", "-version").splitlines()[0],
              sha256=hashes, bytes=video.stat().st_size, stream=stream,
              decoded=len(pts), ptsStep=128, corners=sample["corners"], runs=[])


def measure(frames):
    tp = fp = fn = labelled = 0
    for fr in frames:
        g = gt.get(str(fr["f"]))
        if g is None:
            continue
        labelled += 1
        ball = fr["ball"]
        visible = g["x"] >= 0
        ok = bool(ball and visible and math.hypot(ball["x"]-g["x"], ball["y"]-g["y"]) <= 20)
        tp += ok
        fp += bool(ball) and not ok
        fn += visible and not ok
    return dict(labelled=labelled, tp=tp, fp=fp, fn=fn,
                precision=tp/(tp+fp) if tp+fp else None, recall=tp/(tp+fn),
                f1=2*tp/(2*tp+fp+fn))


for width, rate in [(640, 60), (640, 120), (960, 60), (960, 120)]:
    tag = f"{width}-{rate}"
    result, score = raw/f"{tag}.json", raw/f"{tag}.score.json"
    cmd = ["bun", "qa/ball-offline.mjs", f"--video={video}", f"--corners={corners}", f"--out={result}"]
    if rate != 60:
        cmd.append(f"--fps={rate}")
    if width != 640:
        cmd.append(f"--procWidth={width}")
    start = time.perf_counter()
    proc = sp.Popen(cmd)
    _, status, usage = os.wait4(proc.pid, 0)
    elapsed = time.perf_counter()-start
    proc.returncode = os.waitstatus_to_exitcode(status)
    if proc.returncode:
        raise sp.CalledProcessError(proc.returncode, cmd)
    frames = json.loads(result.read_text())["frames"]
    if [f["f"] for f in frames] != list(range(0, len(pts), 120//rate)):
        raise ValueError(f"Unexpected coverage for {tag}")
    sp.run(["bun", "qa/score.mjs", result, markup, score], check=True)
    s = json.loads(score.read_text())
    ball = measure(frames)
    if any(s["ball"][k] != ball[k] for k in ("precision", "recall")):
        raise ValueError("Upstream scores differ")
    common = measure([f for f in frames if f["f"] % 2 == 0])
    item = dict(width=width, rate=rate, frames=len(frames), coverage=len(frames)/len(pts),
                wallSeconds=elapsed, fps=len(frames)/elapsed, ballMs=s["perfMs"]["ballMs"],
                cpuPercent=100*(usage.ru_utime+usage.ru_stime)/elapsed,
                wait4MaxRssMiB=usage.ru_maxrss/(1048576 if sys.platform == "darwin" else 1024),
                ball=ball, evenFramesBall=common,
                bounce={k:s["bounce"][k] for k in ("gt", "detected", "tp", "precision", "recall", "f1")},
                shotProxy=s["shotsBetweenBounces"])
    report["runs"].append(item)
    (raw/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
