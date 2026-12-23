"""Telling Jarvis's own voice apart from the user's: work out how the sound it is playing comes back into the microphone, and take it away."""
import threading

import numpy as np

SR = 16000


class Played:
    """The last 48 seconds of what the speaker was given, on a clock, at the microphone's rate."""
    N = 48 * SR

    def __init__(self):
        self.buf = np.zeros(self.N, np.float32); self.next = 0; self.lock = threading.Lock(); self.loud_until = 0.0

    def add(self, x, rate, t):
        m = round(len(x) * SR / rate)
        y = np.interp((np.arange(m) + 0.5) * len(x) / m - 0.5, np.arange(len(x)), x).astype(np.float32) * 32767
        with self.lock:
            i = int(t * SR)
            if abs(i - self.next) < 0.2 * SR: i = self.next                  # small timing wobbles are not gaps
            elif i > self.next: self._wipe(self.next, i)
            else: i = self.next
            self.buf[np.arange(i, i + m) % self.N] = y; self.next = i + m
            if np.abs(y).max(initial=0) > 60: self.loud_until = t + m / SR

    def _wipe(self, a, b):
        if b - a >= self.N: self.buf[:] = 0
        else: self.buf[np.arange(a, b) % self.N] = 0

    def get(self, start, n):
        """n samples starting at clock time `start`; silence where nothing was played."""
        i = int(start * SR); idx = np.arange(i, i + n)
        with self.lock:
            out = self.buf[idx % self.N].copy(); out[(idx >= self.next) | (idx < self.next - self.N)] = 0
        return out


BACK, AHEAD, TAPS = int(0.45 * SR), int(0.05 * SR), 1900


def leftover(mic, played, end):
    """mic: recent microphone samples ending at clock time `end`. -> what remains once Jarvis's own voice is taken out."""
    mic = mic.astype(np.float32); n = len(mic)
    ref = played.get(end - n / SR - BACK / SR, n + BACK + AHEAD)
    on = np.flatnonzero(np.abs(ref) > 60)
    if n < 1600 or not len(on): return mic
    a, b = max(0, on[0] - BACK), min(n, on[-1] + 1600)                       # only the stretch where its voice could be heard
    if b - a < 1600: return mic
    if a > 0 or b < n:
        out = mic.copy(); out[a:b] = _take_away(mic[a:b], ref[a: b + BACK + AHEAD]); return out
    return _take_away(mic, ref)


def _solve(auto, r, rounds=60):
    """Best-fitting echo path: a Toeplitz system by conjugate gradients, with quick transforms instead of a big matrix."""
    n = len(auto); size = 1 << int(np.ceil(np.log2(2 * n)))
    c = np.zeros(size); c[:n] = auto; c[0] *= 1 + 3e-3; c[0] += 1; c[size - n + 1:] = auto[:0:-1]
    C = np.fft.rfft(c)
    h = np.zeros(n); g = r.astype(np.float64).copy(); p = g.copy(); gg = float(g @ g); stop = gg * 1e-6
    for _ in range(rounds):
        if gg <= stop: break
        z = np.zeros(size); z[:n] = p; q = np.fft.irfft(C * np.fft.rfft(z), size)[:n]
        a = gg / float(p @ q); h += a * p; g -= a * q; new = float(g @ g); p = g + (new / gg) * p; gg = new
    return h.astype(np.float32)


def _take_away(mic, ref):
    n = len(mic)
    size = 1 << int(np.ceil(np.log2(len(ref) + n)))
    F, M = np.fft.rfft(ref, size), np.fft.rfft(mic, size)
    cross = np.fft.irfft(F * np.conj(M) / (np.abs(F) * np.abs(M) + 1e-3 * np.mean(np.abs(F) * np.abs(M)) + 1e-9), size)[: BACK + AHEAD]
    plain = np.fft.irfft(F * np.conj(M), size)[: BACK + AHEAD]
    best = mic; low = float(np.sum(mic ** 2))
    for c in (cross, plain):                                                 # two ways of finding the delay; keep whichever explains more
        at = int(np.argmax(np.abs(c))) + 160                                 # ref[at - k] is heard k samples later
        first = max(at, TAPS - 1)
        x = ref[first - TAPS + 1: first + n]
        if len(x) < n + TAPS - 1: x = np.pad(x, (0, n + TAPS - 1 - len(x)))
        X = np.fft.rfft(x, size * 2); m = len(x)
        auto = np.fft.irfft(np.abs(X) ** 2, size * 2)[:TAPS]
        y = np.zeros(m, np.float32); y[TAPS - 1:] = mic
        r = np.fft.irfft(np.conj(X) * np.fft.rfft(y, size * 2), size * 2)[:TAPS]
        h = _solve(auto, r)
        rest = mic - np.fft.irfft(X * np.fft.rfft(h, size * 2), size * 2)[TAPS - 1: TAPS - 1 + n].astype(np.float32)
        e = float(np.sum(rest ** 2))
        if e < low: best, low = rest, e
    return best


def rms(x): return float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0


def anyone(mic, rest, w=4096):
    """Is there any quarter of a second where most of the sound was not Jarvis's own?"""
    top = loudest(mic, w)
    return any(rms(rest[i:i + w]) > max(150, 0.45 * rms(mic[i:i + w]), 0.4 * top) for i in range(0, max(1, len(mic) - w + 1), 1024))


def loudest(x, w=4096):
    return max(rms(x[i:i + w]) for i in range(0, max(1, len(x) - w + 1), 1024))
