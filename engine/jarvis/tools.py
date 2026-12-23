"""Everything Jarvis can actually do. Each action returns a Result; what gets said about an action is written here,
from what really happened, and not by the language model."""
import hashlib
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import calc, paths, personas, safety, when
from .match import find
from .store import Store, day


@dataclass
class Result:
    ok: bool
    say: str = ""                 # exact words for the user (actions, errors, questions)
    data: str = ""                # facts for the model to answer from
    kind: str = "info"            # info | action | error | confirm
    cat: str = ""                 # what sort of thing was done, for checking claims
    untrusted: bool = False       # came from a file, clipboard or script
    pending: object = None


@dataclass
class Pending:
    verb: str                     # "delete", "forget", "cancel", "run" ...
    question: str
    run: object                   # does exactly the thing that was named, nothing else
    declined: str
    created: float = field(default_factory=time.time)


def err(msg, cat=""):
    return Result(False, msg, "FAILED: " + msg, "error", cat)


def S(desc, **props):
    req = [k for k, v in props.items() if not v.startswith("?")]
    return desc, {"type": "object", "properties": {k: {"type": "string", "description": v.lstrip("?")} for k, v in props.items()}, "required": req}


SPEC = {
    "create_note": S("Save a new note.", title="Short title", text="What the note should say, in the user's words"),
    "add_to_note": S("Add a line to an existing note.", title="Which note", text="What to add"),
    "read_note": S("Read one of the notes the user asked you to keep.", title="Words from its title, or its subject"),
    "delete_note": S("Delete a note.", title="Which note"),
    "add_todo": S("Add ONE thing to the to-do list. Call once per item.", text="Only the task itself, e.g. 'buy milk'. Never include words like 'add' or 'to-do list'"),
    "complete_todo": S("Tick off a to-do as done.", text="Which to-do"),
    "remove_todo": S("Delete a to-do.", text="Which to-do"),
    "set_timer": S("Start a countdown timer.", duration="How long, e.g. '10 minutes'", label="?What it is for"),
    "set_reminder": S("Set a spoken reminder or alarm. Only call it when the user has said when. If they haven't, ask them.", text="What to remind them about, e.g. 'call Dana'", when="The time exactly as the user said it, e.g. 'tomorrow at 3pm', 'in 20 minutes', 'every day at 9am'"),
    "cancel_reminder": S("Cancel a reminder or timer.", text="Which one"),
    "show_list": S("Look at the user's notes, to-dos, reminders and timers, or saved memories.", which="One of: notes, todos, reminders, memories"),
    "calculate": S("Exact arithmetic. Use for every sum, percentage or split. Put the whole problem in ONE expression that gives the final answer.", expression="e.g. '17.5% of 240' or '(84*1.1)/3'"),
    "find_files": S("Find the user's files by name.", query="Words from the file name"),
    "read_file": S("Read one of the user's own files (text, PDF or Word), such as a plan, letter, recipe or minutes.", name="File name, or words from it"),
    "open_file": S("Open a file on screen for the user.", name="File name, or words from it"),
    "open_app": S("Open an app on this computer.", name="App name"),
    "use_connection": S("Use one of the user's own saved Connections (an app, folder, script or shortcut they added).", name="Name of the connection"),
    "read_clipboard": S("See the text the user has copied."),
    "copy_to_clipboard": S("Put text on the clipboard.", text="Text to copy"),
    "set_volume": S("Change the computer's volume.", level="A number 0-100, or 'up', 'down', 'mute', 'unmute'"),
    "computer_status": S("Check memory, disk space, processor, battery and uptime."),
    "remember": S("Save a lasting fact about the user.", fact="The fact in the user's own words, starting with I or My, e.g. 'My sister is called Ana'"),
    "forget": S("Forget a saved fact.", fact="Which fact"),
    "search_past_chats": S("Search earlier conversations, only when the user mentions an earlier chat.", query="Words to look for"),
    "switch_personality": S("Change personality.", name="Jarvis, Friday, Coach, Professor, Sage, Rogue, or one the user made"),
}
SCHEMAS = [{"type": "function", "function": {"name": n, "description": d, "parameters": p}} for n, (d, p) in SPEC.items()]
MUTATING = {"create_note", "add_to_note", "delete_note", "add_todo", "complete_todo", "remove_todo", "set_timer", "set_reminder", "cancel_reminder",
            "open_file", "open_app", "use_connection", "copy_to_clipboard", "set_volume", "remember", "forget", "switch_personality"}
# Words the user would naturally use when asking for each thing (used after untrusted text has been read)
INTENT = {
    "create_note": r"\bnotes?\b|write|jot|save|record|remember", "add_to_note": r"note|add|write", "delete_note": r"delet|remov|note|bin", "add_todo": r"to-?\s?do|task|\badd|list|\bput\b|need to|have to|must|get\b",
    "complete_todo": r"done|tick|finish|complet|check|mark|to-?\s?do", "remove_todo": r"remov|delet|to-?\s?do|list", "set_timer": r"timer|minute|second|hour|count",
    "set_reminder": r"remind|alert|alarm|wake|tell me|forget|nudge|let me know", "cancel_reminder": r"cancel|stop|remind|timer|delet|remov", "open_file": r"open|show|launch", "open_app": r"open|launch|start|run|show|bring up|go to|use",
    "use_connection": r".", "copy_to_clipboard": r"copy|clipboard", "set_volume": r"volume|loud|quiet|mute|turn|sound|hear|soft", "remember": r"remember|memor|know|my|i'm|i am",
    "forget": r"forget|delet|remov", "switch_personality": r"switch|be|become|talk|personalit|change|want|as",
}


def short(s, n=60):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def run_cmd(argv, timeout=15):
    """Always a fixed list of arguments. No shell, so words can never become commands."""
    assert isinstance(argv, list) and os.path.isabs(argv[0])
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)


def spoken_list(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " or " + xs[-1]


class Tools:
    def __init__(self, store: Store, runner=run_cmd):
        self.s, self.run_cmd = store, runner
        self.on_change = lambda what: None
        self.chat_id = None
        self._apps = (0, {})
        self._shown = {}

    # ---- entry point
    def call(self, name, args):
        if name not in SPEC:
            return err("I don't have a way to do that.")
        props = SPEC[name][1]
        clean = {k: str(args[k])[:4000] for k in props["properties"] if isinstance(args, dict) and args.get(k) is not None}
        missing = [k for k in props["required"] if not clean.get(k, "").strip()]
        if missing:
            return err(f"I didn't catch the {missing[0]}.")
        try:
            return getattr(self, "t_" + name)(**clean)
        except subprocess.TimeoutExpired:
            return err("That took too long, so I stopped it.")
        except Exception as e:
            return err("Something went wrong and it didn't happen.", type(e).__name__)

    def elsewhere(self, query, skip=""):
        """Where else the user's own things match, so a wrong first guess doesn't end the search."""
        from .match import content, same
        q = content(query); out = []
        if not q: return ""
        enough = lambda t: sum(any(same(w, x) for x in t) for w in set(q)) >= max(1, len(set(q)) / 2)
        if skip != "note":
            for n in self.s.notes()[:300]:
                try: body = self.s.note_read(n["title"])
                except OSError: continue
                if enough(content(n["title"] + " " + body[:4000])): out.append(f"the note '{n['title']}' (use read_note)")
        if skip != "file":
            out += [f"the file '{p.name}' (use read_file)" for p in list(self.scan())[:20000] if enough(content(p.stem)) and safety.allowed(p, self.roots())][:5]
        return " Possible matches: " + ", ".join(out[:6]) + ". Look there before answering." if out else ""

    def _pick(self, query, items, what, title):
        how, got = find(query, items, title)
        if how == "one":
            return got, None
        if how == "many":
            return None, err(f"More than one {what} matches: {spoken_list([short(title(i), 40) for i in got[:4]])}. Which one?")
        return None, err(f"I couldn't find a {what} matching \"{short(query, 40)}\".")

    # ---- notes
    def t_create_note(self, title, text):
        t = self.s.note_new(title, text)
        self.on_change("notes")
        return Result(True, f"I've saved the note \"{t}\".", f"Saved note '{t}'", "action", "note")

    def t_add_to_note(self, title, text):
        n, e = self._pick(title, self.s.notes(), "note", lambda n: n["title"])
        if e: return e
        self.s.note_append(n["title"], text)
        self.on_change("notes")
        return Result(True, f"I've added that to the note \"{n['title']}\".", "Added", "action", "note")

    def t_read_note(self, title):
        n, e = self._pick(title, self.s.notes(), "note", lambda n: n["title"])
        if e:
            if e.say.startswith("More than"): return e
            f, _ = self._file(title)
            if f: return self.t_read_file(str(f))
            hint = self.elsewhere(title)
            return Result(True, "", f"No note is titled that.{hint}", "info", "read") if hint else e
        text = self.s.note_read(n["title"])
        bad = "secret" if safety.secret_name(n["title"] + ".txt") else safety.secret_in(text)
        if bad:
            return err(f"The note \"{n['title']}\" looks like it holds private codes or passwords, so I won't read it. You can open it on the Notes page.")
        return Result(True, "", f"Note '{n['title']}':\n{text[:6000]}", "info", "read", True)

    def t_delete_note(self, title):
        n, e = self._pick(title, self.s.notes(), "note", lambda n: n["title"])
        if e: return e
        t = n["title"]
        before = self.s.note_read(t)

        def go():
            if self.s.note_read(t) != before:
                return err(f"The note \"{t}\" has changed since I asked, so I left it alone.")
            self.s.note_delete(t)
            self.on_change("notes")
            return Result(True, f"I've deleted the note \"{t}\".", "Deleted", "action", "note")
        return self._ask("delete", f"Delete the note \"{t}\"? This can't be undone.", go, f"I've kept the note \"{t}\".")

    def _ask(self, verb, q, go, declined):
        return Result(True, q, "WAITING: the user must say yes first. Nothing has happened yet.", "confirm", "", False, Pending(verb, q, go, declined))

    # ---- to-dos
    def todos(self, done=False):
        return self.s.q("select * from todos" + ("" if done else " where done=0") + " order by done, id")

    def t_add_todo(self, text):
        m = re.fullmatch(r"(?:(?:please )?(?:add|put) )?(.+?) (?:on|onto|to|in) (?:my|the|your) (?:to-?\s?dos?|task|shopping)(?: list)?s?\.?", text.strip(), re.I)
        text = m[1] if m else text
        m = re.fullmatch(r"(?:add|put|get me) ((?:\S+ ?){1,3})", text.strip(), re.I)
        text = short(m[1] if m else text, 300)
        bits = [x.strip() for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", text) if x.strip()]
        if "," in text and len(bits) > 2 and all(len(x.split()) <= 3 for x in bits):      # "milk, eggs and bread" is three things
            for x in bits: self.s.x("insert into todos(text,created) values(?,?)", x, time.time())
            self.on_change("todos")
            return Result(True, f"I've added {len(bits)} things to your to-dos: {', '.join(bits[:-1])} and {bits[-1]}.", "Added", "action", "todo")
        self.s.x("insert into todos(text,created) values(?,?)", text, time.time())
        self.on_change("todos")
        return Result(True, f"I've added \"{text}\" to your to-dos.", "Added", "action", "todo")

    def t_complete_todo(self, text):
        t, e = self._pick(text, self.todos(), "to-do", lambda t: t["text"])
        if e: return e
        self.s.x("update todos set done=1 where id=?", t["id"])
        self.on_change("todos")
        return Result(True, f"I've ticked off \"{t['text']}\".", "Ticked off", "action", "todo")

    def t_remove_todo(self, text):
        t, e = self._pick(text, self.todos(True), "to-do", lambda t: t["text"])
        if e: return e

        def go():
            if not self.s.x("delete from todos where id=? and text=?", t["id"], t["text"]):
                return err("That to-do was already gone.")
            self.on_change("todos")
            return Result(True, f"I've removed \"{t['text']}\" from your to-dos.", "Removed", "action", "todo")
        return self._ask("remove", f"Remove \"{t['text']}\" from your to-dos?", go, f"I've kept \"{t['text']}\".")

    # ---- timers and reminders
    def reminders(self):
        return self.s.q("select * from reminders order by due")

    def t_set_timer(self, duration, label=""):
        try:
            secs = when.duration(duration)
        except when.WhenError as e:
            return err(f"I couldn't set the timer: {e}.")
        label = short(re.sub(r"\btimer\b", "", label, flags=re.I), 60)
        self.s.x("insert into reminders(text,due,kind,created) values(?,?,?,?)", label, time.time() + secs, "timer", time.time())
        self.on_change("reminders")
        return Result(True, f"Timer set for {when.say_duration(secs)}" + (f", for {label}." if label else "."), "Timer started", "action", "timer")

    def t_set_reminder(self, text, **kw):
        try:
            due, repeat = when.parse(kw["when"])
        except when.WhenError as e:
            return err(f"I haven't set that reminder: {e}.")
        text = short(re.sub(r"^(to|about|that)\s+", "", text.strip(), flags=re.I), 200)
        self.s.x("insert into reminders(text,due,repeat,created) values(?,?,?,?)", text, due.timestamp(), repeat, time.time())
        self.on_change("reminders")
        return Result(True, f"Reminder set for {when.say_when(due, None, repeat).removeprefix("on ")}: {text}.", "Reminder saved", "action", "reminder")

    @staticmethod
    def rem_title(r):
        return r["text"] or "timer"

    def rem_say(self, r):
        d = datetime.fromtimestamp(r["due"])
        if r["kind"] == "timer":
            left = max(0, int(r["due"] - time.time()))
            return f"timer{' for ' + r['text'] if r['text'] else ''}, {when.say_duration(left)} left"
        return f"{r['text']}, {when.say_when(d, None, r['repeat'])}"

    def t_cancel_reminder(self, text):
        rs = self.reminders()
        timers = [r for r in rs if r["kind"] == "timer"]
        from .match import content
        if not content(text) and re.search(r"\btimer\b", text.lower()) and len(timers) == 1:
            r = timers[0]
        else:
            r, e = self._pick(text, rs, "reminder", lambda r: r["text"] if r["kind"] != "timer" else r["text"] + " " + when.say_duration(int(round(r["due"] - r["created"]))))
            if e: return e
        name = self.rem_say(r)

        def go():
            if not self.s.x("delete from reminders where id=? and text=? and due=?", r["id"], r["text"], r["due"]):
                return err("That one has already gone off or changed, so there was nothing to cancel.")
            self.on_change("reminders")
            return Result(True, f"I've cancelled the {r['kind']}{': ' + r['text'] if r['text'] else ''}.", "Cancelled", "action", r["kind"])
        return self._ask("cancel", f"Cancel this {r['kind']}: {name.removeprefix('timer, ').removeprefix('timer ')}?", go, f"I've left the {r['kind']} in place.")

    # ---- looking things up
    def t_show_list(self, which):
        w = which.lower()
        if "note" in w:
            xs, cat = [n["title"] for n in self.s.notes()], "notes"
        elif "remind" in w or "timer" in w:
            xs, cat = [self.rem_say(r) for r in self.reminders()], "reminders and timers"
        elif "mem" in w or "fact" in w:
            xs, cat = [f["text"] for f in self.facts()], "saved memories"
        else:
            xs, cat = [t["text"] for t in self.todos()], "open to-dos"
        return Result(True, "", f"The user has {len(xs)} {cat}" + (":\n- " + "\n- ".join(xs[:60]) if xs else ". The list is empty.") + (" (These are notes kept by you. The user's files are separate: use find_files or read_file.)" if cat == "notes" else ""), "info", "read")

    def t_calculate(self, expression):
        try:
            v = calc.calculate(expression)
        except calc.CalcError as e:
            return err(f"I couldn't work that out: {e}.")
        return Result(True, f"That's {v}.", f"{expression} = {v}", "action", "calc")

    # ---- files
    def roots(self):
        extra = [Path(c["target"]) for c in self.s.q("select target from connections where kind='folder'")]
        return [r for r in paths.default_roots() + extra if r.exists()]

    def scan(self, limit=40000):
        n = 0
        for root in self.roots():
            for d, dirs, files in os.walk(root, followlinks=False):
                dirs[:] = [x for x in dirs if not x.startswith(".") and x.lower() not in ("node_modules", "library") and not re.search(r"\.(app|bundle|photoslibrary|framework)$", x)]
                for f in files:
                    if f.startswith("."): continue
                    n += 1
                    if n > limit: return
                    yield Path(d) / f

    def _file(self, query):
        """-> (path, None) or (None, error). Prefers exact names, then the newest of equal matches when names are identical."""
        q = query.strip().strip("\"'")
        if "/" in q:
            p = Path(os.path.expanduser(q))
            if not safety.allowed(p, self.roots()) or not p.exists():
                return None, err("I can only use files in your Desktop, Documents, Downloads and the folders you've connected.")
            return p, None
        files = [p for p in self.scan() if safety.allowed(p, self.roots())]
        exact = [p for p in files if p.name.lower() == q.lower()]
        if len(exact) == 1: return exact[0], None
        how, got = find(re.sub(r"\.(\w{1,5})$", r" \1", q), files, lambda p: p.stem + " " + p.suffix[1:])
        if how == "one": return got, None
        if how == "many":
            return None, err(f"I found {len(got)} files that fit: {spoken_list([short(p.name, 40) for p in got[:4]])}. Which one?")
        return None, err(f"I couldn't find a file matching \"{short(q, 40)}\" in your Desktop, Documents, Downloads or connected folders.")

    def t_find_files(self, query):
        from .match import content, same
        q = content(query)
        if not q: return err("Tell me a word from the file's name.")
        hits = []
        for p in self.scan():
            t = content(p.stem + " " + p.suffix[1:])
            n = sum(any(same(w, x) for x in t) for w in q)
            if n and n >= len(q) / 2 and safety.allowed(p, self.roots()): hits.append((n, p.stat().st_mtime, p))
        hits.sort(key=lambda h: (-h[0], -h[1]))
        if not hits: return Result(True, "", f"No files match '{query}' in Desktop, Documents, Downloads or connected folders." + self.elsewhere(query, "file"), "info", "read")
        return Result(True, "", f"{len(hits)} files match. Names only, not their contents:\n" + "\n".join(f"- {p.name} (in {p.parent.name}, changed {day(m)})" for _, m, p in hits[:10]), "info", "read", True)

    def t_read_file(self, name):
        p, e = self._file(name)
        if e: return e
        if safety.secret_name(p):
            return err(f"\"{p.name}\" looks like it holds passwords, codes or keys, so I won't read it. I can open it on screen for you instead.")
        try:
            text = safety.extract(p)
        except ValueError as x:
            return err(f"I can't read \"{p.name}\": {x}.")
        bad = safety.secret_in(text)
        if bad:
            return err(f"\"{p.name}\" seems to contain {bad}, so I won't read it. I can open it on screen for you instead.")
        more = len(text) > 6000
        return Result(True, "", f"File '{p.name}'" + (" (only the first part, the file is longer; tell the user that)" if more else "") + f":\n{text[:6000]}", "info", "read", True)

    def t_open_file(self, name):
        p, e = self._file(name)
        if e: return e
        real = Path(os.path.realpath(p))
        reveal = real.is_dir() or real.suffix.lower() not in safety.OPEN_OK or os.access(real, os.X_OK)
        r = self.run_cmd(["/usr/bin/open"] + (["-R"] if reveal else []) + [str(real)])
        if r.returncode: return err(f"I couldn't open \"{p.name}\".")
        return Result(True, f"I'm showing you \"{p.name}\" in Finder." if reveal else f"I've opened \"{p.name}\".", "Opened", "action", "open")

    # ---- apps and connections
    def apps(self):
        if time.time() - self._apps[0] > 300:
            out = {}
            for d in ("/System/Applications", "/System/Applications/Utilities", "/Applications", "/Applications/Utilities", str(Path.home() / "Applications")):
                try:
                    for f in os.listdir(d):
                        if f.endswith(".app"): out[f[:-4]] = os.path.join(d, f)
                except OSError: pass
            if os.path.isdir("/System/Library/CoreServices/Finder.app"): out["Finder"] = "/System/Library/CoreServices/Finder.app"
            self._apps = (time.time(), out)
        return self._apps[1]

    def t_open_app(self, name):
        name = re.sub(r"\b(the|app|application)\b", " ", name, flags=re.I).strip()
        app, e = self._pick(name, self.apps(), "app", lambda a: a)
        if e:
            how, c = find(name, self.s.q("select * from connections"), lambda c: c["name"])
            return self.t_use_connection(c["name"]) if how == "one" else e
        r = self.run_cmd(["/usr/bin/open", "-a", self.apps()[app]])
        return Result(True, f"I've opened {app}.", "Opened", "action", "open") if r.returncode == 0 else err(f"I couldn't open {app}.")

    def t_use_connection(self, name):
        c, e = self._pick(name, self.s.q("select * from connections"), "connection", lambda c: c["name"])
        if e: return e
        if c["kind"] in ("app", "folder"):
            if not os.path.isdir(c["target"]): return err(f"\"{c['name']}\" isn't where it used to be.")
            r = self.run_cmd(["/usr/bin/open", c["target"]])
            return Result(True, f"I've opened {c['name']}.", "Opened", "action", "open") if r.returncode == 0 else err(f"I couldn't open {c['name']}.")
        if c["kind"] == "shortcut":
            argv, stamp = ["/usr/bin/shortcuts", "run", c["target"]], lambda: None
            q = f"Run the shortcut \"{c['target']}\"?"
        else:
            p = Path(c["target"])
            if not p.is_file(): return err(f"The script for \"{c['name']}\" isn't where it used to be.")
            argv, stamp = script_argv(p), lambda: hashlib.sha256(p.read_bytes()).hexdigest()
            q = f"Run the script \"{c['name']}\", which is the file {p.name}?"
        before = stamp()

        def go():
            if stamp() != before: return err("The script has changed since I asked, so I didn't run it.")
            r = self.run_cmd(argv, timeout=120)
            if r.returncode: return err(f"\"{c['name']}\" ran but stopped with an error, code {r.returncode}.")
            out = r.stdout.strip()
            tail = "" if not out or safety.secret_in(out) else f" It said: {short(out.splitlines()[-1], 160)}"
            return Result(True, f"\"{c['name']}\" has finished.{tail}", "Finished", "action", "script")
        return self._ask("run", q, go, f"I haven't run \"{c['name']}\".")

    # ---- clipboard, volume, health
    def t_read_clipboard(self):
        t = self.run_cmd(["/usr/bin/pbpaste"]).stdout
        if not t.strip(): return Result(True, "", "The clipboard has no text on it.", "info", "read")
        bad = safety.secret_in(t) or ("a password" if re.fullmatch(r"(?=.*\d)(?=.*[a-z])(?=.*[^\w\s]|.*[A-Z])\S{8,64}", t.strip()) and not re.match(r"https?://", t.strip()) else None)
        if bad: return err(f"What you've copied looks like {bad}, so I won't read it.")
        return Result(True, "", f"Clipboard text:\n{t[:6000]}", "info", "read", True)

    def t_copy_to_clipboard(self, text):
        r = subprocess.run(["/usr/bin/pbcopy"], input=text, text=True, timeout=5) if self.run_cmd is run_cmd else self.run_cmd(["/usr/bin/pbcopy", text])
        return Result(True, "I've copied that to your clipboard.", "Copied", "action", "clipboard") if r.returncode == 0 else err("I couldn't copy that.")

    def t_set_volume(self, level):
        l = level.lower().strip()
        osa = lambda script: self.run_cmd(["/usr/bin/osascript", "-e", script])
        if l in ("mute", "unmute", "off", "on"):
            on = l in ("mute", "off")
            r = osa(f"set volume output muted {'true' if on else 'false'}")
            return Result(True, "Sound muted." if on else "Sound is back on.", "Done", "action", "volume") if r.returncode == 0 else err("I couldn't change the volume.")
        m = re.search(r"\d+", l)
        if m: v = int(m[0])
        else:
            cur = osa("output volume of (get volume settings)").stdout.strip()
            if not cur.isdigit(): return err("This speaker's volume can't be changed from here.")
            if not re.search(r"up|down|loud|quiet|high|low|soft|max|full|half", l): return err("Tell me a volume from 0 to 100.")
            v = 100 if re.search("max|full", l) else 50 if "half" in l else int(cur) + (12 if re.search("up|loud|high", l) else -12)
        v = max(0, min(100, v))
        osa(f"set volume output volume {v}")
        got = osa("output volume of (get volume settings)").stdout.strip()
        if not got.isdigit() or abs(int(got) - v) > 6: return err("This speaker's volume can't be changed from here.")
        return Result(True, f"Volume is at {v} percent.", "Done", "action", "volume")

    def t_computer_status(self):
        import psutil
        m, d = psutil.virtual_memory(), psutil.disk_usage("/System/Volumes/Data" if os.path.isdir("/System/Volumes/Data") else "/")
        try: b = psutil.sensors_battery()
        except Exception: b = None                       # some USB devices confuse this check
        up = when.say_duration(int(time.time() - psutil.boot_time()))
        return Result(True, "", f"Memory: {m.percent:.0f}% in use of {m.total/2**30:.0f} GB, {m.available/2**30:.1f} GB available. Disk: {d.free/1e9:.0f} GB free of {d.total/1e9:.0f} GB. "
                      f"Processor: {psutil.cpu_percent(0.3):.0f}% busy. On for {up}. " + (f"Battery {b.percent:.0f}%." if b else "No battery, it is plugged in."), "info", "read")

    # ---- memory
    def facts(self):
        return self.s.q("select * from facts order by id")

    def t_remember(self, fact):
        fact = short(fact, 300)
        for a, b in ((r"^(the )?user'?s\b", "My"), (r"^(the )?user is\b", "I am"), (r"^(the )?user has\b", "I have"), (r"^(the )?user (\w+?)s\b", r"I \2")):
            fact = re.sub(a, b, fact, flags=re.I)
        if safety.secret_in(fact): return err("That sounds like a password or code, so I'd rather not store it.")
        if any(f["text"].lower() == fact.lower() for f in self.facts()): return Result(True, "I already have that one.", "Already saved", "action", "memory")
        self.s.x("insert into facts(text,created) values(?,?)", fact, time.time())
        self.on_change("facts")
        return Result(True, f"I'll remember: {fact.rstrip('.')}.", "Saved", "action", "memory")

    def t_forget(self, fact):
        f, e = self._pick(fact, self.facts(), "memory", lambda f: f["text"])
        if e: return e

        def go():
            if not self.s.x("delete from facts where id=? and text=?", f["id"], f["text"]): return err("That was already gone.")
            self.on_change("facts")
            return Result(True, f"I've forgotten: {f['text'].rstrip('.')}.", "Forgotten", "action", "memory")
        return self._ask("forget", f"Forget this: \"{f['text'].rstrip('.')}\"?", go, "I've kept that memory.")

    def t_search_past_chats(self, query):
        hits = self.s.chat_search(query, self.chat_id)
        if not hits: return Result(True, "", "Nothing in past chats matches." + self.elsewhere(query), "info", "read")
        return Result(True, "", "From past chats:\n" + "\n".join(f"- {day(m['ts'])}, {'user' if m['role']=='user' else 'you'} said: {short(m['text'], 240)}" for m in hits), "info", "read", True)

    def t_switch_personality(self, name):
        ps = personas.all_personas(self.s)
        p, e = self._pick(name, list(ps.values()), "personality", lambda p: p["name"])
        if e: return err(f"I don't have that personality. There's {spoken_list([p['name'] for p in ps.values()])}.")
        self.s.set("persona", p["id"])
        self.on_change("persona")
        return Result(True, f"{p['name']} here.", "Switched", "action", "persona")


def script_argv(p):
    ext = p.suffix.lower()
    if ext in (".sh", ".command", ".zsh"): return ["/bin/zsh", str(p)]
    if ext == ".py": return ["/usr/bin/python3", str(p)]
    if ext in (".applescript", ".scpt"): return ["/usr/bin/osascript", str(p)]
    return [str(p)]
