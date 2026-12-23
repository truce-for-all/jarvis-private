"""Hearing and speaking models. Sound is only ever held in memory; nothing here can write audio to disk."""
import json
import re

import numpy as np
import onnxruntime as ort

from . import paths


def session(name, threads=1):
    o = ort.SessionOptions()
    o.intra_op_num_threads = threads
    o.inter_op_num_threads = 1
    o.add_session_config_entry("session.intra_op.allow_spinning", "0")
    o.log_severity_level = 3
    return ort.InferenceSession(str(paths.SPEECH / name), o, providers=["CPUExecutionProvider"])


class VAD:
    def __init__(self):
        self.s = session("silero_vad.onnx"); self.reset()

    def reset(self):
        self.state = np.zeros((2, 1, 128), np.float32); self.ctx = np.zeros(64, np.float32)

    def __call__(self, block):                       # 512 samples, int16
        x = block.astype(np.float32) / 32768
        p, self.state = self.s.run(None, {"input": np.concatenate([self.ctx, x])[None], "state": self.state, "sr": np.array(16000, np.int64)})
        self.ctx = x[-64:]
        return float(p[0, 0])


class Wake:
    """'Hey Jarvis' detector (openWakeWord models)."""
    def __init__(self):
        self.m, self.e, self.w = session("melspectrogram.onnx"), session("embedding_model.onnx"), session("hey_jarvis.onnx")
        self.wn = self.w.get_inputs()[0].name
        self.reset()

    def reset(self):
        self.buf = np.zeros(0, np.int16); self.tail = np.zeros(480, np.int16)
        self.mel = np.ones((76, 32), np.float32); self.feat = np.zeros((16, 96), np.float32)

    def __call__(self, block):
        """-> highest score in this block"""
        self.buf = np.concatenate([self.buf, block]); best = 0.0
        while len(self.buf) >= 1280:
            c, self.buf = self.buf[:1280], self.buf[1280:]
            x = np.concatenate([self.tail, c]); self.tail = x[-480:]
            mel = self.m.run(None, {"input": x.astype(np.float32)[None]})[0].reshape(-1, 32) / 10 + 2
            self.mel = np.concatenate([self.mel, mel])[-76:]
            f = self.e.run(None, {"input_1": self.mel[None, :, :, None].astype(np.float32)})[0].reshape(1, 96)
            self.feat = np.concatenate([self.feat, f])[-16:]
            best = max(best, float(self.w.run(None, {self.wn: self.feat[None]})[0][0, 0]))
        return best


class Hear:
    def __init__(self):
        import onnx_asr
        o = ort.SessionOptions(); o.intra_op_num_threads = 4; o.log_severity_level = 3
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.m = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", str(paths.SPEECH / "parakeet"), quantization="int8", sess_options=o, providers=["CPUExecutionProvider"])

    def __call__(self, audio):
        x = np.asarray(audio, np.int16).astype(np.float32) / 32768
        x = x * (0.9 / max(float(np.abs(x).max()), 0.01))        # same loudness every time; short words need it
        z = lambda s: np.zeros(int(16000 * s), np.float32)
        go = lambda *p: self.m.recognize(np.concatenate(p), sample_rate=16000).strip()
        out = go(z(0.25), x, z(0.75))
        if len(x) < 24000 and not command(out):                  # one short word: listen two more ways, and trust a plain yes, no or stop
            more = [go(x), go(z(0.5), x, z(1.5))]
            kinds = {command(t) for t in more} - {None}
            if len(kinds) == 1: return next(t for t in more if command(t))
            out = out or next((t for t in more if t), "")
        return out


def command(text):
    from . import guard
    return "stop" if guard.is_stop(text) else guard.yes_no(text)


COMMON = [("ʔˌn̩", "tn"), ("ʔn̩", "tn"), ("ʔn", "tn"), ("ʔ", "t"), ("a^ɪ", "I"), ("a^ʊ", "W"), ("d^ʒ", "ʤ"), ("e^ɪ", "A"), ("t^ʃ", "ʧ"), ("ɔ^ɪ", "Y"), ("ə^l", "ᵊl"),
          ("ʲo", "jo"), ("ʲə", "jə"), ("ʲ", ""), ("ɚ", "əɹ"), ("r", "ɹ"), ("x", "k"), ("ç", "k"), ("ɐ", "ə"), ("ɬ", "l"), ("\u0303", "")]
GB = [("e^ə", "ɛː"), ("iə", "ɪə"), ("ə^ʊ", "Q")]
US = [("o^ʊ", "O"), ("ɜːɹ", "ɜɹ"), ("ɜː", "ɜɹ"), ("ɪə", "iə"), ("ː", "")]


def speakable(t):
    t = t.replace("’", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"(\d{1,2}):00\b", r"\1", t)
    t = re.sub(r"(\d{1,2}):0(\d)\b", r"\1 oh \2", t)
    t = re.sub(r"(\d{1,2}):(\d{2})\b", r"\1 \2", t)
    t = re.sub(r"\b(\d+(?: \d+| oh \d)?) ?([ap])\.?m\b\.?", lambda m: f"{m[1]} {m[2].upper()} M", t, flags=re.I)
    t = re.sub(r"£(\d[\d,]*)\.(\d\d)", r"\1 pounds \2", t); t = re.sub(r"£(\d[\d,]*)", r"\1 pounds", t)
    t = re.sub(r"\$(\d[\d,]*)\.(\d\d)", r"\1 dollars \2", t); t = re.sub(r"\$(\d[\d,]*)", r"\1 dollars", t)
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t)
    t = t.replace("%", " percent").replace("&", " and ").replace(" GB", " gigabytes").replace("°C", " degrees").replace("°", " degrees")
    t = re.sub(r"\.(md|txt|pdf|docx|csv)\b", lambda m: " dot " + " ".join(m[1]) if m[1] != "docx" else " document", t)
    return re.sub(r"\s+", " ", t).strip()


class Speak:
    RATE = 24000

    def __init__(self):
        import espeakng_loader
        from phonemizer.backend.espeak.wrapper import EspeakWrapper
        from phonemizer.backend import EspeakBackend
        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        if hasattr(EspeakWrapper, "set_data_path"): EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        mk = lambda l: EspeakBackend(l, preserve_punctuation=True, with_stress=True, tie="^", language_switch="remove-flags")
        self.g = {"b": mk("en-gb"), "a": mk("en-us")}
        self.vocab = json.loads((paths.SPEECH / "kokoro-tokenizer.json").read_text())["model"]["vocab"]
        self.s = session("kokoro.onnx", 4)
        self.voices = {}

    def phonemes(self, text, voice):
        t = self.g[voice[0]].phonemize([speakable(text)], strip=True)[0]
        for a, b in sorted(COMMON + (GB if voice[0] == "b" else US), key=lambda x: -len(x[0])): t = t.replace(a, b)
        return "".join(c for c in t.replace("^", "") if c in self.vocab)

    def __call__(self, text, voice="bm_george", speed=1.0):
        if voice not in self.voices:
            self.voices[voice] = np.fromfile(paths.SPEECH / "voices" / f"{voice}.bin", np.float32).reshape(-1, 1, 256)
        ph, out = self.phonemes(text, voice), []
        while ph:
            cut = len(ph)
            if cut > 400: cut = max(ph.rfind(c, 100, 400) for c in ",;: ") + 1 or 400
            part, ph = ph[:cut].strip(), ph[cut:]
            if not part: continue
            ids = [self.vocab[c] for c in part]
            v = self.voices[voice]
            a = self.s.run(None, {"input_ids": np.array([[0, *ids, 0]], np.int64), "style": v[min(len(ids), len(v) - 1)], "speed": np.array([speed], np.float32)})[0][0]
            loud = np.flatnonzero(np.abs(a) > 0.004)              # trim long silences at each end
            if len(loud): a = a[max(0, loud[0] - 600): loud[-1] + 2400]
            out.append(a.astype(np.float32))
        return np.concatenate(out) if out else np.zeros(0, np.float32)


def chime(kind="wake"):
    """Soft two-note chime, made with maths."""
    r = Speak.RATE
    notes = {"wake": (587.3, 880.0), "alert": (659.3, 987.8, 1318.5)}[kind]
    out = np.zeros(int(r * (0.09 * len(notes) + 0.35)), np.float32)
    for i, f in enumerate(notes):
        t = np.arange(int(r * 0.38)) / r
        n = np.sin(2 * np.pi * f * t) * np.exp(-t * 11) * np.minimum(1, t / 0.012) * 0.13
        s = int(r * 0.09 * i); out[s: s + len(n)] += n[: len(out) - s].astype(np.float32)
    return out
