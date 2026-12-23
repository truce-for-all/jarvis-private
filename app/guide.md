# Jarvis Private

A voice assistant that lives entirely on this Mac.

## Opening and closing
- Open **Jarvis Private** from your Applications folder. The first time, click **Allow** when macOS asks about the microphone.
- Closing the window doesn't stop it. Look for the small grid of dots in the menu bar.
- To quit, click that icon and choose **Quit Jarvis Private**.
- To start talking without "Hey Jarvis", press **Control + Option + Space**, or click the big circle.

## Talking to it
- Say "Hey Jarvis", wait for the chime, and talk. After an answer you have 8 seconds to reply without saying it again.
- Talk over it to interrupt. Say "stop" to end it.
- If it misses you, open Settings and move "How easily it wakes" to the right.

## Changing things
- **Voice:** Personalities, then pick one, or "Write your own" to choose any of the 14 voices.
- **Model:** Settings, then Model.
- **Microphone and speaker:** Settings. "Choose for me" prefers a conference speaker.

## Where things are kept
- Notes: the `Jarvis Private/Notes` folder in your home folder, as ordinary files.
- Everything else: `Library/Application Support/Jarvis Private` in your home folder.

## What is and isn't blocked
- macOS refuses every network connection from Jarvis and from the programs and scripts it starts. The bottom of the side bar shows whether that is really on.
- Apps it opens for you, and shortcuts from the Shortcuts app, are run by macOS and keep their normal internet access.
- It reads only your Desktop, Documents, Downloads, its own notes, and folders you add under Connections. It refuses files that look like passwords, recovery codes or keys. That check is careful but can't be perfect, so don't rely on it as your only protection.
- Your chats are saved as text so you can search them. You can delete them on the Memory page. Your voice is never saved.

## Removing it
Quit it, then double-click **Remove Jarvis Private** in the `Jarvis Private` folder in your home folder. It asks before deleting each part.
