"""Download files and prove they are the right ones. Every file must match its published fingerprint or it is thrown away."""
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def assets():
    return Path(os.environ.get("JARVIS_ASSETS", Path.home() / "Library/Application Support/Jarvis Private"))


def digest(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(1 << 22)
            if not b: return h.hexdigest()
            h.update(b)


def good(p, size, sha256):
    return p.is_file() and p.stat().st_size == size and digest(p) == sha256


def fetch(url, dest, size, sha256):
    if not url.startswith("https://"): raise ValueError("only https downloads are allowed")
    dest = Path(dest); part = dest.with_name(dest.name + ".part")
    if good(dest, size, sha256): return "already there"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if part.exists() and part.stat().st_size > size: part.unlink()
    if not (part.exists() and part.stat().st_size == size):
        subprocess.run(["curl", "-sSfL", "--proto", "=https", "--proto-redir", "=https", "-C", "-", "--retry", "5", "-o", str(part), url], check=True)
    if not good(part, size, sha256):
        part.unlink(missing_ok=True); raise RuntimeError(f"{dest.name} did not match its fingerprint, so it was deleted")
    part.replace(dest); return "downloaded and verified"


def main():
    parts = json.loads((Path(__file__).parent / "parts.json").read_text()); root = assets()
    todo = [p for p in parts if not good(root / p["dest"], p["size"], p["sha256"])]
    print(f"Speech parts: {len(parts) - len(todo)} of {len(parts)} ready, {sum(p['size'] for p in todo) / 1e9:.2f} GB to download", flush=True)
    if "--dry-run" in sys.argv:
        for p in todo: print("  would download", p["dest"], f"{p['size'] / 1e6:.1f} MB from", p["url"])
        return
    with ThreadPoolExecutor(4) as pool:
        for p, r in zip(todo, pool.map(lambda p: fetch(p["url"], root / p["dest"], p["size"], p["sha256"]), todo)): print(" ", p["dest"], r, flush=True)


if __name__ == "__main__": main()
