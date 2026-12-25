"""Local-only ffprobe/ffmpeg primitives for the drama skill. Python 3.10+."""
from pathlib import Path
from fractions import Fraction
import hashlib
import json
import os
import shutil
import subprocess
import sys


def binary(tool):
    suffix = ".exe" if os.name == "nt" else ""
    override = os.environ.get(tool.upper()+"_EXE")
    options = [override] if override else [shutil.which(tool+suffix), shutil.which(tool)]
    for opt in options:
        if not opt:
            continue
        p = Path(opt)
        if p.suffix.lower() in (".cmd", ".bat"):
            # Avoid the shell even when the Windows kit exposes only .cmd wrappers.
            for family in ("hyperframes-ffmpeg", "ffmpeg"):
                base = p.parent.parent/"runtime"/family
                builds = sorted(base.glob("*/bin/"+tool+".exe"), reverse=True)
                if builds:
                    return str(builds[0])
            continue
        if p.is_file():
            return str(p.resolve())
    raise ValueError(f"请用 {tool.upper()}_EXE 指向可执行文件，或将 {tool} 放进 PATH。")


def file(value):
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ValueError("缺少本地文件")
    p = Path(value).expanduser().resolve(strict=True)
    if not p.is_file():
        raise ValueError(f"{p.name} 不是本地文件")
    return p


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def run(tool, *args):
    result = subprocess.run([binary(tool), *map(str, args)], stdin=subprocess.DEVNULL,
                            capture_output=True, check=False)
    log = result.stderr.decode("utf-8", errors="replace")
    if result.returncode:
        raise ValueError(f"{tool} 失败。{log[-480:]}")
    return result.stdout, log


def probe(path, *args):
    raw, _ = run("ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                 *args, "-of", "json", file(path))
    return json.loads(raw)


def streams(path):
    return probe(path, "-show_streams", "-show_format")["streams"]


def main_stream(items, kind):
    tracks = [s for s in items if s["codec_type"] == kind
              and not s.get("disposition", {}).get("attached_pic")]
    if not tracks:
        return None
    return max(tracks, key=lambda s: s.get("disposition", {}).get("default", 0))


def ratio(value):
    r = Fraction(str(value).replace(":", "/"))
    if r <= 0:
        raise ValueError("比例或帧率须为正数")
    return r


def report(data, output=None):
    content = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    if output:
        with Path(output).open("x", encoding="utf-8") as out:
            out.write(content+"\n")
    print(content)


def cli(fn):
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        return fn() or 0
    except (ValueError, OSError, TypeError, KeyError, IndexError, AttributeError,
            ZeroDivisionError, ArithmeticError) as err:
        print("未完成检查。"+str(err), file=sys.stderr)
        return 2
