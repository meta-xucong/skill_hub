"""Local synthetic media checks. No user clips, package installers or provider calls."""
import array
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from local_media import binary, main_stream
from project import HOME, SETUP, insist, library_dirs, load, save

ASSETS = HOME / "assets"
W, H, FRAMES = 640, 360, 12


def execute(*cmd, cwd=None, timeout=30):
    # In particular, never give the renderer, browser or codecs API credentials.
    allow = {"PATH", "WINDIR", "SYSTEMROOT", "SYSTEMDRIVE", "PATHEXT", "COMSPEC",
             "TEMP", "TMP", "TMPDIR", "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA",
             "PROGRAMFILES", "PROGRAMFILES(X86)", "LANG", "LC_ALL", "LD_LIBRARY_PATH",
             "FONTCONFIG_PATH", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"}
    env = {k:v for k,v in os.environ.items() if k.upper() in allow}
    env.update(PYTHONUTF8="1", CI="true", NO_UPDATE_NOTIFIER="1")
    result = subprocess.run([str(x) for x in cmd], cwd=cwd, timeout=timeout, env=env,
                            stdin=subprocess.DEVNULL, capture_output=True)
    # Stderr may contain personal paths, project data or machine configuration.
    insist(result.returncode == 0, "工具执行失败")
    return result.stdout


def version(tool):
    return execute(binary(tool), "-version").splitlines()[0].split()[2].decode("ascii")


def synthetic(folder):
    out = folder / "sample.mp4"
    execute(binary("ffmpeg"), "-v", "error", "-nostdin", "-f", "lavfi", "-i",
            f"color=c=0x245887:s={W}x{H}:r=24:d=0.5", "-f", "lavfi", "-i",
            "sine=frequency=440:sample_rate=48000:duration=0.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000",
            "-n", out, "-map", "1:a", "-ac", "2", "-c:a", "pcm_s16le", "-n", folder / "master.wav")
    return out


def decode(path, captions=False):
    info = json.loads(execute(binary("ffprobe"), "-v", "error", "-count_frames",
                              "-show_streams", "-of", "json", path))["streams"]
    v, a = (main_stream(info, kind) for kind in ("video", "audio"))
    insist(v and a and v["codec_name"] == "h264" and a["codec_name"] == "aac"
           and (v["width"], v["height"], int(v["nb_read_frames"])) == (W, H, FRAMES),
           "声画流或帧数异常")
    command = (binary("ffmpeg"), "-nostdin", "-v", "error", "-xerror", "-i", path)
    pcm = execute(*command, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1")
    insist(7400 <= len(pcm)//2 <= 9300 and max(array.array("h", pcm)) > 200, "音轨缺失或静音")
    raw = execute(*command, "-an", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1")
    size = W*H
    insist(len(raw) == FRAMES*size and all(40 < raw[i*size + W*80 + 50] < 150
           for i in range(FRAMES)), "黑帧或画面解码异常")
    if captions:
        def ink(i):
            start = size*i + W*H*3//4
            return {j for j, pixel in enumerate(raw[start:(i+1)*size]) if pixel > 175}
        first, second, empty = ink(2), ink(6), ink(10)
        insist(min(len(first),len(second)) > 60 and len(first ^ second) > 55 and not empty,
               "中文字形缺失、相同或字幕未按时消失")
    return f"{W}×{H} · {FRAMES} 帧 · H.264 + AAC · 音画已解码"


def codec_check(base):
    with tempfile.TemporaryDirectory(prefix="drama-codec-", dir=base) as d:
        clip = synthetic(Path(d))
        execute(binary("ffmpeg"), "-v", "error", "-nostdin", "-xerror", "-i", clip,
                "-vn", "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-")
        return decode(clip) + " · EBU R128 可用"


def import_paths(base=SETUP):
    return json.dumps([str(p.resolve()) for p in library_dirs(base) if p.is_dir()])


def module_check(pkg):
    execute(sys.executable, "-B", "-c",
            "import sys,importlib,json;sys.path[:0]=json.loads(sys.argv[1]);importlib.import_module(sys.argv[2])",
            import_paths(), pkg, cwd=ASSETS)
    return pkg+" 导入成功"


def speech(kind, model=None):
    # Some native model loaders abort the Python process on malformed input.
    code = """import sys,json
sys.path[:0]=json.loads(sys.argv[1])
import numpy as np
if sys.argv[2] == 'voice':
    import parselmouth
    sound = parselmouth.Sound(np.sin(np.arange(16000)*2*np.pi*220/16000),16000)
    if abs(np.median(sound.to_pitch().selected_array['frequency'])-220)>3:
        raise ValueError()
else:
    import sherpa_onnx
    engine=sherpa_onnx.OfflineRecognizer.from_sense_voice(model=sys.argv[3],
        tokens=sys.argv[4],num_threads=2,use_itn=True)
    s=engine.create_stream()
    s.accept_waveform(16000,np.zeros(16000,dtype=np.float32))
    engine.decode_stream(s)
"""
    args = [sys.executable, "-B", "-P" if sys.version_info >= (3,11) else "-E", "-c", code, import_paths(), kind]
    if kind == "asr":
        folder = model or SETUP/"sensevoice"
        args += [next(folder.glob("*int8*.onnx")), folder/"tokens.txt"]
    execute(*args, cwd=ASSETS, timeout=60)
    return "16 kHz 静音转写已执行" if kind == "asr" else "220 Hz 基频实测通过"


def node():
    value = shutil.which("node")
    insist(value, "缺 Node")
    return Path(value).resolve()


def npm_command():
    npm = node().parent / "node_modules/npm/bin/npm-cli.js"
    if npm.is_file():
        return node(), npm
    value = shutil.which("npm")
    insist(value and os.name != "nt", "找不到 npm-cli.js")
    return (value,)


def npm_version():
    return execute(*npm_command(), "--version").decode().strip()


def packages(motion):
    insist(motion and motion.is_dir(), "缺渲染目录")
    expected = load(ASSETS/"package.json")["dependencies"]
    insist(load(motion/"package-lock.json") == load(ASSETS/"package-lock.json"), "锁文件不匹配")
    for name, version_id in expected.items():
        item = load(motion/"node_modules"/name/"package.json")
        insist(item["name"] == name and item["version"] == version_id, "渲染依赖不匹配")
    insist((motion/"node_modules/@remotion/cli/remotion-cli.js").is_file(), "缺 CLI")
    return f"Remotion {expected['remotion']} · React {expected['react-dom']} · 锁文件与五项直接依赖匹配"


def browser(motion):
    # Pinned renderer uses this same local cache lookup before any download.
    script = """const f=require('./node_modules/@remotion/renderer/dist/browser/BrowserFetcher.js');
const info=f.getRevisionInfo({chromeMode:'headless-shell',version:null});
if(!info.local)process.exit(2);
process.stdout.write(info.executablePath);"""
    shell = Path(execute(node(), "-e", script, cwd=motion).decode("utf-8"))
    insist(shell.is_file(), "缺少配套浏览器")
    return execute(shell, "--version", cwd=motion).decode().strip().splitlines()[0]


def render(motion):
    # Only use a trusted runtime. The entry, assets and output are always temporary.
    with tempfile.TemporaryDirectory(prefix="drama-render-", dir=motion) as folder:
        temp = Path(folder)
        public = temp/"public"
        public.mkdir()
        synthetic(public)
        shutil.copyfile(ASSETS/"index.jsx", temp/"index.jsx")
        save(temp/"edit.json", dict(width=W, height=H, rate=24, frames=FRAMES, fx=[],
             cuts=[dict(id="check", src="sample.mp4", start=0, stop=FRAMES)],
             captions=[dict(startMs=0, endMs=167, text="猫猫猫猫"),
                       dict(startMs=167, endMs=333, text="狗狗狗狗")]))
        out = temp/"proof.mp4"
        execute(node(), motion/"node_modules/@remotion/cli/remotion-cli.js", "render",
                temp/"index.jsx", "Drama", out, "--public-dir="+str(public),
                "--codec=h264", "--audio-codec=aac", "--log=error", "--concurrency=1",
                cwd=motion, timeout=120)
        return decode(out, captions=True) + " · 两组中文像素不同，末段已退字幕"
