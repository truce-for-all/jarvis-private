"""Match what the user said to a real item by its meaningful words, never by 'the', 'my', 'about'..."""
import re
from difflib import SequenceMatcher

STOP = set("""a an the my your our his her their this that these those it its i me we you he she they them to for of in on at by
with from and or but is are was were be been do does did done has have had will would can could should shall about called
named titled one ones some any all please thing things stuff item items note notes reminder reminders todo todos to-do to-dos
task tasks timer timers list lists memory memories fact facts file files document documents entry up out off just
delete remove cancel forget open read find show get make tick mark complete finish finished s t re ve ll""".split())


def words(text):
    return re.findall(r"[^\W_]+", (text or "").lower().replace("’", "'").replace("'s", ""))


def stem(w):
    for suf in ("ings", "ing", "ies", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def content(text):
    return [w for w in words(text) if w not in STOP]


def same(a, b):
    if a == b or stem(a) == stem(b):
        return True
    if a.isdigit() or b.isdigit():
        return False
    return min(len(a), len(b)) >= 5 and SequenceMatcher(None, a, b).ratio() >= 0.84


def find(query, items, title=lambda x: x):
    """-> ('one', item) | ('many', [items]) | ('none', [])"""
    items = list(items)
    plain = " ".join(words(query))
    exact = [i for i in items if " ".join(words(title(i))) == plain] if plain else []
    if len(exact) == 1:
        return "one", exact[0]
    if len(exact) > 1:
        return "many", exact
    q = list(dict.fromkeys(content(query)))
    if not q:
        return "none", []
    scored = []
    for i in items:
        t = content(title(i))
        hit = sum(any(same(w, x) for x in t) for w in q)
        if hit:
            scored.append((hit / len(q), hit / max(len(t), 1), i))
    if not scored:
        return "none", []
    top = max(s[0] for s in scored)
    if top < 0.5:
        return "none", []
    best = [s for s in scored if s[0] == top]
    if len(best) == 1:
        return "one", best[0][2]
    whole = [s for s in best if s[1] == 1.0]      # the title has nothing else in it
    if len(whole) == 1:
        return "one", whole[0][2]
    return "many", [s[2] for s in best]
