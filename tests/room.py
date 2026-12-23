"""A pretend room, in real time: the whole assistant, with its own voice leaking back into its microphone.
Usage: room.py MODEL|script [leak=0.3] [delay=100] [voice=Samantha] [scenes=basics,confirm,story,interrupt]"""
import os, subprocess, sys, tempfile, threading, time
from pathlib import Path
D = Path(tempfile.mkdtemp(prefix="jr-", dir="/tmp")).resolve(); (D / "f").mkdir()
os.environ.update(JARVIS_HOME=str(D / "d"), JARVIS_NOTES=str(D / "n"), JARVIS_ROOTS=str(D / "f"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine")); sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from jarvis import audio, main
LOG, T0 = [], time.time()
def emit(ev, **k):
    if ev in ("user", "say", "state", "stopped", "announce", "log", "turn_end"): LOG.append((round(time.time() - T0, 2), ev, k.get("text") or k.get("state") or ""))
main.emit = emit
def mac(text, v="Samantha", rate=180):
    f = str(D / "x.wav"); subprocess.run(["/usr/bin/say", "-v", v, "-r", str(rate), "-o", f, "--data-format=LEI16@16000", text], check=True)
    import wave as w
    with w.open(f) as x: return np.frombuffer(x.readframes(x.getnframes()), np.int16).astype(np.float32) * 0.5
class Script:
    """A stand-in for the language model with set answers, so the listening can be tested quickly."""
    ready, proc, model = True, None, "script"
    def alive(self): return True
    def stop(self): pass
    def start(self, m): pass
    def chat(self, messages, tools=None, cancel=None, **k):
        u = [m for m in messages if m["role"] == "user"][-1]["content"].lower()
        if messages[-1]["role"] == "tool": yield "text", "Done."; return
        if "milk" in u: yield "tools", [("a", "add_todo", {"text": "milk"})]; return
        if "delete" in u: yield "tools", [("a", "delete_note", {"title": "paint colours"})]; return
        if "seven" in u or "7" in u: yield "tools", [("a", "calculate", {"expression": "7*8"})]; return
        if "story" in u:
            for x in STORY:
                if cancel and cancel.is_set(): return
                yield "text", x + " "
            return
        yield "text", "The capital of Italy is Rome. " if "italy" in u else "I heard you. "
STORY = """Once upon a time a lonely lighthouse stood on a rocky shore. Its keeper, Thomas, polished the great lamp every evening. One winter a fierce storm rolled in from the west. The waves climbed higher than the oldest sailors could remember. Yes, even the gulls had gone to hide. A small boat was lost somewhere in the dark. Thomas rang the bell until his hands were sore. At last a faint voice answered across the water. He lowered the rope and pulled them in, one by one. By morning the sea was calm, and nobody had been lost. The village still tells that story when the wind is high. And the lamp has never once gone out since then.""".replace(". ", ".|").split("|")

def go(model, leak, scenes, delay_ms, voice):
    audio.Player.open = lambda s: None; audio.Player.tidy = lambda s: None; audio.Mic.open = lambda s, d: None
    e = main.Engine(True); e.brain.emit = emit; e.mic_ok = True
    if model == "script": e.llm = e.brain.llm = Script()
    else: e.s.set("model", model)
    for f in (e._worker, e._tick): threading.Thread(target=f, daemon=True).start()
    e.setup_audio()
    if model != "script": e.load(model)
    assert e.llm.ready, e.error
    say, rng, on, R = [], np.random.default_rng(0), [True], []
    def clock():                                    # one shared clock for the speaker and the microphone
        n, t = 0, time.time()
        delay = np.zeros(int(16 * delay_ms), np.float32); tail = np.zeros(2912, np.float32)      # the sound takes a moment to come back, with a little room echo
        while on[0]:
            at = t + n * 0.032; out = e.player.fill(768, at); e.level_out = float(np.sqrt(np.mean(out ** 2)))            # 32 ms
            back = np.interp(np.linspace(0, 767, 512), np.arange(768), out) * 32767 * leak
            delay = np.concatenate([delay, back.astype(np.float32)]); echo, delay = delay[:512], delay[512:]
            tail = np.concatenate([tail, echo])[-2912:]; echo = echo + 0.35 * tail[-932:-420] + 0.15 * tail[-2012:-1500]
            me = np.zeros(512, np.float32)
            if say:
                x = say[0][:512]; me[: len(x)] = x; say[0] = say[0][512:]
                if not len(say[0]): say.pop(0)
            e.ears.feed(np.clip(me + echo + rng.normal(0, 10, 512), -32768, 32767).astype(np.int16), at)
            n += 1; w = t + n * 0.032 - time.time()
            if w > 0: time.sleep(w)
    threading.Thread(target=clock, daemon=True).start()
    def speak(text): x = mac(text, voice); say.append(x); time.sleep(len(x) / 16000); return time.time()
    def quiet(secs=40):
        t = time.time(); still = 0
        while time.time() - t < secs and still < 8:
            time.sleep(0.1); still = still + 1 if not (e.turning or e.synth or e.player.busy() or e.jobs.qsize() or e.hearing.qsize() or e.ears.cap) else 0
    def first_sound(since):
        while time.time() - since < 15:
            if e.player.busy() and e.player.spoken and e.player.spoken[-1][0] > since: return time.time() - since
            time.sleep(0.01)
        return 99
    users = lambda: [x[2] for x in LOG if x[1] == "user"]
    def check(n, ok, extra=""): R.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, "|", extra, flush=True)
    def late(): time.sleep(110); print("FAIL took too long, stopping", LOG[-12:], flush=True); e.llm.stop(); os._exit(1)
    threading.Thread(target=late, daemon=True).start(); time.sleep(1)
    if "basics" in scenes:
        speak("I might go to the shops later."); time.sleep(1.2); check("ignores talk without Hey Jarvis", not users())
        speak("Hey Jarvis"); time.sleep(0.5); t = speak("Add milk to my to do list."); d = first_sound(t); quiet(); check("wakes and does it", len(e.tools.todos()) == 1, f"heard {users()} first sound {d:.1f}s after I stop talking")
        n = len(users()); t = speak("What is the capital of Italy?"); d = first_sound(t); quiet(); check("follow-up without Hey Jarvis", len(users()) == n + 1 and any("Rome" in x[2] for x in LOG), f"first sound {d:.1f}s")
        time.sleep(8.6); n = len(users()); speak("Is anybody there?"); time.sleep(1.2); check("stops listening after 8 seconds", len(users()) == n, str(users()[n:]))
    if "confirm" in scenes:
        e.s.note_new("Paint colours", "white"); speak("Hey Jarvis"); time.sleep(0.5); n = len(users()); speak("Delete my note about paint colours."); t = time.time()
        while not e.brain.pending and time.time() - t < 15: time.sleep(0.05)
        quiet(); time.sleep(3); check("its own question is not taken as an answer", len(users()) == n + 1 and e.s.notes() and e.brain.pending, str(users()[n:]))
        if not e.ears.listening(): speak("Hey Jarvis"); time.sleep(0.4)
        speak("Yes please."); quiet(); check("spoken yes deletes it", not e.s.notes(), str(users()[-1:]))
    if "story" in scenes:
        speak("Hey Jarvis"); time.sleep(0.5); t = speak("Tell me a long story about a lighthouse."); first_sound(t); n = len(users()); m = len(LOG); quiet(70); d = time.time() - t; time.sleep(1)
        pauses = sum(x[1] == "state" and x[2] == "listening" for x in LOG[m:]) - 1
        check("tells a whole story without hearing itself", len(users()) == n and pauses <= 0, f"{d:.0f}s of talking, {e.ears.false_alarms} echoes dismissed, {max(0, pauses)} pauses, answered itself: {users()[n:]}")
    if "interrupt" in scenes:
        speak("Hey Jarvis"); time.sleep(0.5); t = speak("Tell me a long story about a lighthouse."); first_sound(t); time.sleep(4); n = len(users())
        speak("Actually, what is seven times eight?"); quiet(); said = " ".join(x[2] for x in LOG[-8:] if x[1] == "say"); check("can be interrupted", len(users()) == n + 1 and "56" in said, str(users()[n:]))
        n = len(users()); t = speak("Tell me another long story, about a mountain."); first_sound(t); time.sleep(4); speak("Stop."); time.sleep(1.6); check("stop ends it", not e.player.busy() and any(x[1] == "stopped" for x in LOG[-6:]), str(users()[n:]))
        n = len(users()); time.sleep(3); check("stays quiet afterwards", len(users()) == n and not e.player.busy())
    on[0] = False; e.llm.stop(); print("RESULT", sum(R), "of", len(R), "| model", model, "| leak", leak, "| delay", delay_ms, "|", voice, "|", ",".join(scenes), flush=True)
    if A.get("log") or not all(R): print("\n".join(map(str, [x for x in LOG if A.get("log") or x[1] != "state"][-60:])))
A = dict(x.split("=") for x in sys.argv[2:])
go(sys.argv[1], float(A.get("leak", 0.3)), A.get("scenes", "basics,confirm,story,interrupt").split(","), float(A.get("delay", 100)), A.get("voice", "Samantha")); import shutil; shutil.rmtree(D, ignore_errors=True); os._exit(0)
