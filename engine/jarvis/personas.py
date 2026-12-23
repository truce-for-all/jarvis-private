import json
import re

VOICES = {"bm_george": "George (British man)", "bm_fable": "Fable (British man)", "bm_daniel": "Daniel (British man)", "bm_lewis": "Lewis (British man)",
          "bf_emma": "Emma (British woman)", "bf_isabella": "Isabella (British woman)", "bf_alice": "Alice (British woman)", "bf_lily": "Lily (British woman)",
          "af_heart": "Heart (American woman)", "af_bella": "Bella (American woman)", "af_nicole": "Nicole (American woman, soft)",
          "am_michael": "Michael (American man)", "am_fenrir": "Fenrir (American man)", "am_puck": "Puck (American man)"}

BUILTIN = {
    "jarvis": dict(name="Jarvis", voice="bm_george", color="#f0a43a", speed=1.0, about="Calm, dry British wit",
                   style="Calm, precise and unflappable, with dry British understatement. A light touch of wit when it suits, never at the user's expense.",
                   ok=["Very good.", "Certainly.", "Of course."], no="As you wish."),
    "friday": dict(name="Friday", voice="bf_emma", color="#ff7a59", speed=1.08, about="Warm and quick",
                   style="Warm, bright and quick. Short friendly sentences, like a capable friend who is already on it.",
                   ok=["You got it!", "Easy.", "Sure thing!"], no="No problem."),
    "coach": dict(name="Coach", voice="am_fenrir", color="#e5484d", speed=1.08, about="Direct and motivating",
                  style="Direct, energetic and motivating. Push the user towards the next concrete step. No waffle.",
                  ok=["Good.", "That's how we do it.", "Locked in."], no="Your call."),
    "professor": dict(name="Professor", voice="bm_fable", color="#5b9dd9", speed=0.96, about="Patient, good analogies",
                      style="Patient and curious. Explain with one simple everyday analogy when explaining something. Never condescending.",
                      ok=["Splendid.", "Quite right.", "There we are."], no="Perfectly reasonable."),
    "sage": dict(name="Sage", voice="af_nicole", color="#6fbf8f", speed=0.94, about="Gentle listener",
                 style="Gentle, unhurried and kind. Listen first, reflect what you heard, and ask at most one soft question.",
                 ok=["Of course.", "Gladly.", "That's taken care of."], no="That's all right."),
    "rogue": dict(name="Rogue", voice="am_puck", color="#b78af0", speed=1.05, about="Sarcastic but helpful",
                  style="Sarcastic and cheeky, but always genuinely helpful. Tease the situation, never insult the user.",
                  ok=["Fine, fine.", "Oh, the glamour.", "Try to contain your excitement."], no="Suit yourself."),
}


def all_personas(store):
    out = {k: dict(v, id=k, builtin=True) for k, v in BUILTIN.items()}
    for r in store.q("select * from personas"):
        out[r["id"]] = dict(json.loads(r["spec"]), id=r["id"], builtin=False)
    return out


def current(store):
    a = all_personas(store)
    return a.get(store.get("persona")) or a["jarvis"]


def save_custom(store, spec):
    name = re.sub(r"\s+", " ", str(spec.get("name", ""))).strip()[:30]
    if not name:
        raise ValueError("Give it a name first")
    pid = spec.get("id") or "my-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    others = {p["name"].lower() for k, p in all_personas(store).items() if k != pid}
    if pid in BUILTIN or name.lower() in others:
        raise ValueError("There is already a personality with that name")
    voice = spec.get("voice") if spec.get("voice") in VOICES else "bm_george"
    color = spec.get("color") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(spec.get("color"))) else "#f0a43a"
    d = dict(name=name, voice=voice, color=color, speed=min(1.3, max(0.7, float(spec.get("speed") or 1))), about=str(spec.get("about") or "Your own")[:80],
             style=str(spec.get("style") or "Friendly and clear.")[:800], ok=["Certainly.", "Of course."], no="As you wish.")
    store.x("insert or replace into personas values(?,?)", pid, json.dumps(d))
    return pid
