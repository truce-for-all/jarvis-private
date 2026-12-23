"""Add, list, choose or remove language models. Any GGUF chat model on Hugging Face that supports tool calls can be tried.

  models.py add REPO FILE --id my-model --label "My Model 4B" [--draft FILE --spec draft-mtp|draft-dflash] [--yes]
  models.py list | default ID | remove ID
"""
import argparse
import json
import re
import sys
import urllib.parse
import urllib.request

from fetch import assets, fetch

ID, REPO, FILE = re.compile(r"[a-z0-9][a-z0-9.\-]{0,60}"), re.compile(r"[\w.\-]+/[\w.\-]+"), re.compile(r"(?:[\w.\-]+/)*[\w.\-]+\.gguf")


def catalogue(): return assets() / "models/models.json"


def read():
    try: return json.loads(catalogue().read_text())
    except FileNotFoundError: return {"default": None, "models": {}}


def write(c):
    f = catalogue(); f.parent.mkdir(parents=True, exist_ok=True); t = f.with_suffix(".tmp"); t.write_text(json.dumps(c, indent=1)); t.replace(f)


def add(a):
    if not ID.fullmatch(a.id): sys.exit("--id may only use small letters, numbers, dots and dashes")
    if not REPO.fullmatch(a.repo) or not all(FILE.fullmatch(f) and ".." not in f for f in [a.file] + ([a.draft] if a.draft else [])): sys.exit("That is not a valid repository or .gguf file name")
    if bool(a.draft) != bool(a.spec): sys.exit("--draft and --spec go together")
    m = json.load(urllib.request.urlopen(f"https://huggingface.co/api/models/{a.repo}?blobs=true", timeout=30))
    have = {s["rfilename"]: s for s in m["siblings"]}; card = m.get("cardData") or {}; get = []
    for name, dest in [(a.file, f"{a.id}.gguf")] + ([(a.draft, f"{a.id}-draft.gguf")] if a.draft else []):
        s = have.get(name) or sys.exit(f"{name} is not in {a.repo}"); sha = (s.get("lfs") or {}).get("sha256") or sys.exit(f"{name} has no published fingerprint, so it can't be checked")
        get.append((f"https://huggingface.co/{a.repo}/resolve/{m['sha']}/{urllib.parse.quote(name)}", assets() / "models" / dest, s["size"], sha))
    lic = card.get("license_name") or card.get("license") or "not stated: check the publisher's page"
    print(f"{a.label}\n  from     {a.repo}\n  size     {sum(g[2] for g in get) / 1e9:.2f} GB\n  licence  {lic}")
    if not a.yes and input("Download it? [y/N] ").strip().lower() not in ("y", "yes"): sys.exit("Nothing downloaded.")
    for g in get: print(" ", g[1].name, fetch(*g), flush=True)
    c = read(); e = dict(label=a.label, file=f"{a.id}.gguf", note=lic, source=a.repo, revision=m["sha"], sha256=get[0][3])
    if a.draft: e.update(draft=f"{a.id}-draft.gguf", spec=a.spec)
    c["models"][a.id] = e; c["default"] = c.get("default") or a.id; write(c); print("Added.", "It is the default." if c["default"] == a.id else "")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(dest="do", required=True)
    x = s.add_parser("add"); x.add_argument("repo"); x.add_argument("file"); x.add_argument("--id", required=True); x.add_argument("--label", required=True)
    x.add_argument("--draft"); x.add_argument("--spec", choices=["draft-mtp", "draft-dflash"]); x.add_argument("--yes", action="store_true")
    s.add_parser("list"); s.add_parser("default").add_argument("id"); s.add_parser("remove").add_argument("id")
    a = p.parse_args(); c = read()
    if a.do == "add": return add(a)
    if a.do == "list":
        for k, v in c["models"].items(): print(("* " if k == c["default"] else "  ") + f"{k}: {v['label']} ({v['note']}) from {v.get('source')}")
        if not c["models"]: print("No models yet.")
        return
    if a.id not in c["models"]: sys.exit("There is no model called " + a.id)
    if a.do == "default": c["default"] = a.id
    else:
        e = c["models"].pop(a.id)
        for f in (e["file"], e.get("draft")):
            if f and re.fullmatch(r"[a-z0-9.\-]+\.gguf", f): (assets() / "models" / f).unlink(missing_ok=True)
        if c["default"] == a.id: c["default"] = next(iter(c["models"]), None)
    write(c); print("Done.")


if __name__ == "__main__": main()
