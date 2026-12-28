"""Install missing local dependencies only on --apply. Never submit media or configure credentials."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen

import preflight
import probe_media as media
from project import SETUP, compiler_dir, insist, library_dirs, sha

BASE = {"numpy": "numpy>=1.26,<3", "parselmouth": "praat-parselmouth>=0.4.6,<0.5",
        "requests": "requests>=2.32,<3", "yt_dlp": "yt-dlp>=2025.1"}
SPEECH = {"sherpa_onnx": "sherpa-onnx>=1.10.26,<3"}
MODEL_URL = "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/"
MODEL = {"model.int8.onnx": (239233841, "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51"),
         "tokens.txt": (315894, "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc")}


def prepare(target, build):
    # Never run pip or npm ci in the caller's tree. Publish only a successful build.
    insist(not target.exists() and not target.is_symlink(), "目标已存在")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".drama-", dir=target.parent) as temp:
        stage = Path(temp)/"new"
        stage.mkdir()
        build(stage)
        insist(not target.exists() and not target.is_symlink(), "目标已存在")
        stage.rename(target)


def python_group(target, modules):
    missing = []
    for name, requirement in modules.items():
        try:
            media.module_check(name)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            missing.append(requirement)
    if not missing:
        return "沿用已验证的 Python 包"
    def build(stage):
        media.execute(sys.executable, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check",
                      "install", "--no-input", "--only-binary=:all:", "--target", stage,
                      *missing, cwd=stage.parent, timeout=600)
        media.execute(sys.executable, "-B", "-c",
                      "import importlib,json,sys;sys.path[:0]=[sys.argv[1]]+json.loads(sys.argv[2]);"
                      "[importlib.import_module(m) for m in sys.argv[3:]]",
                      stage, media.import_paths(), *modules, cwd=stage.parent, timeout=90)
    prepare(target, build)
    return "已安装 " + ", ".join(missing)


def model_files(folder):
    def check(p):
        for name, (size, digest) in MODEL.items():
            f = p/name
            insist(f.stat().st_size == size and sha(f) == digest, "模型校验失败")
    def build(stage):
        for name, (size, _) in MODEL.items():
            with urlopen(MODEL_URL + name, timeout=90) as response, (stage/name).open("xb") as f:
                insist(response.geturl().startswith("https://"), "模型来源无效")
                while chunk := response.read(1024*1024):
                    insist(f.tell()+len(chunk) <= size, "模型超长")
                    f.write(chunk)
        check(stage)
    if folder.exists():
        check(folder)
    else:
        prepare(folder, build)
    return "SenseVoice 模型及词表 SHA-256 已验证"


def motion_packages(target):
    def build(stage):
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(media.ASSETS/name, stage/name)
        media.execute(*media.npm_command(), "ci", "--ignore-scripts", "--no-fund", "--no-audit",
                      cwd=stage, timeout=900)
        media.packages(stage)
    if not target.exists():
        prepare(target, build)
    return media.packages(target)


def ensure_browser(motion):
    try:
        return media.browser(motion)
    except (OSError, ValueError, IndexError):
        media.execute(media.node(), motion/"node_modules/@remotion/cli/remotion-cli.js",
                      "browser", "ensure", cwd=motion, timeout=600)
        return media.browser(motion)


def compiler_check(folder):
    script = folder/"scripts/compile_prompt.py"
    insist(script.is_file() and (folder/"SKILL.md").is_file(), "编译器缺失")
    raw = media.execute(sys.executable, "-B", script.resolve(), "--example", "complex-outfit",
                        cwd=media.ASSETS)
    report = json.loads(raw.decode("utf-8"))
    insist(report.get("model") == "grok-imagine-video-1.5" and report.get("source_spec"),
           "示例输出不兼容")
    return "已实际编译离线样例"


def configure(args):
    log = preflight.Checks()
    motion = args.motion.expanduser().resolve()
    plugin = (args.compiler or compiler_dir()).expanduser().resolve()
    if args.apply:
        packages, asr, _ = library_dirs(SETUP)
        repair = "检查 pip、可用二进制包和网络。已有目录不覆盖，可改用新的 DRAMA_RUNTIME"
        log.test("install.python", lambda: python_group(packages, BASE), repair)
        if args.asr:
            log.test("install.asr", lambda: python_group(asr, SPEECH), repair)
            if not args.model:
                log.test("install.model", lambda: model_files(SETUP/"sensevoice"),
                         "核对模型下载与 SHA-256，已有其他模型请通过 --model 指定")
        if log.test("install.npm", lambda: motion_packages(motion),
                    "核对 Node、npm 和网络。选择不存在的新目录或匹配锁文件的可信 DRAMA_MOTION_DIR"):
            log.test("install.browser", lambda: ensure_browser(motion),
                     "检查浏览器下载、启动权限与系统依赖，修复后重试 --apply")
    log.test("compiler", lambda: compiler_check(plugin),
             "安装同仓库的 grok-video-prompt-compiler，确认 DRAMA_COMPILER 或 --compiler 路径")
    log.test("source.yt_dlp", lambda: media.module_check("yt_dlp"), "安装 yt-dlp")
    local = argparse.ArgumentParser()
    preflight.options(local)
    checks = local.parse_args(["--voice", "--source", "douyin"])
    checks.motion, checks.asr, checks.model = motion, args.asr, args.model
    preflight.dependencies(log, SETUP, checks)
    result = log.result("local-installation")
    result.update(python=sys.executable, runtime=str(SETUP.resolve()), motion=str(motion), compiler=str(plugin),
                  host="pending", generation="not-tested",
                  next="按 references/install.md 在目标 AI 检查 Remotion 技能，运行 installationProbe 并联查首帧、视频入口。未发起生成。")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="补齐本地依赖和浏览器，未指定时只做本地自检")
    parser.add_argument("--asr", action="store_true", help="启用本地听写，--apply 时包括约 239 MB 模型")
    parser.add_argument("--model", type=Path, help="使用指定目录的现有听写模型，跳过模型下载")
    parser.add_argument("--motion", type=Path,
                        default=Path(os.getenv("DRAMA_MOTION_DIR") or preflight.DEFAULT_MOTION))
    parser.add_argument("--compiler", type=Path)
    args = parser.parse_args()
    if args.model:
        args.asr, args.model = True, args.model.expanduser().resolve()
    result = configure(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if result["blocked"] else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
