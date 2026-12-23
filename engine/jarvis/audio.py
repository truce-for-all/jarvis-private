"""Microphone, speaker, and the rules for when a sound counts as something said to Jarvis."""
import collections
import queue
import re
import threading
import time

import numpy as np

from . import echo, guard
from .voice import Speak, chime

BLOCK = 512
SEC = 16000 / BLOCK
CONF = re.compile(r"emeet|officecore|jabra|powerconf|speak ?\d|poly|conference|speakerphone|meeting|beoplay|yealink|logitech|usb", re.I)
WAKE_WORDS = re.compile(r"^\W*(?:(?:hey|hi|hay|okay|ok|a)\W+)?(?:jarvis|jervis|javis|jarvus|jarves|travis|service)\b\W*", re.I)
NOISE = {"yeah", "mm", "mmhmm", "mm-hmm", "uh", "um", "okay", "oh", "hmm", "uh-huh", "you", "thank you", "bye", "so", "the", "and", ""}


class Player:
    def __init__(self, on_level=lambda v: None):
        self.q = collections.deque(); self.pos = 0; self.lock = threading.Lock()
        self.paused = False; self.stream = None; self.device = None; self.on_level = on_level
        self.last_sound = 0.0; self.idle_since = time.time(); self.spoken = collections.deque(maxlen=12); self.fail = None; self.played = echo.Played()

    def play(self, audio, text=""):
        with self.lock: self.q.append((audio, text))
        self.open()

    def busy(self):
        return bool(self.q)

    def clear(self):
        with self.lock: self.q.clear(); self.pos = 0
        self.paused = False

    def recent(self, secs=15):
        return " ".join(t for ts, t in self.spoken if time.time() - ts < secs)

    def fill(self, n, t=None):
        """Next n samples for the speaker."""
        out = np.zeros(n, np.float32); i = 0
        with self.lock:
            while i < n and self.q and not self.paused:
                a, text = self.q[0]
                if self.pos == 0 and text: self.spoken.append((time.time() + len(a) / Speak.RATE, text))
                take = min(n - i, len(a) - self.pos)
                out[i:i + take] = a[self.pos:self.pos + take]; i += take; self.pos += take
                if self.pos >= len(a): self.q.popleft(); self.pos = 0
        self.played.add(out, Speak.RATE, t or time.time())
        if i: self.last_sound = self.idle_since = time.time()
        return out

    def open(self):
        if self.stream is not None and self.stream.active: return
        import sounddevice as sd
        def cb(data, n, t, status):
            x = self.fill(n); data[:, 0] = x
            self.on_level(float(np.sqrt(np.mean(x * x))))
        try:
            self.close()
            self.stream = sd.OutputStream(Speak.RATE, 960, self.device, 1, "float32", callback=cb, latency="low"); self.stream.start(); self.fail = None
        except Exception as e:
            self.stream = None; self.fail = str(e); self.clear()

    def close(self):
        s, self.stream = self.stream, None
        if s is not None:
            try: s.stop(); s.close()
            except Exception: pass

    def tidy(self):                                    # let the speaker rest when nothing has played for a while
        if self.stream is not None and not self.q and time.time() - self.idle_since > 6: self.close()


class Ears:
    """Feed it 32 ms blocks; it calls on_wake() and on_speech(audio, during_playback, voiced_blocks)."""

    def __init__(self, vad, wake, player, on_wake, on_speech, on_state, threshold=0.5):
        self.vad, self.wake, self.player = vad, wake, player
        self.on_wake, self.on_speech, self.on_state = on_wake, on_speech, on_state
        self.threshold = threshold; self.wake_on = True; self.muted = False
        self.pre = collections.deque(maxlen=14); self.cap = None; self.now = time.time
        self.armed_until = 0.0; self.engaged = False     # engaged: thinking about or answering a spoken request
        self.voiced = self.quiet = self.run = 0; self.during = False; self.cool = 0.0; self.floor = 60.0; self.level = 0.0
        self.hist = collections.deque(maxlen=50); self.checked = 0.0; self.start = 0.0; self.false_alarms = 0

    def someone_else(self, t):
        """While Jarvis is talking: is there a voice in the room that isn't its own?"""
        mic = np.concatenate(self.hist).astype(np.float32); rest = echo.leftover(mic, self.player.played, t)
        a, b = echo.rms(mic[-8 * BLOCK:]), echo.rms(rest[-8 * BLOCK:])
        return b > max(150, 0.45 * a, 0.4 * echo.loudest(mic))

    def arm(self, secs=8.0):
        self.armed_until = self.now() + secs

    def disarm(self):
        self.armed_until = 0.0; self.cap = None; self.run = 0

    def listening(self):
        return self.cap is not None or self.now() < self.armed_until

    def feed(self, block, at=None):
        if self.muted: self.level = 0; return
        rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2))); self.level = rms / 32768
        t = at or self.now(); playing = self.player.busy() or t - self.player.last_sound < 0.35
        p = self.vad(block)
        if self.wake_on:
            hit = self.wake(block)
            if hit >= self.threshold and t > self.cool and not (playing and "jarvis" in self.player.recent().lower()):
                self.cool = t + 2; self.cap = None; self.run = 0; self.pre.clear()
                self.on_wake(); return
        self.pre.append(block); self.hist.append(block)
        if self.cap is None:
            if playing: self.floor = 0.95 * self.floor + 0.05 * rms if p < 0.5 else self.floor
            if not (t < self.armed_until or self.engaged): self.run = 0; return
            hard = playing and not self.player.paused
            good = p > (0.75 if hard else 0.5) and (not hard or rms > max(2.0 * self.floor, 150))
            self.run = self.run + 1 if good else max(0, self.run - 1)
            if hard and self.run >= 8:
                if t - self.checked < 0.12: return
                self.checked = t
                if not self.someone_else(t): self.run = 5; self.false_alarms += 1; return
            if self.run >= (8 if hard else 3):
                self.cap = list(self.pre); self.voiced = self.run; self.quiet = 0; self.during = playing
                if hard: self.player.paused = True
                self.on_state()
            return
        self.cap.append(block)
        if p > 0.35: self.voiced += 1; self.quiet = 0
        else: self.quiet += 1
        if self.quiet >= 0.64 * SEC or len(self.cap) > 40 * SEC:
            keep = max(1, len(self.cap) - max(0, self.quiet - 6))
            audio, late, self.cap, self.run = np.concatenate(self.cap[:keep]), (len(self.cap) - keep) * BLOCK / 16000, None, 0
            if self.during:                                  # take Jarvis's own voice out before working out the words
                rest = echo.leftover(audio, self.player.played, t - late)
                if not echo.anyone(audio.astype(np.float32), rest): self.voiced = 0
                audio = np.clip(rest, -32768, 32767).astype(np.int16)
            self.armed_until = 0
            self.on_speech(audio, self.during, self.voiced)


def strip_wake(text):
    return WAKE_WORDS.sub("", text, 1).strip() if WAKE_WORDS.match(text) else text.strip()


def judge(text, during, voiced, player_said, pending, names=("jarvis",)):
    """What to do with something heard: 'stop', 'ignore' or 'say'."""
    text = strip_wake(text)
    plain = re.sub(r"[^\w\s'-]", "", text.lower()).strip()
    if guard.is_stop(text, names) and not (during and re.search(r"\bstop|quiet|enough\b", player_said.lower())): return "stop"
    if during and not voiced: return "ignore"                 # nothing was left once its own voice was taken out
    if not plain or (plain in NOISE and voiced < 8 and not (pending and voiced >= 5)): return "ignore"
    if during:
        if guard.echo_of(text, player_said): return "ignore"
        if pending and guard.yes_no(text, "", names) == "yes": return "ignore"      # a yes over the question never counts
    return "say"


def devices():
    import sounddevice as sd
    d = sd.query_devices()
    return ([x["name"] for x in d if x["max_input_channels"] > 0], [x["name"] for x in d if x["max_output_channels"] > 0])


def choose(names, wanted, default, partner=None):
    if wanted in names: return wanted
    if partner in names and CONF.search(partner or ""): return partner
    for n in names:
        if CONF.search(n): return n
    return default if default in names else (names[0] if names else None)


def index(name, kind):
    import sounddevice as sd
    for i, x in enumerate(sd.query_devices()):
        if x["name"] == name and x[f"max_{kind}_channels"] > 0: return i
    return None


class Mic:
    def __init__(self, ears):
        self.ears, self.q, self.stream, self.fail, self.last = ears, queue.Queue(200), None, None, 0.0
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            b, at = self.q.get()
            try: self.ears.feed(b, at)
            except Exception as e: self.fail = repr(e)

    def open(self, dev):
        import sounddevice as sd
        self.close()
        def cb(data, n, t, status):
            self.last = time.time()
            try: self.q.put_nowait((np.frombuffer(data, np.int16).copy(), self.last))
            except queue.Full: pass
        try:
            self.stream = sd.RawInputStream(16000, BLOCK, dev, 1, "int16", callback=cb); self.stream.start(); self.fail = None; self.last = time.time()
        except Exception as e:
            self.stream, self.fail = None, str(e)

    def close(self):
        s, self.stream = self.stream, None
        if s is not None:
            try: s.stop(); s.close()
            except Exception: pass
