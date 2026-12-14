# Downloaded archives are cached on this Mac only. Extract a fresh private runtime
# after checksum verification. No system Python, pip or Homebrew required.
sha() { /usr/bin/shasum -a 256 "$1" | /usr/bin/cut -d ' ' -f 1; }
archive() {
  local name="$1" expected="$2" url="$3" dest="$cache/$1"
  if [[ -f "$dest" && $(sha "$dest") == "$expected" ]]; then return 0; fi
  printf '首次準備 %s，正在下載並驗證…\n' "${name}"
  curl --proto '=https' --proto-redir '=https' --retry 2 -fSL "$url" -o "${scratch}/${name}.part"
  [[ $(sha "${scratch}/${name}.part") == "$expected" ]] || { printf '%s 雜湊不符，已停止。\n' "${name}" >&2; exit 1; }
  mv "${scratch}/${name}.part" "$dest"
}
prepare_runtime() {
  archive python.tar.gz 2f11b8aa3726bdbd87dd9eb76568412faddf4f47e26913fa45d6a2e424972acd \
    'https://github.com/astral-sh/python-build-standalone/releases/download/20261110/cpython-3.12.16%2B20261110-aarch64-apple-darwin-install_only_stripped.tar.gz'
  archive av.whl 13cc54108dbbc010a15d94692319dd4184ec21cba46616f0517bf589dbdf8143 \
    'https://files.pythonhosted.org/packages/2e/34/b13c48f65a1003dfd95d7578861bd32205775f8ef63a4f152d103bcccc73/av-19.1.0-cp312-abi3-macosx_14_0_arm64.whl'
  archive ffprobe.tgz 27069fc32879761968823c3ce5353d3c6573f5df7d83d40b60bc2d878e886d39 \
    'https://registry.npmjs.org/@ffprobe-installer/darwin-arm64/-/darwin-arm64-5.0.1.tgz'
  tar -xzf "$cache/python.tar.gz" -C "$scratch"
  /usr/bin/unzip -oq "$cache/av.whl" -d "$scratch/python/lib/python3.12/site-packages"
  tar -xzOf "$cache/ffprobe.tgz" package/ffprobe > "$scratch/ffprobe"
  chmod 700 "$scratch/ffprobe"
}

prepare_vision() {
  archive numpy-2.2.6.whl 894b3a42502226a1cac872f840030665f33326fc3dac8e57c607905773cdcde3 https://files.pythonhosted.org/packages/3c/65/4baa99f1c53b30adf0acd9a5519078871ddde8d2339dc5a7fde80d9d87da/numpy-2.2.6-cp312-cp312-macosx_14_0_arm64.whl
  /usr/bin/unzip -oq "$cache/numpy-2.2.6.whl" -d "$scratch/python/lib/python3.12/site-packages"
  archive opencv-4.12.0.88.whl 1e58d664809b3350c1123484dd441e1667cd7bed3086db1b9ea1b6f6cb20b50e https://files.pythonhosted.org/packages/f7/7d/414e243c5c8216a5277afd104a319cc1291c5e23f5eeef512db5629ee7f4/opencv_python_headless-4.12.0.88-cp37-abi3-macosx_13_0_arm64.whl
  /usr/bin/unzip -oq "$cache/opencv-4.12.0.88.whl" -d "$scratch/python/lib/python3.12/site-packages"
}
