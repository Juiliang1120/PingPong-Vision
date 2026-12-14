"""Generate disposable reference clips with FFmpeg 7 and check real demux/decode."""
import contextlib
import csv
from fractions import Fraction as Q
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zlib

from decode import audit


def ff(*args):
    return subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-threads", "2", *map(str, args)])


def read(file):
    with file.open() as f:
        return list(csv.DictReader(f))


class DecodeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def movie(self, name="test.mp4", fps=120, count=16, size="192x112", hevc=False,
              extra=(), inputs=(), source="testsrc2"):
        path = self.root/name
        codec = (["-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
                  "-x265-params", "pools=none:frame-threads=1:log-level=error:bframes=3"]
                 if hevc else ["-c:v", "libx264", "-bf", "3"])
        ff("-f", "lavfi", "-i", f"{source}=size={size}:rate={fps}", *inputs,
           "-frames:v", count, *codec, "-threads", 2, "-preset", "veryfast",
           "-fps_mode", "passthrough", "-movflags", "+faststart", *extra, path)
        return path

    def run_audit(self, path, **kwargs):
        self.out = Path(tempfile.mkdtemp(dir=self.root))
        with contextlib.redirect_stdout(io.StringIO()):
            data = audit(path, self.out, **kwargs)
        self.assertFalse((self.out/".playback.sqlite").exists())
        self.rows = read(self.out/"frames.csv")
        return data

    def verified(self, path, n, **kwargs):
        data = self.run_audit(path, **kwargs)
        self.assertEqual(data["status"], "verified", data)
        for name in ["decoded", "processed", "paired"]:
            self.assertEqual(data[name], n)
        self.assertEqual(data["processed_percent"], 100)
        self.assertIsNone(data["capture_clock"])
        self.assertEqual([int(r["index"]) for r in self.rows], list(range(n)))
        self.assertEqual([int(r["playback_index"]) for r in self.rows], list(range(n)))
        self.assertEqual(len(set(r["offset"] for r in self.rows)), n)
        return data

    def test_cfr_native_pixels_pts_and_flush(self):
        for fps in [30, 60, 120, 240]:
            with self.subTest(fps=fps):
                path = self.movie(f"{fps}.mp4", fps=fps, count=24)
                seen = []
                self.verified(path, 24, visit=lambda s: seen.append((s.playback_time, s.frame.width)))
                self.assertEqual(seen, [(Q(i, fps), 192) for i in range(24)])
                # FFmpeg CLI independently extracts the active Y bytes in presentation order.
                y = ff("-i", path, "-vf", "extractplanes=y", "-fps_mode", "passthrough", "-f", "rawvideo", "-")
                step = 192*112
                self.assertEqual([r["luma_crc32"] for r in self.rows],
                                 [f"{zlib.crc32(y[i:i+step]):08x}" for i in range(0, len(y), step)])

    def test_hevc_main10_4k_120_mov_and_rotation(self):
        original = self.movie("4k.MOV", count=8, size="3840x2160", hevc=True)
        movie = self.root/"旋轉 90.MOV"
        ff("-display_rotation", "90", "-i", original, "-c", "copy", movie)
        data = self.verified(movie, 8)
        self.assertEqual(data["source"]["video"]["codec_name"], "hevc")
        self.assertEqual(data["mean_playback_fps"], 120)
        for row in self.rows:
            self.assertEqual((row["width"], row["height"]), ("3840", "2160"))
            self.assertEqual(row["pixel_format"], "yuv420p10le")
            self.assertEqual(abs(int(row["rotation"])), 90)

    def test_vfr_nonzero_origin_audio(self):
        path = self.movie("可變速.mov", inputs=["-f", "lavfi", "-i", "sine=d=0.5:r=48000"],
                          extra=["-vf", "setpts=PTS+floor(N/2)+30", "-c:a", "aac"])
        seen = []
        data = self.verified(path, 16, visit=lambda s: seen.append(s.playback_time))
        self.assertEqual(seen, [Q(i+i//2+30, 120) for i in range(16)])
        self.assertEqual((data["min_interval"], data["max_interval"]), ("1/120", "1/60"))
        audio = read(self.out/"audio.csv")
        self.assertTrue(audio)
        self.assertEqual(len(audio), data["source"]["audio_packets"])
        self.assertLess(int(audio[0]["pts"])*Q(audio[0]["time_base"]), seen[0])

    def test_repeated_pixels_slow_playback_no_invented_clock(self):
        # Disable the muxer's edit list so even the final held sample is visible.
        path = self.movie(source="color", extra=["-vf", "setpts=PTS*4", "-use_editlist", "0"])
        data = self.verified(path, 16)
        self.assertEqual(len(set(r["luma_crc32"] for r in self.rows)), 1)
        self.assertEqual(data["mean_playback_fps"], 30)

    def test_raw_rgb_mov(self):
        path = self.root/"未壓縮.mov"
        ff("-f", "lavfi", "-i", "testsrc=size=320x200:rate=60", "-frames:v", 12,
           "-c:v", "rawvideo", "-pix_fmt", "rgb24", path)
        self.verified(path, 12)
        self.assertEqual(self.rows[0]["pixel_format"], "rgb24")

    def test_changed_input_cannot_pass(self):
        path = self.movie()
        def change(s):
            if s.index == 2:
                with path.open("ab") as f:
                    f.write(b"extra")
        data = self.run_audit(path, visit=change)
        self.assertEqual(data["status"], "review")
        self.assertTrue(data["issues"]["source_changed"])

    def test_edit_list_never_drops_hidden_frames(self):
        original = self.movie(count=48)
        path = self.root/"trim.mp4"
        ff("-ss", "0.1", "-i", original, "-c", "copy", path)
        data = self.run_audit(path)
        self.assertEqual(data["status"], "review")
        self.assertEqual(data["decoded"], 48)
        self.assertLess(data["paired"], 48)
        self.assertTrue(data["issues"]["no_playback"])

    def test_failure_and_cancel(self):
        path = self.movie()
        def fail(s):
            if s.index == 7:
                raise ArithmeticError()
        data = self.run_audit(path, visit=fail)
        self.assertEqual((data["status"], data["decoded"], data["processed"], data["failed_frames"]),
                         ("review", 16, 15, 1))
        self.assertEqual(read(self.out/"issues.csv")[0]["index"], "7")
        def interrupt(s):
            if s.index == 5:
                raise KeyboardInterrupt
        self.assertEqual(self.run_audit(path, visit=interrupt)["status"], "interrupted")
        self.assertEqual(len(self.rows), 5)

    def test_truncated_or_not_a_movie(self):
        path = self.movie(count=60)
        path.write_bytes(path.read_bytes()[:path.stat().st_size*2//3])
        data = self.run_audit(path)
        self.assertNotEqual(data["status"], "verified")
        self.assertLess(data["processed"], 60)
        path.write_bytes(b"not a video")
        self.assertEqual(self.run_audit(path)["status"], "failed")

    def test_failed_metadata_command_uses_pyav_and_keeps_audio(self):
        path = self.movie("測試 & <雙人>.mov", inputs=["-f", "lavfi", "-i", "sine=d=0.5:r=48000"],
                          extra=["-c:a", "aac"])
        probe = self.root/"old-probe"
        probe.write_text("#!/bin/sh\necho 'No match for section <bad>' >&2\nexit 1\n")
        probe.chmod(0o700)
        data = self.run_audit(path, probe=str(probe))
        self.assertEqual(data["status"], "review", data)
        self.assertEqual(data["source"]["reference_engine"], "PyAV")
        self.assertEqual((data["processed"], data["paired"]), (16, 16))
        self.assertTrue(read(self.out/"audio.csv"))
        self.assertEqual(data["issues"], {"ffprobe_fallback": 1})
        report = (self.out/"驗收報告.html").read_text()
        self.assertIn("&lt;雙人&gt;", report)
        self.assertIn("No match for section &lt;bad&gt;", report)
        self.assertNotIn(str(self.root), report)
        text = (self.out/"report.json").read_text(encoding="ascii")
        self.assertIn("拍攝", json.loads(text)["capture_note"])

    def test_missing_probe_and_bad_movie_report_diagnosis(self):
        path = self.root/"壞檔.mp4"
        path.write_bytes(b"invalid video")
        data = self.run_audit(path, probe=str(self.root/"no-ffprobe"))
        self.assertEqual(data["status"], "failed")
        report = (self.out/"驗收報告.html").read_text()
        self.assertIn("讀取影片規格失敗", report)
        self.assertIn("無法啟動", report)
        self.assertNotIn('href="playback.csv"', report)
        self.assertNotIn("原始軌宣告格數", report)
        self.assertNotIn(str(self.root), report)

    def test_multi_track_no_silent_guess(self):
        original = self.movie()
        path = self.root/"two.mov"
        ff("-i", original, "-map", "0:v", "-map", "0:v", "-c", "copy", path)
        self.assertEqual(self.run_audit(path)["status"], "failed")
        self.verified(path, 16, stream=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
