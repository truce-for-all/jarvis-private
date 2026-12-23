#!/bin/zsh
# Builds "Jarvis Private.app" into ./build
set -e; cd "$(dirname "$0")"; A="build/Jarvis Private.app"; rm -rf "$A"; mkdir -p "$A/Contents/MacOS" "$A/Contents/Resources/engine"
swiftc -O -target arm64-apple-macosx14.0 app/main.swift -o "$A/Contents/MacOS/JarvisPrivate"
cp app/Info.plist "$A/Contents/"; cp app/icon.icns "$A/Contents/Resources/"; cp -R app/ui "$A/Contents/Resources/ui"
cp engine/start.py "$A/Contents/Resources/engine/"; mkdir "$A/Contents/Resources/engine/jarvis"; cp engine/jarvis/*.py "$A/Contents/Resources/engine/jarvis/"
codesign -f -s - --identifier local.jarvis-private.app "$A"; echo "built $A"
