# Guide for the AI setting this up

You are helping someone install a private, offline voice assistant. Assume they are not technical. Explain simply, and only ask what you can't decide yourself.

## Rules for you
- Tell them the total download size and the licences, and get a yes, before downloading. Get another yes before installing system software or putting anything in Applications. Never ask for their password in chat.
- If there is already a Jarvis on the computer, leave it alone and ask what to do.
- Use official model releases or well-known publishers. Look models up online today; don't rely on memory, and don't assume the models named in README.md are still the best.
- Read the scripts before you run them. Don't weaken a safety rule or a test to make something pass.
- Report test results as they are, including failures and anything you didn't test.

## Which path?
Run `python3 setup/check.py`. It changes nothing.
- `supported_by_this_code: true` (a Mac with an Apple chip): follow **Setting up on a Mac**.
- Anything else: follow **Other computers**.

## Setting up on a Mac
1. `zsh setup.sh --dry-run` says what is missing and how much it would download. It needs Apple's Command Line Tools, Homebrew, uv and llama.cpp. Ask before installing any of them.
2. `zsh setup.sh` installs Python, the speech parts (about 1 GB) and a private copy of the model runner into one folder. Every speech part is checked against a fingerprint. It is safe to run again.
3. **Choose models.** Look for two or three current open chat models that support tool calls and have a GGUF file no bigger than `largest_model_file_gb`. Around 4-bit is a good size. Include one small, quick one. If a model has a small draft model for speed, add that too. For each:
   ```
   PY="$HOME/Library/Application Support/Jarvis Private/runtime/python/bin/python3.12"
   "$PY" setup/models.py add PUBLISHER/REPO FILE.gguf --id short-name --label "Name to show"
   ```
   It shows size and licence and asks first. Only use `--yes` after the person has agreed.
4. **Run the contest**, one model at a time, with nothing heavy running:
   ```
   "$PY" -B tests/contest.py short-name            # 60 requests
   "$PY" -B tests/contest.py short-name CASE --repeat 3   # is a failure real or bad luck?
   ```
   It uses pretend notes and files in a temporary folder, never the person's own. Scores within two or three of each other are a tie, so then prefer the quicker or smaller one. The times leave out about 0.7 seconds for noticing that someone has stopped talking.
5. Show the scores in a small table and recommend one. Then `models.py default ID`, and `models.py remove ID` for the ones they don't want.
6. **Run the tests:**
   ```
   "$PY" -m pytest -q tests/test_core.py tests/test_safety.py tests/test_setup.py
   "$PY" -m pytest -q tests/test_voice.py
   "$PY" -m pytest -q tests/test_engine.py
   zsh tests/rooms.sh "leak=0.3 delay=100 voice=Samantha" "leak=0.7 delay=180 voice=Daniel"
   ```
   `rooms.sh` is a simulated room where the assistant's own voice leaks back into its microphone.
7. `zsh install.sh`, then open the app. macOS asks for the microphone; the person must click Allow.
8. **Have them try it aloud with Wi-Fi off:** a request, a follow-up, interrupting it, "stop", and a yes or no to deleting a note. The simulated room can't replace this.
9. Finish with: how to open and quit it, five things to try, how to change voice and model, how to remove it, the licences, and what was and wasn't tested. `app/guide.md` has most of this.

Everything lives in `~/Library/Application Support/Jarvis Private` and `~/Jarvis Private`. Set `JARVIS_ASSETS` to try the setup somewhere else.

## Other computers
This code won't run on Windows, Linux or Intel Macs as it is. Nobody has tried it there. Use it as the pattern, and use PROMPT.md as the specification.

**Should carry over:** `engine/jarvis/` apart from the items below, `app/ui/`, and most of `tests/`.

**Needs rebuilding:**
| Part | Mac version | What to find |
|---|---|---|
| Network block | `sandbox_init` in `app/main.swift` | Linux: a network namespace or seccomp. Windows: AppContainer without network access, or firewall rules. It must cover child programs. If you can't do it, the app must say the block is off |
| Window, menu bar icon, shortcut, microphone permission | `app/main.swift` | A native shell or web view. Serve the pages from inside the app, not from a port |
| Opening apps and files, clipboard, volume, shortcuts, scripts | `/usr/bin/...` calls in `tools.py` | The system's own commands, always as a fixed list of arguments and never through a shell |
| Folders | `paths.py` | The usual data folder |
| Model runner | `setup/llama.sh` | An official llama.cpp build for their graphics card. The engine talks to it over a Unix socket. If you must use a port, bind it to 127.0.0.1 with the random key |
| Protected folders | `safety.py`, `main.swift` | Add that system's password and browser folders |
| Test voices | `say` in `test_voice.py` and `room.py` | Any other speech program |

## How it works
`main.swift` blocks its own network, then starts `engine/start.py`, which starts `llama-server`. Both inherit the block. The window and engine talk through pipes, the engine and model through a private file socket. No ports are opened.

A request goes: wake word → voice detection → `voice.py` (speech to text) → `brain.py` (model and tools) → `guard.py` (is each sentence true?) → speech, one sentence at a time.

## Things that went wrong once. Please don't undo the fixes
- **It answered itself.** Judging by loudness failed. `echo.py` now works out how its own voice comes back into the microphone and removes it. Always run `rooms.sh` after touching sound.
- **Slow sound code breaks timing.** Anything in the microphone loop must finish well within 32 ms on average, or be limited like `someone_else` is.
- **Text in files gave orders.** After reading a file, note or the clipboard, an action the person didn't ask for is refused, not offered.
- **"Text Priya" became a to-do.** An impossible request must be admitted, not turned into something else.
- **Invented times.** If nobody said when, it asks.
- **False claims.** The app writes "I've added…" lines from what the tool really did. Anything the model says about its own actions is checked.
- **Raw commands read aloud.** Some models print tool calls as text. `LEAK` in `brain.py` catches that.
- **Slow new chats.** The fixed instructions come first in the prompt, then personality, memories and time. Changing that order makes every answer slower.

## Limits to tell people about
- It can state wrong facts confidently.
- The password-file check is careful but not perfect.
- Apps and Shortcuts it opens keep their own internet access.
- While it listens, the Mac may not go to sleep by itself.
- Chats are saved as text on the computer. Sound isn't.
