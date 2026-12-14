"""Deterministic, allow-listed ZIP. No media, reports or runtime binaries."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

here = Path(__file__).resolve().parent
root = here.parents[1]
prefix = "PingPong-Vision-Phase2B-1/"
files = [here/name for name in ("Start.command", "runtime.sh", "README.md")]
files += [root/"offline"/name for name in (
    "source.py", "decode.py", "report.py", "orange.py", "display.py", "ball.py", "studio.py", "studio.html",
    "requirements.txt", "requirements-ball.txt", "test_decode.py", "test_ball.py", "test_studio.py", "test_display.py",
    "public-orange.json", "check_luma.py")]
files += [root/name for name in ("LICENSE", "THIRD_PARTY_NOTICES.md")]
manifest = []


def add(archive, name, data):
    entry = ZipInfo(prefix+name)
    entry.create_system = 3
    entry.external_attr = (0o100755 if name == "Start.command" else 0o100644) << 16
    archive.writestr(entry,data,compress_type=ZIP_DEFLATED)


with ZipFile(sys.argv[1], "w") as archive:
    for path in files:
        data = path.read_bytes()
        add(archive,path.name,data)
        manifest.append(f"{sha256(data).hexdigest()}  {path.name}\n")
    add(archive,"SHA256SUMS","".join(manifest).encode())
