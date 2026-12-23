# Licences

The code in this project is under the GNU GPL, version 3 or later (see `LICENSE`), because it uses a GPL pronunciation library. No models are included here. `setup.sh` downloads them from their publishers.

| Part | What it does | Licence |
|---|---|---|
| openWakeWord "hey jarvis" model | Wake word | **CC BY-NC-SA 4.0: personal, non-commercial use only** |
| openWakeWord shared models | Wake word | Apache 2.0 |
| NVIDIA Parakeet TDT 0.6B v2, converted by istupakov | Hearing | CC BY 4.0: credit NVIDIA |
| Kokoro 82M, converted by onnx-community | Voice | Apache 2.0 |
| Silero VAD | Notices when someone is talking | MIT |
| phonemizer-fork | Pronunciation | GPL 3.0 or later |
| eSpeak NG, through espeakng-loader | Pronunciation | Check the project; the loader package doesn't state one |
| llama.cpp | Runs the language model | MIT |
| Other Python libraries in `setup/requirements.txt` | Various | Mostly MIT, BSD or Apache; see each one |
| Language model | Whatever you choose | Shown by `setup/models.py` before it downloads |

**Because of the wake word, the assistant as a whole is for personal use.** For business use, swap in a wake word that allows it, and check everything above yourself.
