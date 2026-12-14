"""Build the Mac Vision-only ZIP from the locked dependencies and verified models."""
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[2]
assets = Path(__file__).resolve().parent
vendor = Path("node_modules/@mediapipe/tasks-vision")
files = {name: assets / name for name in ("Start.command", "inspect.mjs", "README.md")}
for name in ["server.js", "build-id.js", "save-server.js", "update-check.js", "clip-retime.js",
             "package.json", "release.json", "LICENSE", "LICENSES/Apache-2.0.txt", "THIRD_PARTY_NOTICES.md"]:
    files["vision/"+name] = root / name
for name in subprocess.check_output(["git", "ls-files", "public"], cwd=root, text=True).splitlines():
    if name not in ("public/bench.html", "public/js/bench.js"):
        files["vision/"+name] = root / name
for name in ("lite", "full"):
    model = f"public/models/pose_landmarker_{name}.task"
    files["vision/"+model] = root / model
for path in [vendor/"vision_bundle.mjs", vendor/"package.json",
             *(p.relative_to(root) for p in sorted((root/vendor/"wasm").glob("vision_wasm_*")))]:
    files["vision/"+str(path)] = root/path
manifest = []
prefix = "PingPong-Vision-Mac/"
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED) as z:
    for name, src in files.items():
        data = src.read_bytes()
        if name in ("vision/public/index.html", "vision/public/replay.html"):
            data = data.replace(b'<html lang="ko">', b'<html lang="zh-TW" data-edition="mac">')
        manifest.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
        if name.endswith(".html"):
            z.writestr(prefix+name, data)
        else:
            z.write(src, prefix+name)
    z.writestr(prefix+"SHA256SUMS", "".join(manifest))
