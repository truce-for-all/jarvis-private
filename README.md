# Jarvis Private

A voice assistant that runs entirely on your own computer, with the internet off. Say "Hey Jarvis", and it talks back.

It keeps notes, to-dos, timers and reminders, does exact sums, reads your files, opens apps, remembers what you tell it, and has six personalities plus any you write. macOS blocks its network access completely, and the app shows whether that block is really on.

## Set it up with your AI
Paste this into an AI that can run commands on your computer, such as Claude Code:

```
Set up this private voice assistant on my computer:
https://github.com/truce-for-all/jarvis-private

Download the project, read AGENTS.md, and follow it. I'm not technical, so explain things simply and ask me before you download or install anything big.
```

A normal chat website can read the link, but it can't install anything. If you've already downloaded the project, open your AI in its folder and say: "Read AGENTS.md and set this up for me."

Your AI checks your computer, looks up current models that fit, tells you the download size, tests them and installs the best one. You'll be asked before anything is downloaded or installed.

| Your computer | What to expect |
|---|---|
| Mac with an Apple chip, macOS 14 or later, 16 GB of memory or more | This code should work |
| Mac with an Apple chip and 8 GB | Only very small models will fit. Untested |
| Windows, Linux or an Intel Mac | Your AI has to rebuild parts of it. Untested. `AGENTS.md` lists which |

Prefer to start from scratch? Use [PROMPT.md](PROMPT.md).

## How the first one scored
One Mac mini (M4, 16 GB), December 2026, 60 requests:

| Model | Correct | Typical start |
|---|---|---|
| Nemotron 3.5 Bolt E4B | 59 | 1.7 s |
| Qwen3.5 4B | 58 | 2.4 s |
| Gemma 4 12B * | 58 | 2.1 s |
| Qwen3.5 9B * | 57 | 2.9 s |

\* Tested on a slightly earlier version. Faults were fixed using 40 of these requests, so the scores are a little flattering. When you speak, add about 0.7 seconds. Newer models may well be better, which is why your AI runs the contest again.

## Please know
- An AI wrote this code, and it has only run on one computer. Look it over, or have your AI do so, before you trust it.
- It can state wrong facts confidently.
- It refuses files that look like passwords or keys, but that check can't be perfect.
- Apps it opens for you keep their normal internet access.
- **Personal use only**, because of the "Hey Jarvis" wake word. See [THIRD_PARTY.md](THIRD_PARTY.md).

## Removing it
Quit it, then double-click **Remove Jarvis Private** in the `Jarvis Private` folder in your home folder. It asks before deleting each part.
