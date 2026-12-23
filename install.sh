#!/bin/zsh
# Builds the app and puts it in Applications. Use --update to replace an earlier copy of this same app.
set -e; cd "$(dirname "$0")"; APP="/Applications/Jarvis Private.app"; zsh ./build.sh
if [ -e "$APP" ]; then
  [[ "$1" == --update ]] || { echo "Jarvis Private is already in Applications. Run ./install.sh --update to replace it."; exit 1; }
  [[ "$(defaults read "$APP/Contents/Info" CFBundleIdentifier 2>/dev/null)" == local.jarvis-private.app ]] || { echo "The app in Applications is a different one, so it was left alone."; exit 1; }
  pgrep -f "$APP/Contents/MacOS/JarvisPrivate" >/dev/null && { echo "Please quit Jarvis Private first."; exit 1; }
  rm -rf "$APP"
fi
cp -R "build/Jarvis Private.app" /Applications/; mkdir -p "$HOME/Jarvis Private/Notes"; cp app/guide.md "$HOME/Jarvis Private/Read me.md"; cp "Remove Jarvis Private.command" "$HOME/Jarvis Private/"; chmod +x "$HOME/Jarvis Private/Remove Jarvis Private.command"
echo "Installed. Open Jarvis Private from Applications and click Allow for the microphone."
