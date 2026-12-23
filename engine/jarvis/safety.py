"""Which files Jarvis may read, and what looks like a secret."""
import math
import os
import re
import zipfile
from pathlib import Path

HIDE_DIRS = {"library", "node_modules", "system", "private", "etc", "usr", "bin", "sbin", "var", "cores", "opt"}
SECRET_NAME = re.compile(
    r"pass[\s_-]?(word|wd|code|phrase|key)s?|passwd|\bpwd?s?\b|secret|credential|recovery|backup[\s_-]?codes?|seed[\s_-]?(phrase|words?)|mnemonic|"
    r"private[\s_-]?key|api[\s_-]?keys?|access[\s_-]?(key|token)|\btokens?\b|\b2fa\b|\bmfa\b|\botp\b|authenticator|keychain|keystore|\bwallet\b|"
    r"\blogins?\b|\bpin(s|codes?)?\b|id_(rsa|dsa|ecdsa|ed25519)|known_hosts|\bkeys?\b(?=[^/]*\.(txt|json|csv|md|rtf|docx?|pem)$)|bitlocker|filevault", re.I)
SECRET_EXT = {".pem", ".key", ".p12", ".pfx", ".ppk", ".jks", ".keystore", ".kdbx", ".kdb", ".1pux", ".agilekeychain", ".opvault", ".gpg", ".asc",
              ".env", ".ovpn", ".keychain", ".keychain-db", ".wallet", ".mobileconfig", ".cer", ".crt", ".der"}
TEXT_EXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".log", ".rtf", ".html", ".htm", ".xml", ".yaml", ".yml", ".ini", ".tex",
            ".py", ".js", ".ts", ".css", ".swift", ".c", ".h", ".cpp", ".java", ".rb", ".go", ".rs", ".sql", ".srt", ".ics", ".vcf", ".sh"}
OPEN_OK = TEXT_EXT - {".sh", ".html", ".htm", ".py", ".js", ".ts", ".rb"} | {
    ".pdf", ".docx", ".doc", ".pages", ".xlsx", ".xls", ".numbers", ".pptx", ".ppt", ".key", ".png", ".jpg", ".jpeg", ".heic", ".gif", ".tiff",
    ".webp", ".mp3", ".m4a", ".wav", ".aac", ".flac", ".mp4", ".mov", ".m4v", ".epub"}

CONTENT_RULES = [
    ("a private key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY|PuTTY-User-Key-File|BEGIN OPENSSH")),
    ("a password", re.compile(r"(?im)\b(pass\s?(word|code|phrase|wd)|pwd|passwort|contraseña|mot de passe)\b[^\n:=]{0,25}(?::|=|\bis\b|->|→)\s*\S{3,}")),
    ("a password", re.compile(r"(?im)^\s*[\"']?(pw|pin|pin code|login|secret)[\"']?\s*[:=]\s*\S{3,}")),
    ("a password", re.compile(r"(?im)^.*\b(user\s?name|login|e-?mail|url)\b.*[,;\t].*\bpass(word|wd)?\b")),
    ("an access key", re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|xox[abposr]-[\w-]{10,}|AIza[\w-]{30,}|hf_[A-Za-z0-9]{20,}|eyJ[\w-]{15,}\.eyJ[\w-]{15,})")),
    ("an access key", re.compile(r"(?i)\b(api|secret|access|auth|client|private|encryption)[\s_-]*(key|token|secret)\b[\"']?\s*(:|=|\bis\b)\s*[\"']?\S{8,}")),
    ("recovery codes", re.compile(r"(?i)\b(recovery|backup|one[- ]time|2fa|two[- ]factor)\s+(codes?|keys?|phrase|words)\b")),
    ("a wallet recovery phrase", re.compile(r"(?i)\b(seed|mnemonic|secret recovery)\s+(phrase|words?)\b")),
]
CODEISH = re.compile(r"^\s*(?:\d{1,2}[.):]\s*)?(?=[A-Za-z0-9-]*\d)(?:[A-Za-z0-9]{4,8}(?:[- ][A-Za-z0-9]{4,8}){0,7}|[a-z0-9]{8,32})\s*$")
COMMON = set("the and of to in is it for on with as at be by from this was are but not have has had were they his her she him its our your my me we he or an so if do did no yes up out".split())


def entropy(s):
    return -sum(c / len(s) * math.log2(c / len(s)) for c in (s.count(x) for x in set(s)))


def _phrase(text):
    """12 or more plain lowercase words in a row with none of the little words real sentences have."""
    t = re.sub(r"\b\d{1,2}\s*[.):-]?\s+(?=[a-z]{3,8}\b)", " ", text)
    run = 0
    for tok in re.findall(r"\S+", t):
        w = tok.strip(",")
        if re.fullmatch(r"[a-z]{3,8}", w) and w not in COMMON:
            run += 1
            if run >= 12:
                return True
        else:
            run = 0
    return False


def secret_in(text):
    """-> what it looks like ('a password'), or None. Looks at all of the text, not just the start."""
    for what, rx in CONTENT_RULES:
        if rx.search(text):
            return what
    lines = text.splitlines()
    codes = [l for l in lines if CODEISH.match(l) and not re.fullmatch(r"[\s\d/.:-]+", l) or re.fullmatch(r"\s*(\d{6,10}|\d{4} \d{4}(?: \d{4})*)\s*", l)]
    if len(codes) >= 5 and len(codes) >= 0.4 * max(1, sum(bool(l.strip()) for l in lines)):
        return "recovery codes"
    if _phrase(text):
        return "a wallet recovery phrase"
    for tok in re.findall(r"(?<![\w/.-])[A-Za-z0-9+/_=-]{32,}(?![\w/.-])", text):
        if entropy(tok) > 4.2 and re.search(r"\d", tok) and re.search(r"[a-z]", tok) and re.search(r"[A-Z]", tok):
            return "an access key"
    return None


def secret_name(path):
    p = Path(path)
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", p.name).replace("_", " ")
    return p.suffix.lower() in SECRET_EXT - {".key"} or (p.suffix.lower() == ".key" and _is_key(p)) or bool(SECRET_NAME.search(name) or SECRET_NAME.search(p.name))


def _is_key(p):
    try:                                            # Apple Keynote files also end in .key; those are zip files or folders
        return not (p.is_dir() or zipfile.is_zipfile(p))
    except OSError:
        return True


def allowed(path, roots):
    """Real location (links followed) must be inside a folder the user allows, with nothing hidden or system on the way."""
    try:
        real = Path(os.path.realpath(path))
    except (OSError, ValueError):
        return False
    for r in roots:
        root = Path(os.path.realpath(r))
        if real == root or root in real.parents:
            rel = real.relative_to(root).parts
            home = Path.home().resolve()
            if home in real.parents and any(x.startswith(".") or x.lower() == "library" for x in real.relative_to(home).parts):
                return False
            return not any(x.startswith(".") or x.lower() in {"library", "node_modules"} for x in rel)
    return False


def root_ok(path):
    """May this folder be added as a Connection?"""
    real = Path(os.path.realpath(path))
    home = Path.home().resolve()
    if not real.is_dir() or real == home or real in home.parents:
        return False
    if home in real.parents:
        return not any(x.startswith(".") or x.lower() == "library" for x in real.relative_to(home).parts)
    return len(real.parts) > 2 and real.parts[1] == "Volumes" and not any(x.startswith(".") for x in real.parts)


def extract(path, limit=400_000):
    """Plain text of a document. Raises ValueError with a plain-English reason."""
    p, ext = Path(path), Path(path).suffix.lower()
    if p.stat().st_size > 40_000_000:
        raise ValueError("that file is too large for me to read")
    if ext == ".pdf":
        import pypdf
        out, n = [], 0
        try:
            for page in pypdf.PdfReader(str(p)).pages:
                s = page.extract_text() or ""
                out.append(s); n += len(s)
                if n > limit: break
        except Exception:
            raise ValueError("I couldn't read that PDF")
        text = "\n".join(out)
        if not text.strip():
            raise ValueError("that PDF has no readable text, it may be a scan")
        return text
    if ext == ".docx":
        try:
            with zipfile.ZipFile(p) as z:
                x = z.read("word/document.xml").decode("utf8", "replace")
        except Exception:
            raise ValueError("I couldn't read that Word document")
        x = re.sub(r"</w:p>|<w:br/>", "\n", x)
        return re.sub(r"<[^>]+>", "", x).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')[:limit]
    if ext in TEXT_EXT:
        s = p.read_bytes()[: limit * 2].decode("utf8", "replace")
        if ext == ".rtf":
            s = re.sub(r"\\'[0-9a-f]{2}|\\[a-z]+-?\d* ?|[{}]", "", s)
        if ext in (".html", ".htm"):
            s = re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", s)
        return s[:limit]
    raise ValueError("I can't read that kind of file")
