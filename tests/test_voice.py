"""Hearing, speaking, 'Hey Jarvis', interrupting, and never answering itself. Sound is fed in directly, no microphone needed."""
import time
import numpy as np
import pytest
from jarvis import audio, guard, voice

@pytest.fixture(scope="module")
def m():
    return dict(tts=voice.Speak(), asr=voice.Hear())

def to16(a, gain=0.6):
    n = int(len(a) * 16000 / 24000)
    return (np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a) * 32767 * gain).astype(np.int16)

QUIET = lambda s: (np.random.default_rng(0).normal(0, 12, int(16000 * s))).astype(np.int16)

class Rig:
    """A pretend room with its own clock."""
    def __init__(self, during_text=""):
        self.t = 1000.0; self.woke, self.heard = [], []
        self.p = audio.Player(); self.p.open = lambda: None
        self.e = audio.Ears(voice.VAD(), voice.Wake(), self.p, lambda: (self.woke.append(self.t), self.e.arm(8)), lambda a, d, v: self.heard.append((a, d, v)), lambda: None)
        self.e.now = lambda: self.t
    def hear(self, *parts):
        x = np.concatenate(parts); x = x[: len(x) // 512 * 512]
        for i in range(0, len(x), 512): self.t += 0.032; self.e.feed(x[i:i + 512])

@pytest.mark.parametrize("v", ["bm_george", "bf_emma", "am_fenrir", "bm_fable", "af_nicole", "am_puck"])
def test_every_personality_voice_is_understandable(m, v):
    t = "Your reminder is set for tomorrow at half past three. The kitchen looks lovely today."
    h = m["asr"](to16(m["tts"](t, v))).lower()
    want = t.lower().replace(".", "").split(); got = h.replace(".", "").replace(",", "").replace("3:30", "half past three").split()
    assert sum(w in got for w in want) / len(want) >= 0.85, h

@pytest.mark.parametrize("v", ["bm_george", "bf_emma", "af_heart", "am_michael", "bm_daniel", "af_bella"])
def test_wakes_to_hey_jarvis(m, v):
    r = Rig(); r.hear(QUIET(1.5), to16(m["tts"]("Hey Jarvis!", v)), QUIET(1)); assert r.woke, v

def test_does_not_wake_to_other_talk(m):
    r = Rig()
    for v in ("bm_george", "af_heart", "am_michael"):
        r.hear(QUIET(0.5), to16(m["tts"]("Hey Janice, the harvest was good. Travis is at the service station. Hey, are this year's jars finished?", v)), QUIET(0.5))
    assert len(r.woke) == 0 and not r.heard

def test_wake_then_request_then_followup_window(m):
    r = Rig(); r.hear(QUIET(1), to16(m["tts"]("Hey Jarvis!", "af_heart")), QUIET(0.4), to16(m["tts"]("What time is it?", "af_heart")), QUIET(1.2))
    assert r.woke and len(r.heard) == 1 and "time" in m["asr"](r.heard[0][0]).lower()
    r.e.arm(8); r.hear(QUIET(6), to16(m["tts"]("And tomorrow?", "af_heart")), QUIET(1.2)); assert len(r.heard) == 2
    r.e.arm(8); r.hear(QUIET(9), to16(m["tts"]("Nobody asked you anything.", "af_heart")), QUIET(1.2)); assert len(r.heard) == 2

def mac(voice_name, text, rate=175):
    """The Mac's own voices: speakers that Jarvis's voice model had no part in."""
    import subprocess, tempfile, wave as w
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        subprocess.run(["/usr/bin/say", "-v", voice_name, "-r", str(rate), "-o", f.name, "--data-format=LEI16@16000", text], check=True)
        with w.open(f.name) as x: return (np.frombuffer(x.readframes(x.getnframes()), np.int16) * 0.5).astype(np.int16)

VS = ["Samantha", "Daniel", "Karen", "Moira", "Rishi", "Tessa"]
@pytest.mark.parametrize("said,want", [("Yes.", "yes"), ("No.", "no"), ("Yes please.", "yes"), ("Go ahead.", "yes"), ("No, don't.", "no"), ("Stop.", "stop"), ("Yes, delete it.", "yes"), ("Yeah.", "yes")])
def test_short_answers(m, said, want):
    """Across six voices: never the opposite, and right at least five times in six."""
    got = []
    for v in VS:
        r = Rig(); r.e.arm(8); r.hear(QUIET(0.6), mac(v, said), QUIET(1.2)); assert len(r.heard) == 1, v
        t = m["asr"](r.heard[0][0]); got.append(("stop" if guard.is_stop(t) else guard.yes_no(t, "delete"), t))
    kinds = [g[0] for g in got]
    assert not ({"yes": {"no"}, "no": {"yes"}, "stop": {"yes"}}[want] & set(kinds)), got
    assert kinds.count(want) >= 5, got

def test_wakes_to_independent_voices():
    woke = []
    for v in VS:
        for rate in (150, 190):
            r = Rig(); r.hear(QUIET(1.5), mac(v, "Hey Jarvis", rate), QUIET(1)); woke.append((v, rate, bool(r.woke)))
    print("\nWAKE", sum(x[2] for x in woke), "of", len(woke), [x[:2] for x in woke if not x[2]]); assert sum(x[2] for x in woke) >= 10

def test_own_voice_is_never_an_answer(m):
    q = "Delete the note Paint colours? This can't be undone."
    r = Rig(); r.p.busy = lambda: True; r.e.engaged = True
    r.hear(QUIET(1), to16(m["tts"](q, "bm_george"), 0.5), QUIET(1.2))
    for a, d, v in r.heard: assert d and audio.judge(m["asr"](a), d, v, q, True) == "ignore"
    for said in ("yes", "Yes.", "yes please", "Go ahead."): assert audio.judge(said, True, 20, q, True) == "ignore"
    assert audio.judge("Yes.", False, 20, q, True) == "say" and audio.judge("no don't", True, 20, q, True) == "say"

def test_interrupting_and_stop():
    said = "The history of tea begins in China, where legend says an emperor discovered it."
    assert audio.judge("Stop.", True, 9, said, False) == "stop" and audio.judge("actually what about coffee", True, 30, said, False) == "say"
    assert audio.judge("legend says an emperor", True, 30, said, False) == "ignore" and audio.judge("", True, 9, said, False) == "ignore"
    assert audio.judge("Hey Jarvis, what's two plus two?", False, 30, "", False) == "say" and audio.strip_wake("Hey Jarvis, what's up?") == "what's up?"
    assert audio.judge("Yeah.", False, 3, "", False) == "ignore"

def test_picks_conference_speaker():
    outs = ["Sceptre Z27", "EMEET OfficeCore M0 Plus", "Mac mini Speakers"]
    assert audio.choose(outs, None, "Mac mini Speakers") == outs[1] and audio.choose(outs, "Sceptre Z27", outs[2]) == outs[0] and audio.choose(["A", "B"], None, "B") == "B" and audio.choose([], None, None) is None

def test_speed(m):
    m["tts"]("Warm up.", "bm_george"); t = time.time(); a = m["tts"]("Certainly. I've added milk to your list.", "bm_george"); s = time.time() - t
    x = to16(a); t = time.time(); m["asr"](x); h = time.time() - t
    print(f"\nSPEED speak {s:.2f}s for {len(a)/24000:.1f}s of speech; hear {h:.2f}s"); assert s < 1.5 and h < 1
