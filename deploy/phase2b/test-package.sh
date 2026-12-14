#!/bin/bash
# Check a built ZIP. Mock the system picker and platform, never run Mac binaries here.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dir=$(mktemp -d "${TMPDIR:-/tmp}/ppv-package.XXXXXXXX")
trap 'rm -rf -- "$dir"' EXIT
unzip -q "$1" -d "$dir"
cd "$dir/PingPong-Vision-Phase2B-1"
test -x Start.command
shasum -a 256 -c SHA256SUMS
"$BASH" -n Start.command
"$BASH" -n runtime.sh
cp "$here"/../phase2a/test-{picker,runtime}.sh .
"$BASH" test-picker.sh
"$BASH" test-runtime.sh
