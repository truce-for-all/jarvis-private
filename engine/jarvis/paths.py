"""Where everything lives. Tests point JARVIS_HOME / JARVIS_NOTES / JARVIS_ROOTS somewhere else."""
import os
from pathlib import Path

HOME = Path.home()
DATA = Path(os.environ.get("JARVIS_HOME", HOME / "Library/Application Support/Jarvis Private"))
ASSETS = Path(os.environ.get("JARVIS_ASSETS", HOME / "Library/Application Support/Jarvis Private"))
NOTES = Path(os.environ.get("JARVIS_NOTES", HOME / "Jarvis Private/Notes"))
MODELS, SPEECH, LLAMA = ASSETS / "models", ASSETS / "speech", ASSETS / "runtime/llama"


def default_roots():
    env = os.environ.get("JARVIS_ROOTS")
    if env:
        return [Path(p) for p in env.split(":") if p]
    return [HOME / "Desktop", HOME / "Documents", HOME / "Downloads"]


def ensure():
    DATA.mkdir(parents=True, exist_ok=True)
    os.chmod(DATA, 0o700)
    NOTES.mkdir(parents=True, exist_ok=True)
    (DATA / "run").mkdir(exist_ok=True)
