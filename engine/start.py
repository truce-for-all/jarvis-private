import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jarvis.main import Engine
Engine("--no-audio" not in sys.argv).run()
