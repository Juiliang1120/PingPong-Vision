"""Independent synthetic truth with nonuniform timestamps, two balls, occlusion and audio."""
import contextlib
import csv
from fractions import Fraction
import io
import json
import math
from pathlib import Path
import subprocess
import tempfile
import unittest

import cv2 as cv
import numpy as np

from ball import analyze
from orange import Candidate, Detector, Tracker, calibrate, sample_ball
from studio import Preview, Session

TABLE = [[410,480],[1460,480],[1700,820],[220,820]]
SETTINGS = dict(width=1920,height=1080,diameter=18,hsv=[16,230,250],table=TABLE,
                roi=[[80,40],[1860,990]],exclude=[[[200,100],[1750,300]]])


def truth(i):
    if i in (0,1,18,19,46,47):
        return None
    return (240+24*i,440+3*i)


def picture(i):
    img = np.full((1080,1920,3),(84,63,40),np.uint8)
    cv.fillConvexPoly(img,np.array(TABLE),(149,95,25))
    cv.circle(img,(900,720),9,(15,136,252),-1)  # static orange distractor
    cv.circle(img,(480+14*i,200),9,(15,136,252),-1)
    cv.circle(img,(1500-7*i,410),8,(250,250,250),-1)
    if truth(i):
        cv.ellipse(img,truth(i),(16 if 25<=i<=29 else 9,9),0,0,360,(15,136,252),-1)
    return img


def clip(path, count=48):
    cmd = ["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","bgr24","-s","1920x1080",
           "-r","120","-i","-","-f","lavfi","-i","sine=duration=0.45:sample_rate=48000",
           "-vf","settb=1/2400,setpts=PTS+mod(N\\,2)","-enc_time_base","1:2400",
           "-fps_mode","passthrough","-video_track_timescale","2400","-c:v","libx265",
           "-threads","2","-pix_fmt","yuv420p10le","-tag:v","hvc1","-preset","ultrafast",
           "-x265-params","pools=none:frame-threads=1:log-level=error:keyint=12:bframes=3",
           "-c:a","aac",str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for i in range(count):
            proc.stdin.write(picture(min(i,47)).tobytes())
        proc.stdin.close()
        assert proc.wait()==0


class Tests(unittest.TestCase):
    def test_sample_and_geometry(self):
        p = sample_ball(picture(3),truth(3),(321,449))
        self.assertEqual(p["diameter"],18)
        self.assertTrue(12 <= p["hsv"][0] <= 18)
        with self.assertRaises(ValueError):
            sample_ball(picture(0),(70,500),(80,500))
        for invalid in [dict(table=TABLE[::-2]),dict(table=[TABLE[i] for i in (0,2,1,3)]),
                        dict(roi=[[0,0],[8000,1000]]),dict(diameter=float("nan"))]:
            with self.assertRaises(ValueError):
                calibrate(SETTINGS | invalid,1920,1080)

    def test_static_exclusion_and_roi(self):
        detector = Detector(SETTINGS)
        self.assertFalse(detector.detect(picture(0)))
        self.assertFalse(detector.detect(picture(1)))
        self.assertEqual(len(detector.detect(picture(2))),1)
        other = Detector(SETTINGS | dict(roi=[[330,300],[1750,1000]]))
        other.detect(picture(0))
        self.assertFalse(other.detect(picture(2)))

    def test_motion_association_and_clock_breaks(self):
        tr = Tracker(SETTINGS)
        def one(x,y=540,score=.88):
            return Candidate(x,y,score,18,18)
        self.assertFalse(tr.step(0,0,[one(380)]))
        self.assertEqual(len(tr.step(1,1/120,[one(400)])),2)
        self.assertEqual(tr.step(2,2/120,[one(420),one(750,score=.99)])[0][3],420)
        self.assertFalse(tr.step(3,3/120,[one(1200)]))
        self.assertFalse(tr.step(4,None,[one(460)]))
        self.assertFalse(tr.step(5,5/120,[one(480)]))
        self.assertFalse(tr.step(6,5/120,[one(500)]))
        self.assertFalse(tr.step(7,7/120,[one(520),one(520,542)]))

    def test_pale_motion_cannot_seed(self):
        cfg = calibrate(SETTINGS,1920,1080)
        detector, tracker = Detector(cfg), Tracker(cfg)
        pale = cv.cvtColor(np.uint8([[[16,108,205]]]),cv.COLOR_HSV2BGR)[0,0].tolist()
        for i in range(6):
            im = np.full((1080,1920,3),30,np.uint8)
            cv.circle(im,(450+i*14,380),9,pale,-1)
            candidates = detector.detect(im)
            if i:
                self.assertTrue(candidates)
                self.assertFalse(candidates[0].core)
            self.assertFalse(tracker.step(i,i/120,candidates))

    def test_long_gap_is_not_bridged(self):
        tr = Tracker(SETTINGS)
        def point(i):
            return [Candidate(400+i*8,520,.95,18,18)]
        tr.step(0,0,point(0))
        self.assertEqual(tr.step(1,1/120,point(1))[0][1],1)
        for i in range(2,6):
            self.assertEqual(tr.step(i,i/120,[]),[])
        self.assertEqual(tr.step(6,6/120,point(6)),[])
        self.assertEqual(tr.step(7,7/120,point(7))[0][1],2)

    def test_interrupted_and_failed_are_not_missing(self):
        from test_decode import ff
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/"short.mp4"
            ff("-f","lavfi","-i","color=size=192x112:rate=120","-frames:v",8,"-c:v","libx264",path)
            for state in ["review","interrupted"]:
                with self.subTest(state=state),contextlib.redirect_stdout(io.StringIO()):
                    out = root/state
                    out.mkdir()
                    # Wrong resolution triggers processing errors, never a silent miss.
                    summary = analyze(path,out,SETTINGS,cancelled=lambda:state=="interrupted")
                    self.assertEqual(summary["audit"],state)
                    self.assertEqual(summary["counts"]["missing"],0)
                    self.assertEqual(summary["counts"]["error"],8 if state=="review" else 0)
                    self.assertFalse((out/".playback.sqlite").exists())

    def test_hevc_vfr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/"合成 120.MOV"
            clip(path)
            out = root/"run"
            out.mkdir()
            with contextlib.redirect_stdout(io.StringIO()):
                summary = analyze(path,out,SETTINGS)
            report = json.loads((out/"report.json").read_text())
            self.assertEqual(summary["audit"],"verified",report)
            self.assertEqual(report["source"]["video"]["pix_fmt"],"yuv420p10le")
            self.assertEqual((report["min_interval"],report["max_interval"]),("19/2400","7/800"))
            self.assertGreater(report["source"]["audio_packets"],0)
            self.assertEqual(summary["processed"],48)
            with (out/"ball.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows),48)
            tp = fp = fn = 0
            for i,row in enumerate(rows):
                self.assertEqual(int(row["index"]),i)
                self.assertEqual((int(row["raw_pts"])-int(rows[0]["raw_pts"]))*Fraction(row["raw_time_base"]),Fraction(20*i+i%2,2400))
                observed = row["status"]=="observed"
                good = bool(observed and truth(i) and math.dist(truth(i),(float(row["x"]),float(row["y"]))) <= 5)
                tp += good
                fp += observed and not good
                fn += bool(truth(i)) and not good
            print("Synthetic TP, FP, FN",tp,fp,fn,summary)
            self.assertEqual((tp,fp,fn),(42,0,0))
            self.assertEqual([i for i,row in enumerate(rows) if row["status"]=="estimated"],[18,19])
            self.assertLess(float(rows[18]["confidence"]),.51)
            self.assertNotEqual(float(rows[18]["x"]),240+24*18) # interpolation uses unequal PTS
            with contextlib.closing(Preview(path,None,root)) as viewer:
                session = Session(viewer,root,{})
                session.out,session.summary = out,summary
                for i in (47,2,3,18,13,0):
                    frame = session.inspect(i)
                    self.assertEqual(frame["pts"],int(rows[i]["raw_pts"]))
                    self.assertEqual(frame["track"]["kind"],rows[i]["status"])
                path.touch()
                with self.assertRaises(ValueError):
                    viewer.get(0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
