"""Notes as ordinary .md files; everything else in one small local database."""
import json
import os
import re
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path

from . import paths

DEFAULTS = {"model": None, "persona": "jarvis", "theme": "dark", "mic": None, "speaker": None, "muted": False, "wake": True,
            "wake_sensitivity": 0.5, "speed": 1.0, "speak_typed": True}


class Store:
    def __init__(self):
        paths.ensure()
        self.lock = threading.RLock()
        self.db = sqlite3.connect(paths.DATA / "jarvis.db", check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        pragma journal_mode=wal; pragma secure_delete=on;
        create table if not exists settings(k text primary key, v text);
        create table if not exists todos(id integer primary key, text text, done integer default 0, created real);
        create table if not exists reminders(id integer primary key, text text, due real, repeat text, kind text default 'reminder', created real);
        create table if not exists facts(id integer primary key, text text, created real);
        create table if not exists chats(id integer primary key, title text, started real, updated real);
        create table if not exists messages(id integer primary key, chat integer, role text, text text, persona text, ts real);
        create table if not exists connections(id integer primary key, name text, kind text, target text);
        create table if not exists personas(id text primary key, spec text);
        """)
        os.chmod(paths.DATA / "jarvis.db", 0o600)

    def q(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, a).fetchall()]

    def x(self, sql, *a):
        with self.lock:
            c = self.db.execute(sql, a)
            return c.lastrowid if sql.lstrip().lower().startswith("insert") else c.rowcount

    # settings
    def get(self, k):
        r = self.q("select v from settings where k=?", k)
        return json.loads(r[0]["v"]) if r else DEFAULTS.get(k)

    def set(self, k, v):
        self.x("insert or replace into settings values(?,?)", k, json.dumps(v))

    def settings(self):
        return {k: self.get(k) for k in DEFAULTS}

    # notes
    @staticmethod
    def safe_title(t):
        t = re.sub(r"[/\\:\0\n\r\t*?\"<>|]+", " ", t or "").strip(" .")
        return re.sub(r"\s+", " ", t)[:80] or "Untitled"

    def notes(self):
        out = []
        for p in paths.NOTES.glob("*.md"):
            if p.name.startswith(".") or p.is_symlink() or not p.is_file():
                continue
            out.append({"title": p.stem, "path": str(p), "updated": p.stat().st_mtime})
        return sorted(out, key=lambda n: -n["updated"])

    def note_path(self, title):
        p = paths.NOTES / f"{self.safe_title(title)}.md"
        assert p.parent == paths.NOTES
        return p

    def note_new(self, title, text):
        base = self.safe_title(title)
        for i in range(1, 200):
            p = self.note_path(base if i == 1 else f"{base} {i}")
            try:
                with open(p, "x", encoding="utf8") as f:       # never overwrites
                    f.write(text.strip() + "\n")
                return p.stem
            except FileExistsError:
                continue
        raise OSError("too many notes with that name")

    def note_read(self, title):
        p = self.note_path(title)
        if p.is_symlink():
            raise OSError("not an ordinary note")
        return p.read_text("utf8", "replace")

    def note_append(self, title, text):
        p = self.note_path(title)
        if not p.is_file() or p.is_symlink():
            raise FileNotFoundError(title)
        old = p.read_text("utf8", "replace").rstrip()
        with open(p, "a", encoding="utf8") as f:
            f.write(("" if not old or p.read_bytes().endswith(b"\n") else "\n") + text.strip() + "\n")

    def note_write(self, title, text):
        self.note_path(title).write_text(text, "utf8")

    def note_delete(self, title):
        p = self.note_path(title)
        if not p.is_file():
            raise FileNotFoundError(title)
        p.unlink()

    # chats
    def chat_new(self, title="New chat"):
        t = time.time()
        return self.x("insert into chats(title,started,updated) values(?,?,?)", title, t, t)

    def chat_add(self, chat, role, text, persona=None):
        self.x("insert into messages(chat,role,text,persona,ts) values(?,?,?,?,?)", chat, role, text, persona, time.time())
        self.x("update chats set updated=? where id=?", time.time(), chat)
        if role == "user":
            self.x("update chats set title=? where id=? and title='New chat'", text[:60], chat)

    def chat_delete(self, chat):
        self.x("delete from messages where chat=?", chat)
        self.x("delete from chats where id=?", chat)

    def chats(self, search=""):
        if not search.strip():
            return self.q("select * from chats where exists(select 1 from messages where chat=chats.id) order by updated desc limit 300")
        like = "%" + re.sub(r"([%_\\])", r"\\\1", search.strip()) + "%"
        return self.q("select distinct chats.* from chats join messages on messages.chat=chats.id where messages.text like ? escape '\\' or chats.title like ? escape '\\' order by chats.updated desc limit 200", like, like)

    def chat_search(self, words, exclude, limit=8):
        """Past messages that share the most real words with the question."""
        from .match import content, same
        q = content(words)
        if not q:
            return []
        scored = []
        for m in self.q("select messages.*, chats.title from messages join chats on chats.id=messages.chat where chat<>? order by messages.id desc limit 4000", exclude or -1):
            t = content(m["text"])
            hit = sum(any(same(w, x) for x in t) for w in set(q))
            if hit:
                scored.append((hit, m["ts"], m))
        scored.sort(key=lambda s: (-s[0], -s[1]))
        return [s[2] for s in scored[:limit]]

    def prune(self):
        self.x("delete from chats where not exists(select 1 from messages where chat=chats.id)")


def day(ts):
    d = datetime.fromtimestamp(ts)
    return f"{d.day} {d:%B}"
