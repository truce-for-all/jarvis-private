"""Checks each sentence against what really happened before it is spoken."""
import re

VERBS = {
    "note": r"noted|jotted|written (?:it |that )?down|wrote (?:it |that )?down",
    "todo": r"ticked|crossed|checked off",
    "reminder": r"scheduled",
    "open": r"opened|launched",
    "memory": r"remembered|memori[sz]ed|forgotten",
    "clipboard": r"copied",
    "volume": r"muted|unmuted|turned (?:it |that |the \w+ )?(?:up|down)",
    "script": r"ran|executed",
    "": r"added|saved|set|created|deleted|removed|cancell?ed|updated|changed|cleared|started|stopped|made|put|completed|finished|switched|moved|renamed|marked|logged|recorded|stored|done|taken care of|sorted|handled|arranged",
    "never": r"sent|e-?mailed|texted|messaged|called|phoned|booked|ordered|bought|paid|posted|uploaded|downloaded|installed|printed|published|replied|googled|browsed|purchased|reserved",
    "read": r"checked|looked|searched|read|scanned|found|gone through|reviewed",
}
PAST = "|".join(VERBS.values())
ING = {"adding": "", "saving": "", "setting": "", "creating": "", "deleting": "", "removing": "", "cancelling": "", "canceling": "", "opening": "open", "launching": "open",
       "copying": "clipboard", "switching": "persona", "muting": "volume", "running": "script", "starting": "", "sending": "never", "calling": "never", "emailing": "never",
       "booking": "never", "ordering": "never", "searching": "read", "checking": "read", "looking": "read", "reading": "read"}
NOUNS = [("timer", r"\btimers?\b"), ("reminder", r"\bremind(er|ers)?\b"), ("note", r"\bnotes?\b"), ("todo", r"\bto-?\s?dos?\b|\btask list\b|\bshopping list\b|\byour list\b"),
         ("clipboard", r"\bclipboard\b"), ("volume", r"\bvolume\b"), ("script", r"\b(script|shortcut)\b"), ("memory", r"\bmemory\b"), ("persona", r"\bpersonality\b")]
I = r"(?:i've|i have|i’ve|i had|i just|i'd|i|we've|we have)"
FILL = r"(?:\s+(?:now|already|just|also|gone ahead and|successfully|been|duly|gladly|quickly|again))*"
THING = r"\b(timers?|reminders?|notes?|to-?\s?dos?|tasks?|lists?|files?|folders?|apps?|messages?|e-?mails?|texts?|calls?|orders?|bookings?|payments?|clipboard|volume|scripts?|shortcuts?|alarms?|items?|memory|personality)\b"
SOLO = r"added|saved|created|deleted|removed|cancell?ed|updated|noted|done|sorted|handled|opened|copied|completed|finished|scheduled|sent|remembered|forgotten|ticked off|crossed off|taken care of|set(?=\s*(?:[.!,]|$))"
CLAIM = [re.compile(rf"\b{I}{FILL}\s+({PAST})\b"),
         re.compile(rf"^(?:(?:ok|okay|right|sure|certainly|great|and|very good|of course)[,.! ]+)*(?:all |it's |that's |it is |that is |everything is |you're all |consider (?:it|that) )?({SOLO})\b(?! (?:you|i|we)\b)")]
PASSIVE = re.compile(rf"\b(?:is|are|has been|have been|'s been|it's|that's|they're|you're)(?:\s+(?:now|all|already|successfully|officially|safely))*\s+({PAST})\b")
SHORT_PASSIVE = re.compile(rf"\b(?:reminder|timer|note|to-?do|task|volume|item|alarm|file|app|e-?mail|message)s?\s+(?:is\s+|now\s+)?({PAST})\b")
PROMISE = re.compile(r"\bi(?:'ll|’ll| will| am going to|'m going to)\s+(?:be sure to |make sure to |go ahead and |now |just |gladly )?(remind|notify|alert|wake|set|add|save|delete|remove|cancel|create|open|send|email|call|remember|note|write|let you know|keep an eye|check|book|order|text)\b")
NEG = re.compile(r"\b(need to know|when you|when would|when should|would like|tell me|not|n't|can't|cannot|couldn't|didn't|haven't|hasn't|won't|unable|never|no way to|without|unless|if you|would you like|shall i|should i|do you want|want me to|if|once|before|could|can|may|might)\b|n’t|\?\s*$")


def _cat(sentence, verb):
    for c, rx in VERBS.items():
        if re.fullmatch(rx, verb): cat = c; break
    else: cat = ""
    if cat in ("never", "read"): return cat
    for c, rx in NOUNS:
        if re.search(rx, sentence): return c
    return cat


def claims(sentence):
    """Categories of finished actions this sentence says happened."""
    s = re.sub(r"[\"“][^\"”]*[\"”]", "it", sentence).lower().replace("’", "'").strip()      # names in quotes are not claims
    out = []
    for part in re.split(r"(?<=[,;:])\s+(?=but\b|though\b|however\b|so\b)|;\s+|\s+—\s+|\s+but\s+", s):
        if NEG.search(part): continue
        for rx in CLAIM:
            for m in rx.finditer(part): out.append(_cat(part, m[1]))
        thing = re.search(THING, part)
        if thing or (len(part.split()) <= 8 and re.match(r"(?:\w+[,.!]? )?(?:it|that|this|they|everything|you)\b", part)):
            for m in PASSIVE.finditer(part):
                if re.search(rf"{PAST}", m[1]) and not (re.fullmatch(VERBS["never"] + "|" + VERBS["read"], m[1]) and not thing): out.append(_cat(part, m[1]))
        for m in SHORT_PASSIVE.finditer(part):
            if re.fullmatch(SOLO.replace("set(?=\\s*(?:[.!,]|$))", "set") + "|sent", m[1]): out.append(_cat(part, m[1]))
        m = PROMISE.search(part)
        if m:
            v = m[1]
            out.append({"remind": "reminder", "notify": "reminder", "alert": "reminder", "wake": "reminder", "let you know": "reminder", "keep an eye": "never", "open": "open", "remember": "memory",
                        "send": "never", "email": "never", "call": "never", "book": "never", "order": "never", "text": "never", "check": "read"}.get(v) or _cat(part, "added"))
        m = re.match(r"(?:(?:ok|okay|right|sure|certainly|very good|of course)[,.! ]+)*(\w+ing)\b", part)
        if m and m[1] in ING:
            c = ING[m[1]]
            out.append(c if c in ("never", "read") else _cat(part, "added") or c)
    return out


def false_claim(sentence, done, about_past=False, history=()):
    """done: categories that succeeded this turn. True when the sentence claims something that didn't happen."""
    ok = set(done) | (set(history) if about_past else set())
    acted = ok - {"read", "calc"}
    for c in claims(sentence):
        if c == "never": return True
        if c == "read":
            if "read" not in ok and not re.search(r"\bfound (it|that|this)\b", sentence.lower()): return True
        elif c == "":
            if not acted: return True
        elif c not in ok: return True
    return False


SUM = re.compile(r"\d.*(\bplus\b|\bminus\b|\btimes\b|\bdivided\b|\bmultipl|\bpercent\b|%|\bsplit\b|[+*/×÷]|\bsquared?\b|\bsubtract\b|\bhalf of\b)|\bsquare root\b|\b(?:split|divide|multiply|subtract|half of|double|triple)\b.*\d|\d.*\b(?:between|shared|each)\b.*\d|\bhow much is\b.*\d.*\d", re.I)


def needs_sum(user):
    return bool(SUM.search(user)) and len(re.findall(r"\d", user)) >= 1


CANNOT = [(r"e-?mail", "send emails"), (r"text|message|whatsapp|dm", "send messages"), (r"call|phone|ring|facetime", "make calls"), (r"book|reserve", "make bookings"), (r"order|buy|purchase", "buy things"), (r"tweet|post", "post things online")]


def cannot(user):
    """Parts of a request no tool can do, e.g. 'and text Priya'. -> ['send messages']"""
    out = []
    for part in re.split(r"[,;.!?]|\band then\b|\band\b|\bthen\b|\balso\b", user.lower()):
        part = re.sub(r"^\s*(please|can you|could you|would you|will you|go ahead|just|jarvis|hey jarvis|\s)+", "", part)
        if re.search(r"\b(to-?\s?dos?|list|notes?|remind|reminder|tick|parcel|letter)\b", part): continue
        for rx, what in CANNOT:
            if re.match(rf"(?:{rx})\s+(?!off\b|book|message\b|is\b|are\b|was\b|it (?:a|the)\b)\w", part): out.append(what)
    return out


CANT_SAID = re.compile(r"can't|cannot|can not|unable|not able|don't have|do not have|no way|won't be able|couldn't", re.I)
YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "absolutely", "definitely", "affirmative", "correct", "confirm", "confirmed", "certainly", "aye"}
YES_FILL = {"please", "thanks", "thank", "you", "that's", "thats", "right", "it", "that", "do", "go", "ahead", "the", "one", "i", "am", "i'm", "of", "course", "for", "it's", "fine", "uh", "um"}
NO = {"no", "nope", "nah", "don't", "dont", "not", "never", "cancel", "stop", "leave", "keep", "wait", "nevermind", "hold", "negative", "won't"}
ACT = {"delete": {"delete", "remove"}, "remove": {"remove", "delete"}, "forget": {"forget", "delete"}, "cancel": {"cancel"}, "run": {"run", "start"}}


def yes_no(text, verb="", names=()):
    """'yes' only for a plain, complete yes. Anything mixed or longer is not a yes."""
    w = re.findall(r"[a-z']+", text.lower().replace("’", "'"))
    if not w: return None
    act = ACT.get(verb, {verb} if verb else set())
    w = [x for x in w if x not in {n.lower() for n in names}]
    if any(x in NO and x not in act for x in w): return "no"
    core = any(x in YES for x in w) or " ".join(w) in ("go ahead", "do it", "please do", "go for it", "of course", "that's right")
    if core and all(x in YES | YES_FILL | act for x in w): return "yes"
    return None


STOPS = {"stop", "stop it", "stop talking", "please stop", "stop please", "be quiet", "quiet", "shut up", "enough", "that's enough", "never mind", "nevermind", "hush", "silence", "okay stop", "ok stop", "stop stop", "that's all", "stop now"}


def is_stop(text, names=("jarvis",)):
    w = [x for x in re.findall(r"[a-z']+", text.lower().replace("’", "'")) if x not in {n.lower() for n in names} | {"hey"}]
    return " ".join(w) in STOPS or (bool(w) and set(w) == {"stop"})


def echo_of(heard, spoken):
    """Did the microphone just pick up Jarvis's own words?"""
    h = re.findall(r"[a-z0-9]+", heard.lower()); s = re.findall(r"[a-z0-9]+", spoken.lower())
    if not h: return True
    if not s: return False
    from difflib import SequenceMatcher
    if len(h) <= 3:                                              # short scraps are often misheard, so compare the sounds
        a, b = "".join(h), "".join(s)
        if len(h) <= 2 and " ".join(h) in " ".join(s): return True
        return len(a) >= 4 and max((SequenceMatcher(None, a, b[i:i + len(a)], autojunk=False).ratio() for i in range(max(1, len(b) - len(a) + 1))), default=0) >= 0.75
    m = sum(b.size for b in SequenceMatcher(None, h, s, autojunk=False).get_matching_blocks())
    return m / len(h) >= 0.65


def sentences(buf, final=False):
    """-> (complete sentences, remainder)."""
    out, start = [], 0
    for m in re.finditer(r"[.!?…]+[\"')\]”’]*(?=\s)|\n+", buf):
        piece = buf[start:m.end()].strip()
        if re.search(r"\b(?:mr|mrs|ms|dr|st|prof|e\.g|i\.e|vs|approx)\.$|^\d+\.$", piece, re.I): continue
        if piece: out.append(piece)
        start = m.end()
    rest = buf[start:]
    if final and rest.strip(): out.append(rest.strip()); rest = ""
    return out, rest


def plain(text):
    """Remove formatting that would sound silly aloud."""
    t = re.sub(r"```.*?```", " ", text, flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", t, flags=re.M)
    t = re.sub(r"[*_`#]+", "", t)
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", t)
    return re.sub(r"[ \t]+", " ", t).strip()
