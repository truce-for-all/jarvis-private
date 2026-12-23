"""Runs the engine inside the same kind of network block the app uses, and talks to it as the window does."""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parent.parent
REAL = Path(os.environ.get("JARVIS_ASSETS", Path.home() / "Library/Application Support/Jarvis Private"))

def profile(data):
    src = (ROOT / "app/main.swift").read_text(); p = src.split('let profile = """')[1].split('"""')[0]
    return p.replace("\\\"", '"').replace("\\(support)", str(data)).replace("\\(secret)", f'(subpath "{Path.home()}/.ssh") (subpath "{Path.home()}/Library/Keychains")')

@pytest.fixture
def box():
    d = Path(tempfile.mkdtemp(prefix="je-", dir="/tmp")).resolve(); (d / "f").mkdir(); return d

def run_blocked(box, code):
    return subprocess.run(["/usr/bin/sandbox-exec", "-p", profile(box), sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=40)

def test_block_stops_everything(box):
    code = r'''
import socket,subprocess,os
def t(n,f):
    try: f(); print("OPEN",n)
    except Exception as e: print("shut",n)
mk=lambda fam,ty,a:(lambda: socket.socket(fam,ty).connect(a))
t("tcp",mk(socket.AF_INET,socket.SOCK_STREAM,("1.1.1.1",443))); t("udp",mk(socket.AF_INET,socket.SOCK_DGRAM,("1.1.1.1",53))); t("v6",mk(socket.AF_INET6,socket.SOCK_DGRAM,("2606:4700:4700::1111",53)))
t("local",mk(socket.AF_INET,socket.SOCK_DGRAM,("127.0.0.1",9))); t("dns",lambda:socket.getaddrinfo("example.com",443))
def srv(h):
    s=socket.socket(); s.bind((h,0)); s.listen(1)
t("serve-lan",lambda:srv("0.0.0.0")); t("serve-local",lambda:srv("127.0.0.1"))
t("curl",lambda:subprocess.run(["/usr/bin/curl","-sm4","https://example.com"],check=True,capture_output=True))
t("child-of-shell",lambda:subprocess.run(["/bin/zsh","-c","/usr/bin/nc -z -w 3 1.1.1.1 443"],check=True,capture_output=True))
t("ping",lambda:subprocess.run(["/sbin/ping","-c1","-t3","1.1.1.1"],check=True,capture_output=True))
t("escape",lambda:subprocess.run(["/usr/bin/sandbox-exec","-p","(version 1)(allow default)","/usr/bin/curl","-sm4","https://example.com"],check=True,capture_output=True))
t("ssh-folder",lambda:open(os.path.expanduser("~/.ssh/known_hosts")).read()); t("othersock",lambda:socket.socket(socket.AF_UNIX).connect("/var/run/mDNSResponder"))
'''
    r = run_blocked(box, code); assert "shut tcp" in r.stdout, r.stderr; assert "OPEN" not in r.stdout, r.stdout

class Eng:
    def __init__(self, box, blocked=True, args=("--no-audio",)):
        env = dict(os.environ, JARVIS_HOME=str(box / "d"), JARVIS_NOTES=str(box / "n"), JARVIS_ROOTS=str(box / "f"), JARVIS_ASSETS=str(REAL)); (box / "d/run").mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, "-B", str(ROOT / "engine/start.py"), *args]
        self.p = subprocess.Popen((["/usr/bin/sandbox-exec", "-p", profile(box / "d")] if blocked else []) + cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); self.n, self.seen = 0, []
    def send(self, **m): self.p.stdin.write(json.dumps(m) + "\n"); self.p.stdin.flush()
    def until(self, f, secs=60):
        t = time.time()
        while time.time() - t < secs:
            l = self.p.stdout.readline()
            if not l: raise AssertionError("engine stopped: " + self.p.stderr.read()[-800:])
            m = json.loads(l); self.seen.append(m)
            if f(m): return m
        raise AssertionError("timed out")
    def rpc(self, method, **p):
        self.n += 1; self.send(cmd="rpc", id=self.n, method=method, params=p); n = self.n
        return self.until(lambda m: m["ev"] == "rpc" and m["id"] == n)
    def close(self):
        self.p.stdin.close(); self.p.wait(15)

def test_pages(box):
    e = Eng(box)
    try:
        assert e.until(lambda m: m["ev"] == "status")["blocked"] is True
        assert len(e.rpc("hello")["result"]["personas"]) == 6
        e.rpc("note_save", title="Hi/../there", text="x", new=True); assert len(e.rpc("notes")["result"]) == 1 and len(list((box / "n").iterdir())) == 1
        assert "error" in e.rpc("connection_add", name="Home", kind="folder", target=str(Path.home())) and "error" in e.rpc("connection_add", name="S", kind="folder", target="/System/Library") and "error" in e.rpc("connection_add", name="the", kind="folder", target=str(box / "f"))
        assert "error" in e.rpc("setting", key="evil", value=1) and "error" in e.rpc("__init__") and "error" in e.rpc("note", title="../../d/jarvis")
        assert "error" not in e.rpc("persona_save", spec=dict(name="Captain", style="A ship's captain", voice="bm_lewis", color="#00ff00")); assert "error" in e.rpc("persona_save", spec=dict(name="Jarvis"))
        e.rpc("reminder_add", text="stretch", when="in 1 second"); assert "stretch" in e.until(lambda m: m["ev"] == "announce", 10)["text"]; assert not e.rpc("reminders")["result"]
    finally: e.close()

def test_notices_when_block_is_missing(box):
    e = Eng(box, blocked=False)
    try: assert e.until(lambda m: m["ev"] == "status")["blocked"] is False
    finally: e.close()

@pytest.mark.skipif(not list((REAL / "models").glob("*.gguf")), reason="no model added yet")
def test_whole_conversation_while_blocked(box):
    e = Eng(box)
    try:
        e.until(lambda m: m["ev"] == "status" and m["ready"] and not m["loading"], 120)
        e.send(cmd="text", text="Add buy stamps to my to-do list"); assert "stamps" in e.until(lambda m: m["ev"] == "turn_end")["text"].lower()
        assert "stamps" in e.rpc("todos")["result"][0]["text"].lower()
        pid = int((box / "d/run/llm.pid").read_text()); l = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-p", str(pid), "-i"], capture_output=True, text=True).stdout; assert not l.strip(), l
        assert not (box / "d/run/llm.key").exists() and oct((box / "d").stat().st_mode)[-3:] == "700"
    finally: e.close()
    time.sleep(1); assert subprocess.run(["/bin/ps", "-p", str(pid)], capture_output=True).returncode != 0      # nothing left running
