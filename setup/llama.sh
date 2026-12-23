#!/bin/zsh
# Makes a private copy of Homebrew's llama-server that doesn't change when Homebrew updates. Homebrew's own files are only read.
set -e; D="$1/runtime/llama"; B=$(brew --prefix); [ -x "$D/llama-server" ] && { echo "Model runner: already there"; exit 0; }
T="$D.new"; rm -rf "$T"; mkdir -p "$T"; cd "$T"
cp -L "$B/bin/llama-server" .; cp -L "$B"/opt/ggml/libexec/*.so .
n=-1; while [ $n -ne $(ls | wc -l) ]; do n=$(ls | wc -l)          # copy what each file needs, until nothing new turns up
  for f in *; do otool -L "$f" | awk 'NR>1{print $1}' | { grep -E "^(@rpath|$B)" || true; } | while read d; do b=${d:t}; [ -e "$b" ] && continue
    for p in "$d" "$B/opt/llama.cpp/lib/$b" "$B/opt/ggml/lib/$b"; do [ -e "$p" ] && { cp -L "$p" "$b"; break; }; done; done; done; done
chmod u+w *
for f in *.dylib; do install_name_tool -id "@loader_path/$f" "$f" 2>/dev/null; done
for f in *; do otool -L "$f" | awk 'NR>1{print $1}' | { grep -E "^(@rpath|$B)" || true; } | while read d; do install_name_tool -change "$d" "@loader_path/${d:t}" "$f" 2>/dev/null; done; done
python3 -I - "$T" "$B" <<'P'
import glob, re, sys
for f in glob.glob(sys.argv[1] + "/*"):                            # stop it looking for plug-ins in Homebrew's folder
    b = open(f, "rb").read(); n = re.sub(re.escape(sys.argv[2].encode()) + rb"/Cellar/ggml/[^/\x00]+/libexec", lambda m: b"/var/empty/none".ljust(len(m[0]), b"_"), b)
    if n != b: open(f, "wb").write(n)
P
for f in *; do codesign -f -s - "$f" 2>/dev/null; done
if otool -L * | grep -v ":$" | grep -E "$B|@rpath" >&2; then echo "Some parts still point at Homebrew" >&2; exit 1; fi
cp "$B/opt/llama.cpp/LICENSE" LICENSE-llama.cpp 2>/dev/null || true
cd /; mv "$T" "$D"; "$D/llama-server" --version 2>&1 | head -1; "$D/llama-server" --list-devices 2>&1 | tail -1
