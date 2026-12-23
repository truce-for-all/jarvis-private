"""The engine behind the window. Talks to the app only through its own pipe (one JSON message per line)."""
import json
import os
import queue
import re
import socket
import sys
import threading
import time
from pathlib import Path

from . import paths, personas, safety, tools as T, when
from .brain import Brain
from .llm import LLM, MODELS, installed
from .store import Store

OUT = sys.stdout
sys.stdout = sys.stderr                              # nothing else may write on the app's pipe
_ol = threading.Lock()


def emit(ev, **k):
    with _ol:
        try: OUT.write(json.dumps(dict(k, ev=ev), ensure_ascii=False) + "\n"); OUT.flush()
        except (BrokenPipeError, ValueError): os._exit(0)


def network_blocked():
    """Ask the system for a way out. Sends nothing: connecting a UDP socket makes no traffic."""
    for fam, addr in ((socket.AF_INET, "1.1.1.1"), (socket.AF_INET6, "2606:4700:4700::1111"), (socket.AF_INET, "127.0.0.1")):
        s = socket.socket(fam, socket.SOCK_DGRAM)
        try: s.connect((addr, 53)); return False
        except PermissionError: pass
        except OSError:
            if fam == socket.AF_INET: return False
        finally: s.close()
    return True


class Engine:
    def __init__(self, audio=True):
        self.s = Store(); self.s.prune()
        self.llm = LLM()
        self.tools = T.Tools(self.s)
        self.brain = Brain(self.s, self.llm, self.say, emit, self.tools)
        self.tools.on_change = self.changed
        self.jobs, self.speech = queue.Queue(), queue.Queue()
        self.gen = 0; self.turning = False; self.voice_turn = False; self.synth = 0; self.typed_quiet = False
        self.loading = "Starting"; self.error = None; self.first = True; self.state = None; self.blocked = network_blocked()
        self.audio_on = audio; self.mic = self.player = self.ears = self.tts = self.asr = None
        self.mic_name = self.spk_name = None; self.mic_ok = not audio; self.mics, self.spks = [], []

    # ---- state shown in the window
    def status(self):
        m = self.s.get("model")
        emit("status", loading=self.loading, error=self.error, blocked=self.blocked, model=MODELS.get(self.llm.model or m, {}).get("label"), model_id=self.llm.model or m, ready=self.llm.ready,
             mic=self.mic_name, speaker=self.spk_name, mic_error=(self.mic.fail if self.mic else None), speaker_error=(self.player.fail if self.player else None), mic_allowed=self.mic_ok, muted=self.s.get("muted"), mics=self.mics, speakers=self.spks,
             models=[dict(id=k, label=v["label"], note=v["note"]) for k, v in installed().items()], settings=self.s.settings(), persona=personas.current(self.s)["id"])

    def refresh_state(self):
        if self.ears and self.ears.cap is not None: st = "listening"
        elif self.player and self.player.busy() and not self.player.paused: st = "speaking"
        elif self.turning or self.synth or not self.speech.empty() or not self.jobs.empty(): st = "thinking"
        elif self.ears and not self.ears.muted and self.ears.listening(): st = "listening"
        else: st = "idle"
        if st != self.state: self.state = st; emit("state", state=st)

    def changed(self, what):
        emit("changed", what=what)
        if what == "persona":
            emit("persona", id=self.s.get("persona")); self.first = False
        if what in ("persona", "facts", "connections"): self.rewarm = time.time()
    rewarm = 0

    # ---- speaking
    def say(self, text, kind=""):
        if self.typed_quiet or self.tts is None: return
        parts = [text]
        if len(text) > 100:                          # start sooner by speaking the first clause on its own
            m = re.search(r"^.{30,90}?[,;:—]\s", text)
            if m: parts = [text[: m.end()], text[m.end():]]
        from .guard import sentences
        first = sentences(parts[0], True)[0]
        if len(first) > 1: parts = [first[0], parts[0].strip()[len(first[0]):].strip()] + parts[1:]      # "Very good." can start while the rest is made
        for p in parts: self.synth += 1; self.speech.put((self.gen, p, personas.current(self.s)))

    def _speaker(self):
        while True:
            g, text, p = self.speech.get()
            try:
                if g == self.gen:
                    a = self.tts(text, p["voice"], p["speed"] * (self.s.get("speed") or 1))
                    if g == self.gen: self.player.play(a, text)
            except Exception as e: emit("log", text="voice: " + repr(e))
            finally: self.synth = max(0, self.synth - 1)

    def hush(self):
        self.gen += 1; self.brain.cancel.set()
        while not self.speech.empty():
            try: self.speech.get_nowait(); self.synth = max(0, self.synth - 1)
            except queue.Empty: break
        if self.player: self.player.clear()

    # ---- hearing
    short_cuts = 0
    def _wake(self):
        self.hush(); self.brain.cancel.set()
        from .voice import chime
        self.player.play(chime())
        self.ears.arm(8.5); self.voice_turn = True; self.refresh_state()

    def _heard(self, audio, during, voiced):
        self.hearing.put((audio, during, voiced))

    def _listener(self):
        from .audio import judge, strip_wake
        while True:
            audio, during, voiced = self.hearing.get()
            try: text = self.asr(audio)
            except Exception as e: emit("log", text="hearing: " + repr(e)); text = ""
            del audio
            what = judge(text, during, voiced, self.player.recent(), bool(self.brain.pending), ("jarvis", personas.current(self.s)["name"]))
            if what == "say":                                    # a safety catch: it can never end up in a conversation with itself
                self.short_cuts = self.short_cuts + 1 if during and len(text.split()) <= 3 else 0
                if self.short_cuts > 2: what = "ignore"
            if what == "stop":
                self.hush(); self.ears.disarm(); self.ears.engaged = False; self.voice_turn = False; emit("stopped")
                self.brain.pending = []
            elif what == "ignore":
                if self.player.paused: self.player.paused = False
                elif not self.turning and self.voice_turn: self.ears.arm(5)
            else:
                self.hush(); self.voice_turn = True; self.ears.engaged = True
                self.jobs.put((strip_wake(text) or text, True))
            self.refresh_state()

    def _worker(self):
        while True:
            text, voice = self.jobs.get()
            self.turning = True; self.typed_quiet = not voice and not self.s.get("speak_typed"); self.refresh_state()
            t = time.time()
            while not self.llm.ready and self.error is None and time.time() - t < 90: time.sleep(0.1)
            try:
                if not self.llm.ready: emit("user", text=text, chat=None); emit("say", text="My language model isn't running yet."); self.say("My language model isn't running yet."); emit("turn_end", text="", chat=self.brain.chat, pending=None)
                else: self.brain.handle(text, voice)
            except Exception as e: emit("log", text="turn: " + repr(e)); emit("turn_end", text="", chat=self.brain.chat, pending=None)
            self.turning = False; self.typed_quiet = False
            if not self.audio_on: self.refresh_state()

    # ---- background loop: state, follow-up window, reminders, health
    def _tick(self):
        was, last_health, last_state = False, 0, 0
        while True:
            time.sleep(0.05); now = time.time()
            talking = bool(self.turning or self.synth or (self.player and self.player.busy()) or not self.jobs.empty())
            if self.ears:
                if was and not talking:
                    self.ears.engaged = False
                    if self.voice_turn and self.ears.cap is None: self.ears.arm(8)
                if not talking and self.voice_turn and not self.ears.listening() and self.hearing.empty(): self.voice_turn = False
                self.player.tidy()
                lv = self.level_out if self.state == "speaking" else self.ears.level if self.state == "listening" else None
                if lv is not None: emit("level", v=round(min(1.0, lv * (4 if self.state == "speaking" else 9)), 3))
            was = talking
            self.refresh_state()
            if now - last_health > 3:
                last_health = now
                self._health()
            if not talking and self.brain.chat is not None and not self.brain.pending and now - self.brain.last > 1800 and not self.brain.busy.locked():
                self.brain.new_chat(); self.rewarm = now         # a fresh chat after half an hour, made ready in advance
            if not talking and self.llm.ready and self.rewarm and now - self.rewarm > 1 and not (self.ears and self.ears.listening()):
                self.rewarm = 0
                if self.brain.busy.acquire(blocking=False):
                    try: self.brain.warm()
                    finally: self.brain.busy.release()
            if not talking and not (self.ears and self.ears.cap is not None) and now - last_state > 0.5:
                last_state = now; self._due(now)
    level_out = 0.0

    def _health(self):
        if self.llm.ready and not self.llm.alive():
            self.llm.ready = False; emit("log", text="model runner stopped; restarting"); self.status()
            threading.Thread(target=self.load, args=(self.s.get("model"),), daemon=True).start()
        if self.mic and self.mic_ok and self.mic.stream and time.time() - self.mic.last > 4: self.open_audio()
        b = network_blocked()
        if b != self.blocked: self.blocked = b; self.status()

    def _due(self, now):
        rs = self.s.q("select * from reminders where due<=? order by due", now)
        if not rs or (self.audio_on and self.tts is None): return
        late, fresh = [r for r in rs if now - r["due"] > 180], [r for r in rs if now - r["due"] <= 180]
        for r in rs:
            if r["repeat"]:
                from datetime import datetime
                self.s.x("update reminders set due=? where id=?", when.next_repeat(datetime.fromtimestamp(r["due"]), r["repeat"], datetime.now()).timestamp(), r["id"])
            else: self.s.x("delete from reminders where id=?", r["id"])
        lines = [(f"Your timer{' for ' + r['text'] if r['text'] else ''} has finished." if r["kind"] == "timer" else f"Here's your reminder: {r['text']}.") for r in fresh]
        lines += [f"You missed this while I was away: {r['text'] or 'a timer'}." for r in late]
        if self.player:
            from .voice import chime
            self.player.play(chime("alert"))
        for l in lines: emit("announce", text=l); self.say(l)
        self.changed("reminders")

    # ---- setup
    def load(self, model):
        if model not in installed():
            have = list(installed()); model = have[0] if have else None
        if not model: self.error = "No language model is installed"; self.loading = None; self.status(); return
        self.loading, self.error = f"Loading {MODELS[model]['label']}", None; self.status()
        try:
            self.hush(); self.llm.start(model)
            self.s.set("model", model); self.loading = "Getting ready"; self.status()
            with self.brain.busy: self.brain.cancel.clear(); self.brain.warm()
            self.loading = None
        except Exception as e: self.loading, self.error = None, f"{MODELS[model]['label']} couldn't start: {e}"
        self.status()

    def setup_audio(self):
        from .audio import Ears, Mic, Player
        from .voice import VAD, Hear, Speak, Wake
        def lvl(v): self.level_out = v
        self.player = Player(lvl); self.hearing = queue.Queue()
        self.ears = Ears(VAD(), Wake(), self.player, self._wake, self._heard, self.refresh_state, self.s.get("wake_sensitivity"))
        self.ears.muted, self.ears.wake_on = self.s.get("muted"), self.s.get("wake")
        self.mic = Mic(self.ears)
        self.tts = Speak(); self.tts("Ready.", personas.current(self.s)["voice"])
        self.asr = Hear()
        import numpy as np
        self.asr(np.zeros(16000, np.int16))
        for f in (self._speaker, self._listener): threading.Thread(target=f, daemon=True).start()
        self.open_audio()

    def open_audio(self):
        import sounddevice as sd
        from . import audio as A
        with self._al:
            self.mic.close(); self.player.close()
            try: sd._terminate(); sd._initialize()
            except Exception: pass
            self.mics, self.spks = A.devices()
            try: di, do = sd.query_devices(kind="input")["name"], sd.query_devices(kind="output")["name"]
            except Exception: di = do = None
            self.mic_name = A.choose(self.mics, self.s.get("mic"), di)
            self.spk_name = A.choose(self.spks, self.s.get("speaker"), do, self.mic_name)
            self.player.device = A.index(self.spk_name, "output")
            if self.mic_ok and self.mic_name: self.mic.open(A.index(self.mic_name, "input"))
        self.status()
    _al = threading.Lock()

    def run(self):
        for f in (self._worker, self._tick): threading.Thread(target=f, daemon=True).start()
        threading.Thread(target=self.load, args=(self.s.get("model"),), daemon=True).start()
        if self.audio_on:
            def go():
                try: self.setup_audio()
                except Exception as e: self.error = "Sound couldn't start: " + repr(e); self.status()
            threading.Thread(target=go, daemon=True).start()
        self.status()
        try:
            for line in sys.stdin:
                try: m = json.loads(line)
                except ValueError: continue
                if m.get("cmd") == "quit": break
                threading.Thread(target=self._cmd, args=(m,), daemon=True).start() if m.get("cmd") == "rpc" else self._cmd(m)
        finally:
            self.hush(); self.llm.stop()
            if self.mic: self.mic.close(); self.player.close()

    def _cmd(self, m):
        c = m.get("cmd")
        if c == "rpc":
            try: emit("rpc", id=m.get("id"), result=self.rpc(str(m.get("method")), m.get("params") or {}))
            except (ValueError, FileNotFoundError, KeyError) as e: emit("rpc", id=m.get("id"), error=str(e) or "That didn't work")
            except Exception as e: emit("rpc", id=m.get("id"), error="That didn't work"); emit("log", text=f"{m.get('method')}: {e!r}")
        elif c == "text" and str(m.get("text", "")).strip():
            t = str(m["text"]).strip()[:4000]
            from .guard import is_stop
            if is_stop(t): self.stop_all()
            else: self.hush(); self.voice_turn = False; self.jobs.put((t, False))
        elif c == "talk" and self.ears: self.ears.muted or self._wake()
        elif c == "stop": self.stop_all()
        elif c == "mic_ok": self.mic_ok = bool(m.get("ok")); self.ears and self.tts and self.open_audio(); self.status()
        elif c == "devices" and self.ears: self.open_audio()

    def stop_all(self):
        self.hush(); self.brain.pending = []; self.voice_turn = False
        if self.ears: self.ears.disarm(); self.ears.engaged = False
        emit("stopped")

    # ---- things the window's pages can ask for
    def rpc(self, method, p):
        f = getattr(self, "r_" + method, None)
        if not f: raise ValueError("Unknown request")
        return f(**{str(k): v for k, v in p.items()})

    def r_hello(self): self.status(); return dict(personas=list(personas.all_personas(self.s).values()), voices=personas.VOICES, notes_folder=str(paths.NOTES))
    def r_notes(self): return self.s.notes()
    def r_note(self, title): return self.s.note_read(title)
    def r_note_save(self, title, text, new=False):
        if new: return self.s.note_new(title, text)
        if not self.s.note_path(title).is_file(): raise ValueError("That note no longer exists")
        self.s.note_write(title, str(text)[:200000]); return title
    def r_note_delete(self, title): self.s.note_delete(title); self.changed("notes")
    def r_todos(self): return self.tools.todos(True)
    def r_todo_add(self, text): return self.tools.t_add_todo(str(text)).say
    def r_todo_done(self, id, done): self.s.x("update todos set done=? where id=?", int(bool(done)), int(id)); self.changed("todos")
    def r_todo_delete(self, id): self.s.x("delete from todos where id=?", int(id)); self.changed("todos")
    def r_reminders(self): return [dict(r, says=self.tools.rem_say(r)) for r in self.tools.reminders()]
    def r_reminder_add(self, text, when):
        r = self.tools.call("set_reminder", {"text": text, "when": when})
        if not r.ok: raise ValueError(r.say)
        return r.say
    def r_reminder_delete(self, id): self.s.x("delete from reminders where id=?", int(id)); self.changed("reminders")
    def r_facts(self): return self.tools.facts()
    def r_fact_add(self, fact):
        r = self.tools.call("remember", {"fact": fact})
        if not r.ok: raise ValueError(r.say)
    def r_fact_delete(self, id): self.s.x("delete from facts where id=?", int(id)); self.changed("facts")
    def r_facts_clear(self): self.s.x("delete from facts"); self.changed("facts")
    def r_chats(self, search=""): return self.s.chats(str(search))
    def r_chat(self, id):
        rows = self.s.q("select role,text,persona,ts from messages where chat=? order by id", int(id))
        return rows
    def r_chat_open(self, id): self.hush(); self.brain.open_chat(int(id)); return self.r_chat(id)
    def r_chat_new(self): self.hush(); self.brain.new_chat(); self.rewarm = time.time() - 1
    def r_chat_delete(self, id):
        self.s.chat_delete(int(id))
        if self.brain.chat == int(id): self.brain.new_chat()
    def r_chats_clear(self): self.s.x("delete from messages"); self.s.x("delete from chats"); self.brain.new_chat()
    def r_persona_set(self, id):
        if id not in personas.all_personas(self.s): raise ValueError("Unknown personality")
        self.s.set("persona", id); self.changed("persona"); self.status()
    def r_persona_save(self, spec): i = personas.save_custom(self.s, spec); self.rewarm = time.time(); return i
    def r_persona_delete(self, id):
        self.s.x("delete from personas where id=?", str(id))
        if self.s.get("persona") == id: self.r_persona_set("jarvis")
    def r_personas(self): return list(personas.all_personas(self.s).values())
    def r_preview(self, voice, speed=1.0):
        if voice not in personas.VOICES or not self.tts: raise ValueError("The voice isn't ready yet")
        self.hush(); self.player.play(self.tts("Good evening. This is how I sound.", voice, float(speed)), "Good evening. This is how I sound.")
    def r_connections(self): return [dict(c, exists=c["kind"] == "shortcut" or os.path.exists(c["target"])) for c in self.s.q("select * from connections order by name")]
    def r_connection_add(self, name, kind, target):
        name = re.sub(r"\s+", " ", str(name)).strip()[:60]
        from .match import content
        if not content(name): raise ValueError("Give it a name with at least one real word")
        if any(c["name"].lower() == name.lower() for c in self.s.q("select name from connections")): raise ValueError("You already have a connection with that name")
        if kind == "folder" and not safety.root_ok(target): raise ValueError("That folder is private or part of the system, so I can't use it")
        if kind == "app" and not (target.endswith(".app") and os.path.isdir(target)): raise ValueError("That isn't an app")
        if kind == "script" and not (os.path.isfile(target) and (Path(target).suffix.lower() in (".sh", ".command", ".zsh", ".py", ".applescript", ".scpt") or os.access(target, os.X_OK))): raise ValueError("That isn't a script I can run")
        if kind not in ("app", "folder", "script", "shortcut") or not str(target).strip(): raise ValueError("Choose what to connect")
        self.s.x("insert into connections(name,kind,target) values(?,?,?)", name, kind, str(target)); self.changed("connections")
    def r_connection_delete(self, id): self.s.x("delete from connections where id=?", int(id)); self.changed("connections")
    def r_shortcuts(self): return [x for x in T.run_cmd(["/usr/bin/shortcuts", "list"]).stdout.splitlines() if x.strip()][:300]
    def r_setting(self, key, value):
        kinds = {"theme": str, "mic": (str, type(None)), "speaker": (str, type(None)), "muted": bool, "wake": bool, "wake_sensitivity": (int, float), "speed": (int, float), "speak_typed": bool}
        if key not in kinds or not isinstance(value, kinds[key]): raise ValueError("Unknown setting")
        self.s.set(key, value)
        if self.ears:
            if key == "muted": self.ears.muted = value; value and self.ears.disarm()
            if key == "wake": self.ears.wake_on = value
            if key == "wake_sensitivity": self.ears.threshold = min(0.9, max(0.2, float(value)))
            if key in ("mic", "speaker"): self.open_audio()
        self.status()
    def r_model_set(self, id):
        if id not in installed(): raise ValueError("That model isn't installed")
        threading.Thread(target=self.load, args=(id,), daemon=True).start()


if __name__ == "__main__":
    Engine("--no-audio" not in sys.argv).run()
