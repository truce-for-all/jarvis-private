#!/bin/zsh
# Removes Jarvis Private. It touches only the four exact places listed here, and asks before each deletion.
APP="/Applications/Jarvis Private.app"; DATA="$HOME/Library/Application Support/Jarvis Private"; NOTES="$HOME/Jarvis Private"
ask() { printf "%s [y/N] " "$1"; read -r a; [[ "$a" == [yY]* ]]; }
if pgrep -f "$APP/Contents/MacOS/JarvisPrivate" >/dev/null; then echo "Jarvis Private is still open. Quit it from its menu bar icon, then run this again."; exit 1; fi
echo "This removes Jarvis Private from this Mac. Nothing else is touched."
if [[ -d "$APP" ]] && ask "Delete the app?"; then rm -rf "$APP" && echo "App deleted."; fi
if [[ -d "$DATA" ]] && ask "Delete its models, chats, memories, to-dos and reminders ($(du -sh "$DATA" | cut -f1 | tr -d ' '))? This can't be undone."; then rm -rf "$DATA" && echo "Deleted."; fi
if [[ -d "$NOTES" ]] && ask "Delete your notes too ($(ls "$NOTES/Notes" 2>/dev/null | wc -l | tr -d ' ') notes in $NOTES)? This can't be undone."; then rm -rf "$NOTES" && echo "Notes deleted."; else echo "Your notes are still in $NOTES"; fi
defaults delete local.jarvis-private.app 2>/dev/null; tccutil reset All local.jarvis-private.app >/dev/null 2>&1
echo "Finished."
