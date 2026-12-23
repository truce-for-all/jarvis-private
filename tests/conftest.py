import os, sys, tempfile
from pathlib import Path
T = Path(tempfile.mkdtemp(prefix="jarvis-test-")).resolve()
for d in ("data", "notes", "files"): (T / d).mkdir()
os.environ.update(JARVIS_HOME=str(T / "data"), JARVIS_NOTES=str(T / "notes"), JARVIS_ROOTS=str(T / "files"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
