"""Runs the language model (llama.cpp) on a private file socket: no network port at all."""
import http.client
import json
import os
import re
import secrets
import signal
import socket
import subprocess
import threading
import time

from . import paths

MODELS = {}                                              # filled from models/models.json, which setup/models.py writes
CTX = 8192


def installed():
    """Models that are really there, the default one first."""
    try: c = json.loads((paths.MODELS / "models.json").read_text())
    except (OSError, ValueError): c = {}
    now = {k: v for k, v in (c.get("models") or {}).items() if re.fullmatch(r"[a-z0-9.\-]+\.gguf", v.get("file", "")) and (paths.MODELS / v["file"]).exists()}
    MODELS.update(now)
    for k in [k for k in MODELS if k not in now]: MODELS.pop(k, None)
    return dict(sorted(MODELS.items(), key=lambda kv: kv[0] != c.get("default")))


installed()


class Unix(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class LLM:
    def __init__(self):
        self.proc = None
        self.model = None
        self.key = secrets.token_hex(24)
        self.sock = str(paths.DATA / "run/llm.sock")
        self.pidfile = paths.DATA / "run/llm.pid"
        self.lock = threading.Lock()
        self.ready = False

    def _reap(self):
        """Clear up our own model runner if a crash left it behind. Checks it really is ours first."""
        try:
            pid = int(self.pidfile.read_text())
            cmd = subprocess.run(["/bin/ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
            if str(paths.LLAMA / "llama-server") in cmd and self.sock in cmd:
                os.kill(pid, signal.SIGTERM)
                time.sleep(0.5)
        except (OSError, ValueError):
            pass
        for p in (self.pidfile, self.sock):
            try: os.unlink(p)
            except OSError: pass

    def start(self, model, use_draft=True, wait=120):
        with self.lock:
            self.stop()
            self._reap()
            m = MODELS[model]
            keyfile = paths.DATA / "run/llm.key"
            keyfile.touch(0o600); keyfile.write_text(self.key)
            argv = [str(paths.LLAMA / "llama-server"), "-m", str(paths.MODELS / m["file"]), "--host", self.sock, "--api-key-file", str(keyfile),
                    "-c", str(CTX), "-np", "1", "-ngl", "99", "-fa", "on", "--jinja", "--offline", "--no-webui",
                    "--cache-ram", "768", "--ctx-checkpoints", "10", "-cms", "256", "--reasoning-budget", "0", "-t", "4"]
            if use_draft and m.get("draft") and (paths.MODELS / m["draft"]).exists():
                argv += ["--spec-type", m["spec"], "--model-draft", str(paths.MODELS / m["draft"]), "--spec-draft-n-max", "3", "-ngld", "99"]
            argv += os.environ.get("JARVIS_LLM_EXTRA", "").split()
            log = open(paths.DATA / "run/llm.log", "w")
            self.proc = subprocess.Popen(argv, stdout=log, stderr=log, stdin=subprocess.DEVNULL, cwd=str(paths.DATA / "run"))
            self.pidfile.write_text(str(self.proc.pid))
            t = time.time()
            while time.time() - t < wait:
                if self.proc.poll() is not None:
                    raise RuntimeError("the model stopped while starting")
                try:
                    c = Unix(self.sock, 2); c.request("GET", "/health"); r = c.getresponse(); r.read(); c.close()
                    if r.status == 200:
                        os.chmod(self.sock, 0o600)
                        keyfile.unlink(missing_ok=True)
                        self.model, self.ready = model, True
                        return time.time() - t
                except OSError:
                    pass
                time.sleep(0.15)
            raise RuntimeError("the model took too long to start")

    def stop(self):
        self.ready = False
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(8)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait()
        self.proc = None

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def post(self, path, body, timeout=60):
        c = Unix(self.sock, timeout)
        c.request("POST", path, json.dumps(body), {"Content-Type": "application/json", "Authorization": "Bearer " + self.key})
        return c, c.getresponse()

    def json(self, path, body, timeout=60):
        c, r = self.post(path, body, timeout)
        try: return json.loads(r.read())
        finally: c.close()

    def chat(self, messages, tools=None, cancel=None, max_tokens=400, temperature=0.3, tool_choice="auto"):
        """Yields ('text', piece) and finally ('tools', [(id, name, args)]), ('stats', {...})."""
        body = dict(messages=messages, stream=True, max_tokens=max_tokens, temperature=temperature, top_p=0.95, cache_prompt=True,
                    chat_template_kwargs={"enable_thinking": False}, timings_per_token=False)
        if tools:
            body.update(tools=tools, tool_choice=tool_choice, parallel_tool_calls=True)
        c, r = self.post("/v1/chat/completions", body, 90)
        try:
            if r.status != 200:
                raise RuntimeError(f"model error {r.status}: {r.read()[:300]!r}")
            calls, stats = {}, {}
            for raw in r:
                if cancel is not None and cancel.is_set():
                    return
                line = raw.decode("utf8", "replace").strip()
                if not line.startswith("data:"): continue
                if line == "data: [DONE]": break
                d = json.loads(line[5:])
                if "error" in d: raise RuntimeError(str(d["error"])[:300])
                if d.get("timings"): stats = d["timings"]
                for ch in d.get("choices", []):
                    delta = ch.get("delta", {})
                    if delta.get("content"): yield "text", delta["content"]
                    for t in delta.get("tool_calls") or []:
                        e = calls.setdefault(t.get("index", 0), ["", "", ""])
                        e[0] = t.get("id") or e[0]
                        e[1] += (t.get("function") or {}).get("name") or ""
                        e[2] += (t.get("function") or {}).get("arguments") or ""
            if calls:
                out = []
                for k in sorted(calls):
                    i, n, a = calls[k]
                    try: args = json.loads(a or "{}")
                    except ValueError: args = {}
                    out.append((i or f"call{k}", n, args))
                yield "tools", out
            yield "stats", stats
        finally:
            c.close()
