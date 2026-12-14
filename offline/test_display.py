"""Check preview colour, range, PNG integrity and isolation from motion detection."""
import base64
from contextlib import closing
from pathlib import Path
import subprocess
import tempfile
import unittest

import av
import cv2 as cv
import numpy as np

from display import describe, png, render
from orange import pixels
from studio import Preview, Session
from source import Sample


def ramp(trc,full=False):
    yuv = np.full((96,320),512,np.uint16)
    for i,v in enumerate([0,256,512,768,1023] if full else [64,283,502,721,940]):
        yuv[:64,i*64:(i+1)*64] = v
    f = av.VideoFrame.from_ndarray(yuv,format="yuv420p10le")
    f.color_primaries=f.colorspace=9
    f.color_range=2 if full else 1
    f.color_trc=trc
    return f


class DisplayTests(unittest.TestCase):
    def test_hlg_pq_and_ranges(self):
        for transfer in (16,18):
            for full in (True,False):
                frame = ramp(transfer,full)
                raw = pixels(frame).copy()
                actual = render(frame)[32,32::64].astype(int)
                self.assertTrue(describe(frame)["hdr"])
                self.assertTrue((np.diff(actual[:,0])>0).all(),actual)
                self.assertLessEqual(np.ptp(actual,axis=1).max(),2)
                self.assertLessEqual(actual[0,0],2)
                self.assertGreaterEqual(actual[-1,0],245)
                self.assertTrue(np.array_equal(raw,render(frame,True)))
        self.assertFalse(np.array_equal(render(ramp(16)),render(ramp(18))))

    def test_no_hdr_assumption(self):
        f = ramp(2)
        self.assertFalse(describe(f)["hdr"])
        self.assertIsNone(describe(f)["transfer"])
        self.assertLessEqual(abs(int(render(f)[32,160,0])-128),2)

    def test_png_roundtrip(self):
        source = np.random.default_rng(12).integers(0,256,(128,192,3),np.uint8)
        f = av.VideoFrame.from_ndarray(source,format="bgr24")
        raw = base64.b64decode(png(f))
        self.assertTrue(raw.startswith(b"\x89PNG"))
        self.assertIn(b"sRGB",raw[:50])
        image=cv.imdecode(np.frombuffer(raw,np.uint8),cv.IMREAD_COLOR)
        np.testing.assert_array_equal(source,image)

    def test_tagged_mov_and_live_preview(self):
        for tag,name in [("arib-std-b67","HLG"),("smpte2084","PQ")]:
            with tempfile.TemporaryDirectory() as temp:
                path = Path(temp)/"test.mov"
                subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=320x180:r=120",
                    "-frames:v","4","-c:v","libx265","-tag:v","hvc1","-pix_fmt","yuv420p10le",
                    "-x265-params",f"pools=none:frame-threads=1:log-level=error:colorprim=9:colormatrix=9:transfer={18 if name=='HLG' else 16}",
                    "-color_primaries","bt2020","-colorspace","bt2020nc","-color_trc",tag,str(path)],check=True)
                with closing(Preview(path,None,Path(temp))) as reader:
                    session = Session(reader,Path(temp),{})
                    f = reader.frame
                    raw = reader.get(0).copy()
                    self.assertEqual(session.state()["color"]["transfer"],name)
                    display = session.inspect(0)
                    self.assertNotEqual(display["image"],session.inspect(0,True)["image"])
                    session.snapshot(Sample(0,f,None,None,f.time_base,None),[],None,0)
                    self.assertEqual(session.latest({})["image"],display["image"])
                    self.assertEqual(session.latest({"index":0}),{})
                    np.testing.assert_array_equal(raw,reader.get(0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
