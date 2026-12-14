"""Build the Phase 2A Mac command package. No user data or downloaded binaries."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

here = Path(__file__).resolve().parent
root = here.parents[1]
prefix = "PingPong-Vision-Phase2A-2/"
manifest = []
files = [here/name for name in ("Start.command", "runtime.sh", "README.md")]
files += [root/"offline"/name for name in ("source.py", "decode.py", "report.py",
                                         "requirements.txt", "check_luma.py", "test_decode.py")]
files += [root/name for name in ("LICENSE", "THIRD_PARTY_NOTICES.md")]
with ZipFile(sys.argv[1], "w", ZIP_DEFLATED) as z:
    for path in files:
        z.write(path, prefix+path.name)
        manifest.append(f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    z.writestr(prefix+"SHA256SUMS", "".join(manifest))
