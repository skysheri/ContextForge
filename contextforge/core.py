from __future__ import annotations
import hashlib, json, re, subprocess
from pathlib import Path, PurePosixPath

ALLOWED={".py",".js",".ts",".jsx",".tsx",".json",".md",".txt",".toml",".yaml",".yml",".css",".html",".go",".rs",".java",".sql",".sh",".c",".h",".cpp",".cs",".rb"}
EXCLUDED={".git",".venv","venv","node_modules","dist","build","__pycache__",".idea",".vscode","coverage",".pytest_cache"}
SECRET_NAMES=re.compile(r"(^|[._-])(secret|secrets|credential|credentials|password|passwd|private|token|tokens|id_rsa|id_ed25519)([._-]|$)",re.I)
PATTERNS=[
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|sk-[a-z0-9_-]{20,}|AKIA[A-Z0-9]{16})\b"),
    re.compile(r"""(?i)\b(?:api[_-]?key|access[_-]?token|password|secret|client[_-]?secret)\s*["']?\s*[:=]\s*["'][^"'\n]{6,}["']"""),
    re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"),
    re.compile(r"(?i)\b(?:https?://[^\s/:]+:[^\s/@]+@|Bearer\s+[\w.-]{16,})"),
]
WORD=re.compile(r"[a-zA-Z0-9_]+")
MAX_FILE=128*1024

def excluded(path):
    p=PurePosixPath(path)
    return not p.parts or p.is_absolute() or any(x in EXCLUDED or x==".." or x.startswith(".") or SECRET_NAMES.search(x) for x in p.parts) or p.suffix.lower() not in ALLOWED

def git(root,*args):
    return subprocess.run(["git","-C",str(root),*args],capture_output=True,check=True,timeout=60).stdout

def changed_files(root,base):
    commit=git(root,"rev-parse","--verify","--end-of-options",base+"^{commit}").decode().strip()
    return set(x.decode("utf-8","surrogateescape") for x in git(root,"diff","--name-only","-z",commit,"--").split(b"\0") if x) | set(x.decode("utf-8","surrogateescape") for x in git(root,"ls-files","--others","--exclude-standard","-z").split(b"\0") if x)

def candidates(root):
    try:
        if git(root,"rev-parse","--show-toplevel").decode().strip() == str(root):
            return sorted(set(p.decode("utf-8","surrogateescape") for p in git(root,"ls-files","-z","--cached","--others","--exclude-standard").split(b"\0") if p))
    except (OSError,subprocess.SubprocessError): pass
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())

def review(root, task, budget=20000, base=None, includes=()):
    root=Path(root).resolve()
    if not root.is_dir() or not task.strip() or budget < 256: raise ValueError("Directory, nonempty task and budget >=256 required")
    terms=set(WORD.findall(task.lower()))-{"the","a","to","and","of","in","for","is","with","on"}
    changed=changed_files(root,base) if base else set()
    paths=candidates(root)
    ranked=[]; omitted=[]
    for path in paths:
        if excluded(path): omitted.append({"path":path,"reason":"excluded"}); continue
        p=root/path
        if p.is_symlink() or not p.resolve().is_relative_to(root) or not p.is_file():
            omitted.append({"path":path,"reason":"unsafe-or-missing"}); continue
        try:
            if p.stat().st_size>MAX_FILE: raise ValueError
            data=p.read_bytes()
            if b"\0" in data or len(data)>MAX_FILE: raise ValueError
            src=data.decode("utf-8")
        except (OSError,UnicodeError,ValueError): omitted.append({"path":path,"reason":"unreadable-or-large"}); continue
        if any(rule.search(src) for rule in PATTERNS):
            omitted.append({"path":path,"reason":"potential-sensitive-content"}); continue
        name_words=set(WORD.findall(path.lower()))
        source_words=set(WORD.findall(src.lower()))
        score=5*len(terms&name_words)+len(terms&source_words)+ (10 if path in changed else 0)+(2 if PurePosixPath(path).name.lower()=="readme.md" else 0)+(100 if path in includes else 0)
        why=[]
        if terms&name_words: why.append("path match")
        if terms&source_words: why.append("content match")
        if path in changed: why.append("changed since base")
        if path in includes: why.append("explicit include")
        if not why: why=["background context"]
        ranked.append((score,path,src,hashlib.sha256(data).hexdigest(),why))
    # Exact serialized UTF-8 size bound, not a tokenizer-specific promise.
    pack={"schema":1,"files":[]}
    selected=[]
    for score,path,src,digest,why in sorted(ranked,key=lambda x:(-x[0],x[1])):
        if score==0: omitted.append({"path":path,"reason":"low-relevance"}); continue
        entry={"path":path,"content":src}
        trial={"schema":1,"files":pack["files"]+[entry]}
        size=len(serialize(trial))
        if size>budget: omitted.append({"path":path,"reason":"budget"}); continue
        pack=trial
        selected.append({"path":path,"sha256":digest,"score":score,"reason":", ".join(why),"bytes":len(src.encode("utf-8"))})
    return {"schema":1,"budget_bytes":budget,"pack_bytes":len(serialize(pack)),"selected":selected,"omitted":sorted(omitted,key=lambda x:x["path"]),"missing_changed":sorted(changed-set(paths))},pack

def serialize(pack):
    return (json.dumps(pack,ensure_ascii=True,separators=(",",":"))+"\n").encode("utf-8")

def export_reviewed(root,plan,output):
    root=Path(root).resolve()
    files=[]
    if plan.get("schema")!=1 or not isinstance(plan.get("budget_bytes"),int) or plan["budget_bytes"]<256: raise ValueError("Bad review plan")
    for item in plan["selected"]:
        path=item["path"]; p=root/path
        if excluded(path) or p.is_symlink() or not p.resolve().is_relative_to(root) or not p.is_file() or p.stat().st_size>MAX_FILE: raise ValueError("Selected path no longer safe")
        data=p.read_bytes()
        if len(data)>MAX_FILE or b"\0" in data or hashlib.sha256(data).hexdigest()!=item["sha256"]: raise ValueError("File changed; regenerate review")
        src=data.decode("utf-8")
        if any(rule.search(src) for rule in PATTERNS): raise ValueError("Possible secret; export refused")
        files.append({"path":path,"content":src})
    payload=serialize({"schema":1,"files":files})
    if len(payload)>plan["budget_bytes"]: raise ValueError("Budget exceeded")
    # Never overwrite an existing file.
    with Path(output).open("xb") as handle: handle.write(payload)
    return len(payload)
