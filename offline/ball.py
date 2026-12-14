"""Phase 2B analysis, independent from the local viewer."""
import argparse
from collections import Counter
import csv
from dataclasses import asdict
from fractions import Fraction
import json
from pathlib import Path
import sqlite3
import tempfile
import time

from decode import audit
from orange import Detector, Tracker, calibrate, pixels
from report import write_report


def write_json(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, indent=2)+"\n", encoding="utf8")
    temp.replace(path)


def analyze(movie, out, settings, *, on_frame=None, **kwargs):
    start = time.monotonic()
    cfg = calibrate(settings, settings["width"], settings["height"])
    detector, tracker = Detector(cfg), Tracker(cfg)
    write_json(out/"calibration.json", cfg)
    db = sqlite3.connect(out/"tracks.sqlite")
    db.execute("""create table tracks (idx integer primary key, pts integer, base text,
        playback integer, playback_base text, pos integer, kind text, segment integer,
        x real, y real, confidence real, candidates text)""")
    previous = None
    last_index = None
    observations = 0

    def visit(sample):
        nonlocal previous, last_index, observations
        i, frame, t = sample.index, sample.frame, sample.raw_time
        if last_index != i-1:
            detector.reset()
            tracker.reset()
            previous = None
        candidates = detector.detect(pixels(frame))
        raw = json.dumps([asdict(c) for c in candidates],separators=(",",":"))
        db.execute("""insert into tracks(idx,pts,base,playback,playback_base,pos,kind,candidates)
                      values (?,?,?,?,?,?,'missing',?)""",
                   (i, frame.pts, str(frame.time_base), sample.playback_pts,
                    str(sample.playback_base), sample.position, raw))
        if i % 250 == 0:
            db.commit()
        patches = tracker.step(i,t,candidates)
        observations += len(patches)
        for k,seg,kind,x,y,score in patches:
            db.execute("update tracks set kind=?,segment=?,x=?,y=?,confidence=? where idx=?",
                       (kind,seg,x,y,score,k))
            # A new segment emits two seeds. Only bridge observations in the same segment.
            if previous and previous[1] == seg and k > previous[0]+1:
                j,_,old_t,ox,oy,old_score = previous
                for idx,pts,base in db.execute("select idx,pts,base from tracks where idx>? and idx<?",(j,k)):
                    alpha = float((pts*Fraction(base)-old_t)/(t-old_t))
                    px,py = ox+alpha*(x-ox), oy+alpha*(y-oy)
                    if tracker.allowed(px,py):
                        db.execute("""update tracks set kind='estimated',segment=?,x=?,y=?,
                                   confidence=? where idx=?""",
                                   (seg,round(px,3),round(py,3),round(min(score,old_score)*.5,4),idx))
            previous = (k,seg,t,x,y,score)
        last_index = i
        if on_frame is not None:
            on_frame(sample, candidates, patches[-1] if patches else None, observations)

    try:
        result = audit(movie,out,visit=visit,ball=True,**kwargs)
        db.commit()
        counts = Counter(observed=0,estimated=0,missing=0,error=0)
        with (out/"frames.csv").open() as src, (out/"ball.csv").open("w",newline="") as dest:
            writer = csv.writer(dest)
            writer.writerow(["index","raw_pts","raw_time_base","pts","time_base","status",
                             "segment","x","y","confidence","candidates"])
            for row in csv.DictReader(src):
                i = int(row["index"])
                track = db.execute("select kind,segment,x,y,confidence,candidates from tracks where idx=?",(i,)).fetchone()
                if row["status"] != "ok" or not track:
                    track = ("error",None,None,None,None,"[]")
                    db.execute("delete from tracks where idx=?",(i,))
                counts[track[0]] += 1
                writer.writerow([i,row["raw_pts"],row["raw_time_base"],row["pts"],row["time_base"],*track])
        db.commit()
        summary = dict(audit=result["status"], decoded=result["decoded"], processed=result["processed"],
                       paired=result["paired"], declared=result.get("source",{}).get("raw_declared_frames"),
                       counts=counts, segments=tracker.segment, seconds=round(time.monotonic()-start,3),
                       capture_clock=None, confidence="heuristic, not a calibrated probability",
                       coordinates="display-oriented pixels, origin top left")
        write_json(out/"ball.json",summary)
        result["ball_counts"] = counts
        write_report(out,result,movie.name)
        print(json.dumps(summary,ensure_ascii=False),flush=True)
        return summary
    finally:
        db.close()


def arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("movie", type=Path)
    parser.add_argument("--reports",type=Path,default=Path.home()/"PingPong-Vision-Reports")
    parser.add_argument("--ffprobe",default="ffprobe")
    parser.add_argument("--stream",type=int)
    parser.add_argument("--threads",type=int,choices=range(1,9),default=2)
    return parser


def prepare(args):
    path = args.movie.expanduser().resolve()
    if not path.is_file() or path.suffix.lower() not in (".mov",".mp4"):
        raise ValueError("請選擇本機 MOV 或 MP4")
    args.reports.mkdir(exist_ok=True,parents=True)
    return path, dict(probe=args.ffprobe,stream=args.stream,threads=args.threads)


if __name__ == "__main__":
    parser = arguments()
    parser.add_argument("--config",type=Path,required=True)
    args = parser.parse_args()
    path,opts = prepare(args)
    out = Path(tempfile.mkdtemp(prefix="orange-",dir=args.reports))
    print(out,flush=True)
    data = analyze(path,out,json.loads(args.config.read_text()),**opts)
    raise SystemExit({"verified":0,"interrupted":130}.get(data["audit"],2))
