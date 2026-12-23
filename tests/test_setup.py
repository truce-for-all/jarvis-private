import hashlib, json, subprocess, sys
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "setup"))
import fetch

def models(tmp, *a): return subprocess.run([sys.executable, "-B", str(ROOT / "setup/models.py"), *a], env={"JARVIS_ASSETS": str(tmp), "PATH": "/usr/bin:/bin", "HOME": str(tmp)}, capture_output=True, text=True, timeout=30)

def test_wrong_file_is_thrown_away(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch.subprocess, "run", lambda *a, **k: (tmp_path / "x.onnx.part").write_bytes(b"evil"))
    with pytest.raises(RuntimeError): fetch.fetch("https://example.com/x", tmp_path / "x.onnx", 4, hashlib.sha256(b"good").hexdigest())
    assert not list(tmp_path.glob("x*"))
    monkeypatch.setattr(fetch.subprocess, "run", lambda *a, **k: (tmp_path / "x.onnx.part").write_bytes(b"good"))
    assert "verified" in fetch.fetch("https://example.com/x", tmp_path / "x.onnx", 4, hashlib.sha256(b"good").hexdigest()) and (tmp_path / "x.onnx").read_bytes() == b"good"
    with pytest.raises(ValueError): fetch.fetch("http://example.com/x", tmp_path / "y", 1, "")

def test_every_part_is_pinned():
    parts = json.loads((ROOT / "setup/parts.json").read_text()); assert len(parts) == 25
    for p in parts: assert p["url"].startswith("https://") and len(p["sha256"]) == 64 and p["size"] > 0 and p["licence"] and ".." not in p["dest"] and "/main/" not in p["url"] and "/master/" not in p["url"]

@pytest.mark.parametrize("bad", [["../../x", "m.gguf", "--id", "a"], ["a/b", "../m.gguf", "--id", "a"], ["a/b", "m.gguf", "--id", "../a"], ["a/b", "m.sh", "--id", "a"]])
def test_strange_names_refused(tmp_path, bad): r = models(tmp_path, "add", *bad, "--label", "x", "--yes"); assert r.returncode and not list(tmp_path.iterdir())

def test_default_and_remove(tmp_path):
    d = tmp_path / "models"; d.mkdir(); (d / "a.gguf").write_text("x"); (d / "b.gguf").write_text("x")
    (d / "models.json").write_text(json.dumps({"default": "a", "models": {k: dict(label=k, file=k + ".gguf", note="n") for k in "ab"}}))
    assert models(tmp_path, "default", "b").returncode == 0 and "* b" in models(tmp_path, "list").stdout
    code = "import sys; sys.path.insert(0, sys.argv[1]); from jarvis.llm import installed; print(list(installed()))"
    r = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT / "engine")], env={"JARVIS_ASSETS": str(tmp_path), "HOME": str(tmp_path)}, capture_output=True, text=True); assert "['b', 'a']" in r.stdout, r.stderr
    assert models(tmp_path, "remove", "b").returncode == 0 and not (d / "b.gguf").exists() and (d / "a.gguf").exists() and json.loads((d / "models.json").read_text())["default"] == "a"
