#!/bin/bash
# Run under Bash 3.2 and later. Exercise the first-run branch without a network.
set -euo pipefail
cd "$(dirname "$0")"
source ./runtime.sh
root=$(mktemp -d "${TMPDIR:-/tmp}/ppv-runtime.XXXXXXXX")
trap 'rm -rf -- "$root"' EXIT
cache="$root/首次 下載"
scratch="$root/暫存 檔"
mkdir "$cache" "$scratch"
curl() {
  # The destination follows -o. Fail if the cache case makes a second request.
  [[ "${!#}" == "$scratch/python.tar.gz.part" && ! -f "$root/called" ]] || exit 9
  touch "$root/called"
  printf 'abc' > "${!#}"
}
expected=ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad
archive python.tar.gz "$expected" https://example.invalid > "$root/first"
grep -Fx '首次準備 python.tar.gz，正在下載並驗證…' "$root/first"
[[ $(sha "$cache/python.tar.gz") == "$expected" ]]
archive python.tar.gz "$expected" https://example.invalid > "$root/repeat"
[[ ! -s "$root/repeat" ]]
# A bad download must not overwrite the last verified archive.
mv "$root/called" "$root/previous"
if (archive python.tar.gz invalid https://example.invalid) > "$root/bad" 2>&1; then exit 1; fi
grep -Fx 'python.tar.gz 雜湊不符，已停止。' "$root/bad"
[[ $(sha "$cache/python.tar.gz") == "$expected" ]]
echo 'PASS'
