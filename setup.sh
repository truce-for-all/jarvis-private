#!/bin/zsh
# Sets up everything except the language model and the app itself. Safe to run again: finished steps are skipped.
# Everything goes into one folder. It never asks for a password and never installs system software.
set -e; cd "$(dirname "$0")"; export JARVIS_ASSETS="${JARVIS_ASSETS:-$HOME/Library/Application Support/Jarvis Private}"; A="$JARVIS_ASSETS"
[[ "$(uname -s)-$(uname -m)" == Darwin-arm64 ]] || { echo "This code needs a Mac with an Apple chip. See AGENTS.md for other computers."; exit 1; }
miss=(); xcrun -f swiftc >/dev/null 2>&1 || miss+=("Apple's Command Line Tools: xcode-select --install"); command -v uv >/dev/null || miss+=("uv: brew install uv"); command -v brew >/dev/null || miss+=("Homebrew: see brew.sh")
command -v brew >/dev/null && [ ! -x "$(brew --prefix)/bin/llama-server" ] && miss+=("llama.cpp: brew install llama.cpp")
if (( $#miss )); then echo "Please install these first, then run this again:"; printf '  %s\n' "${miss[@]}"; exit 1; fi
if [[ "$1" == --dry-run ]]; then echo "Would set up in: $A"; python3 -I -c "import sys; sys.path.insert(0,'setup'); sys.argv=['fetch','--dry-run']; import fetch; fetch.main()"; exit 0; fi
mkdir -p "$A/models" "$A/runtime" "$A/speech"; chmod 700 "$A"; PY="$A/runtime/python/bin/python3.12"
if [ ! -x "$PY" ]; then uv python install 3.12 --install-dir "$A/runtime/python-dist" --no-bin; mv "$A"/runtime/python-dist/cpython-3.12.*(/[1]) "$A/runtime/python"; rm -f "$A/runtime/python/lib/python3.12/EXTERNALLY-MANAGED"; fi
uv pip install -q --python "$PY" --break-system-packages -r setup/requirements.txt; echo "Python: ready"
zsh setup/llama.sh "$A"; "$PY" setup/fetch.py; [ -f "$A/models/models.json" ] || echo '{"default": null, "models": {}}' > "$A/models/models.json"
echo "Ready. Next: add a model with setup/models.py, score it with tests/contest.py, then run install.sh"
