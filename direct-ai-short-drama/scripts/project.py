"""Shared project paths, non-destructive output, content hashes."""
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone
import os, re, json, sys, uuid
from local_media import sha, file
from slate import insist, safeid, fingerprint

HERE=Path(__file__).resolve().parent
HOME=HERE.parent
SETUP=Path(os.environ.get("DRAMA_RUNTIME") or Path.home()/".local"/"share"/"direct-ai-short-drama"/"runtime").expanduser()
def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
def read(p):
    return Path(p).read_text(encoding="utf-8-sig")
def load(p):
    return json.loads(read(p))
def save(p,x,replace=False):
    p=Path(p)
    text=x if isinstance(x,str) else json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    p.parent.mkdir(parents=True,exist_ok=True)
    if replace:
        temp=p.with_name("."+p.name+uuid.uuid4().hex+".tmp")
        save(temp,text)
        os.replace(temp,p)
    else:
        with p.open("x",encoding="utf-8",newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
    return p
def local(root,name):
    p=(root/name).resolve()
    insist(p.is_relative_to(root.resolve()),"文件不在项目内，先导入授权素材")
    return p
def media(root,name):
    return file(local(root,name))
def rev(root,area,name):
    folder=local(root,area+"/"+safeid(name))
    folder.mkdir(parents=True,exist_ok=False)
    return folder
def state(root):
    return load(root/"project.json")
def library_dirs(base):
    tag=sys.implementation.cache_tag
    return [base/("packages-"+tag),base/("asr-"+tag),base]

def runtime():
    extra=[str(p) for p in library_dirs(SETUP) if p.is_dir() and str(p) not in sys.path]
    sys.path[:0]=extra

def codex_skills():
    return Path(os.environ.get("CODEX_HOME") or Path.home()/".codex").expanduser()/"skills"

def compiler_dir(parent=None):
    if os.environ.get("DRAMA_COMPILER"):
        return Path(os.environ["DRAMA_COMPILER"]).expanduser()
    roots=[parent or HOME.parent,codex_skills(),Path.home()/".agents"/"skills"]
    choices=[d/"grok-video-prompt-compiler" for d in roots]
    return next((p for p in choices if (p/"scripts/compile_prompt.py").is_file()),choices[0])
@contextmanager
def lock(root):
    p=root/"private"/"project.lock"
    try:
        save(p,dict(pid=os.getpid(),at=now()))
    except FileExistsError:
        raise ValueError("项目存在执行锁，先核实进程和已受理订单")
    try:
        yield
    finally:
        p.unlink()
def init(root,title,ratio):
    from local_media import ratio as aspect
    insist(aspect(ratio)>0 and title.strip(),"需要片名与画幅")
    root.mkdir(parents=True,exist_ok=False)
    for n in ["inputs","analysis","boards","stills","takes","edits","delivery","private","receipts"]:
        (root/n).mkdir()
    save(root/"project.json",dict(title=title,ratio=ratio,created=now(),schema=2,localId=uuid.uuid4().hex))
    save(root/"plan.json",dict(title=title,ratio=ratio,cast={},shots=[],orders=[],balance="unknown"))
    save(root/".gitignore","private/\ninputs/\ntakes/\n.env*\n")
    return {"root":str(root),"next":"source 或导入已有分析，按原片证据编写 plan.json"}
def duration(d):
    return round(float(d),6)
def text1(s):
    t=" ".join(str(s or "").split())
    insist(t and not re.search(r'(?i)(sk-[a-z\d_-]{16,}|Bearer\s+\S+|https?://\S+\?)',t),"文本为空或含凭据/签名链接")
    return t
