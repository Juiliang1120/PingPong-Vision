"""Independent FFmpeg CLI pixel cross-check for 8-bit planar YUV test footage."""
import argparse
import csv
from pathlib import Path
import subprocess
import zlib


def check(movie, report):
    with (report/"frames.csv").open() as f:
        rows = csv.DictReader(f)
        command = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
                   "-f", "mov", "-ignore_editlist", "1", "-threads", "2", "-noautorotate",
                   "-i", str(movie.resolve()), "-map", "0:V:0", "-vf", "extractplanes=y",
                   "-fps_mode", "passthrough", "-threads", "1", "-f", "rawvideo", "-"]
        count = 0
        with subprocess.Popen(command, stdout=subprocess.PIPE) as p:
            try:
                for row in rows:
                    if row["pixel_format"] not in {"yuv420p", "yuv422p", "yuv444p"}:
                        raise ValueError("expected 8-bit planar YUV")
                    size = int(row["width"]) * int(row["height"])
                    pixels = p.stdout.read(size)
                    if (int(row["index"]) != count or len(pixels) != size or
                            f"{zlib.crc32(pixels):08x}" != row["luma_crc32"]):
                        raise ValueError(f"luma mismatch at frame {count}")
                    count += 1
                if not count or p.stdout.read(1) or p.wait():
                    raise ValueError("reference count or FFmpeg error")
            finally:
                if p.poll() is None:
                    p.kill()
        return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    print(f"Matched {check(args.movie, args.report)} native luma CRCs in order")
