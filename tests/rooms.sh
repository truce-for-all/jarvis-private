#!/bin/zsh
# The simulated room, several scenes side by side. Usage: [SCENES="story interrupt"] rooms.sh "leak=0.3 delay=100 voice=Samantha" ...
PY="${JARVIS_ASSETS:-$HOME/Library/Application Support/Jarvis Private}/runtime/python/bin/python3.12"; T=$(mktemp -d); i=0
for a in "$@"; do for s in ${=SCENES:-basics,confirm story interrupt}; do i=$((i+1)); "$PY" -B tests/room.py script scenes=$s ${=a} > $T/$i 2>&1 &; done; wait; done
cat $T/*(n) | cut -c1-330; rm -r $T
