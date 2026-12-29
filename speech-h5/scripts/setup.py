"""Check the speech-h5 toolchain first. Only --install may download dependencies."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
HOME = Path.home()
CODEX = Path(os.environ.get("CODEX_HOME") or HOME / ".codex").expanduser().resolve()
DEPS = CODEX / "skill-deps" / "speech-h5"
SKILLS = HOME / ".agents" / "skills"
ATLAS_URL = "https://github.com/meta-xucong/motion-atlas.git"
ATLAS_REV = "4fcc07109afd2792f07b9b0832f4ca0b0ecd9623"
PLAYWRIGHT = "1.66.1"
PLUGINS = {"product-design": "ideate", "remotion": "remotion-best-practices"}


def run(args, cwd=None, timeout=45, env=None):
    exe = shutil.which(str(args[0]))
    if not exe:
        raise RuntimeError("找不到 " + str(args[0]))
    # Temporary streams also bound the wait for Windows .cmd launcher children.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        cmd = [exe, *map(str, args[1:])]
        try:
            proc = subprocess.run(cmd, cwd=cwd, env=env, stdout=out, stderr=err,
                                  stdin=subprocess.DEVNULL, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError(str(args[0]) + " 超时，请核对网络和依赖，重试前检查实际状态。")
        if proc.returncode:
            err.seek(0)
            msg = err.read(12000).decode("utf8", "replace").strip().splitlines()
            reason = next((s for s in msg if "error code" in s.lower() or s.startswith("fatal:")), None)
            raise RuntimeError(str(args[0]) + " 失败 " + (reason or (msg[0] if msg else str(proc.returncode)))[:180])
        out.seek(0)
        return out.read().decode("utf8", "replace").strip()


def npm_fetch(args, cwd):
    cmd = ["npm", *args, "--ignore-scripts", "--no-audit", "--no-fund",
           "--prefer-offline", "--fetch-timeout=45000", "--fetch-retries=1",
           "--fetch-retry-mintimeout=2000"]
    try:
        run(cmd, cwd=cwd, timeout=600)
    except RuntimeError as error:
        if not any(s in str(error) for s in ("ECONNRESET","EAI_AGAIN","ETIMEDOUT","ERR_SOCKET_TIMEOUT")):
            raise
        print("下载中断，复用 npm 缓存重试一次。", flush=True)
        run(cmd, cwd=cwd, timeout=600)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def locate(name):
    for base in (SKILLS, CODEX / "skills", HOME / ".codex" / "skills", HERE.parent.parent):
        candidate = base / name
        if (candidate / "SKILL.md").is_file():
            return candidate
    return SKILLS / name


def atlas_root(skill):
    if os.environ.get("MOTION_ATLAS_ROOT"):
        return Path(os.environ["MOTION_ATLAS_ROOT"]).expanduser().resolve()
    cfg = skill / ".workbench.json"
    if cfg.is_file():
        root = read(cfg).get("root")
        if not root:
            raise ValueError(".workbench.json 缺少 root")
        return Path(root).expanduser().resolve()
    return skill.parent.parent.parent


def verify_atlas(skill):
    root = atlas_root(skill)
    if not (root / "package.json").is_file() or not (root / "server.mjs").is_file():
        raise RuntimeError("工作台路径无效，请核对 .workbench.json 或 MOTION_ATLAS_ROOT")
    pkg = read(root / "package.json")
    if pkg.get("name") != "motion-atlas" or pkg.get("scripts", {}).get("start") != "node server.mjs":
        raise RuntimeError("工作台与技能不匹配")
    run(["node", "--check", "server.mjs"], cwd=root)
    run(["node", "-e", "for(const k of Object.keys(require('./package.json').dependencies||{}))require.resolve(k)"], cwd=root)
    scripts = skill / "scripts"
    if not (scripts / "workbench.mjs").is_file():
        raise RuntimeError("缺少 workbench.mjs")
    for script, args in (("design.mjs", ["--query", "演讲排版"]),
                         ("search.mjs", ["--query", "文字", "--limit", "1"])):
        # Run the real local queries without modifying any active workbench.
        answer = run(["node", scripts / script, *args], cwd=skill,
                     env={**os.environ, "NODE_TEST_CONTEXT": "speech-h5"})
        if not json.loads(answer).get("results"):
            raise RuntimeError(script + " 未返回有效结果")
    return root


def inspect():
    results = {}
    def record(name, ok, detail):
        results[name] = (ok, str(detail))
        print(("[通过] " if ok else "[待处理] ") + name + "  " + str(detail), flush=True)
    record("Python", sys.version_info >= (3, 10), sys.version.split()[0])
    for app in ("node", "npm"):
        try:
            version = run([app, "--version"])
            record(app, app != "node" or int(version.lstrip("v").split(".")[0]) >= 20, version)
        except (ValueError, RuntimeError, OSError) as error:
            record(app, False, error)
    pw = {}
    if results["node"][0]:
        try:
            pw = json.loads(run(["node", HERE / "browser.cjs"]))
            msg = pw.get("version", "未找到") + " / Chromium " + pw.get("chromium", pw.get("error", "未就绪"))
            record("Playwright", pw.get("status") == "ready", msg)
        except (ValueError, RuntimeError, OSError) as error:
            record("Playwright", False, error)
    else:
        record("Playwright", False, "先安装 Node.js 20+")
    skill = locate("motion-atlas")
    if not (skill / "SKILL.md").is_file():
        record("Motion Atlas", False, "未安装" if not skill.exists() else "已有不完整目录，保留原文件")
    elif not results["node"][0]:
        record("Motion Atlas", False, "需 Node.js 20+ 才能检查工作台")
    else:
        try:
            root = verify_atlas(skill)
            record("Motion Atlas", True, "工作台路径、运行依赖及两次检索正常  " + str(root))
        except (ValueError, RuntimeError, OSError) as error:
            record("Motion Atlas", False, error)
    grill = skill.parent / "grill-me" / "SKILL.md"
    record("Grill Me", grill.is_file(), grill if grill.is_file() else "缺少 Motion Atlas 同级访谈技能")
    if not skill.exists():
        record("Git", bool(shutil.which("git")), "仅首次下载 Motion Atlas 使用")
    for name, entry in PLUGINS.items():
        cache = CODEX / "plugins" / "cache" / "openai-curated-remote" / name
        found = any(cache.glob("*/skills/" + entry + "/SKILL.md"))
        print("[扩展] " + name + "  " + ("发现技能文件" if found else "未发现标准缓存") + "，让 AI 核对当前会话是否可用")
    return results, pw

def install_browser(pw):
    if pw.get("status") == "missing":
        folder = DEPS / "browser"
        if folder.is_symlink() or (folder.exists() and any(folder.iterdir())):
            raise RuntimeError("保留已有依赖目录，请检查 " + str(folder))
        DEPS.mkdir(exist_ok=True, parents=True)
        print("正在安装 Playwright…", flush=True)
        with tempfile.TemporaryDirectory(dir=DEPS) as temp:
            npm_fetch(["install", "--no-save", "--no-package-lock", "--prefix", ".", "playwright@" + PLAYWRIGHT], temp)
            folder.mkdir(exist_ok=True)
            (Path(temp) / "node_modules").rename(folder / "node_modules")
        pw = json.loads(run(["node", HERE / "browser.cjs"]))
    if pw.get("status") == "no-chromium":
        print("正在安装配套的 Chromium…", flush=True)
        run(["node", pw["cli"], "install", "chromium"], timeout=900)
    elif pw.get("status") != "ready":
        raise RuntimeError("浏览器启动异常。保留已有安装，检查缺失系统库或执行权限。")


def download_atlas():
    root = DEPS / ("motion-atlas-" + ATLAS_REV[:12])
    DEPS.mkdir(parents=True, exist_ok=True)
    if not root.exists():
        # Publish a complete checkout only after the download and npm ci succeed.
        with tempfile.TemporaryDirectory(dir=DEPS) as staging:
            work = Path(staging) / "atlas"
            print("正在下载 Motion Atlas 和配套技能…", flush=True)
            run(["git", "init", "--quiet", work])
            run(["git", "fetch", "--depth=1", ATLAS_URL, ATLAS_REV], cwd=work, timeout=240)
            if run(["git", "rev-parse", "FETCH_HEAD"], cwd=work) != ATLAS_REV:
                raise RuntimeError("Motion Atlas 版本核对失败")
            run(["git", "checkout", "--detach", ATLAS_REV], cwd=work)
            print("正在安装工作台依赖…", flush=True)
            npm_fetch(["ci"], work)
            if root.exists() or root.is_symlink():
                raise RuntimeError("目标目录已在使用")
            work.rename(root)
    if (root.is_symlink() or run(["git", "rev-parse", "HEAD"], cwd=root) != ATLAS_REV or
            run(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=root)):
        raise RuntimeError("已有工作台包含修改或版本不符，保留原目录")
    return root


def install_atlas():
    skill = locate("motion-atlas")
    if (skill / "SKILL.md").is_file():
        # Only fill a missing companion from an intact, already installed workbench.
        root = verify_atlas(skill)
        if skill.parent not in (SKILLS, CODEX / "skills", HOME / ".codex" / "skills"):
            raise RuntimeError("现有技能在自定义目录，请核对同级 grill-me")
    elif skill.exists() or skill.is_symlink():
        raise RuntimeError("已有同名目录，保留原文件 " + str(skill))
    elif os.environ.get("MOTION_ATLAS_ROOT"):
        raise RuntimeError("已配置 MOTION_ATLAS_ROOT。请从该工作台安装缺失的技能。")
    else:
        root = download_atlas()
    dest = skill.parent
    dest.mkdir(parents=True, exist_ok=True)
    if not any((dest / x).exists() or (dest / x).is_symlink() for x in ("motion-atlas", "grill-me")):
        if dest != SKILLS:
            raise RuntimeError("请核对用户技能目录")
        run(["node", "scripts/install-skill.mjs", "--global"], cwd=root)
        return
    # The official installer stops when either folder exists. Never use --replace.
    for name in ("grill-me", "motion-atlas"):
        target = dest / name
        if (target / "SKILL.md").is_file():
            continue
        if target.exists() or target.is_symlink():
            raise RuntimeError("已有同名目录，保留原文件 " + str(target))
        src = root / ".agents" / "skills" / name
        if not (src / "SKILL.md").is_file():
            raise RuntimeError("在工作台中找不到 " + name)
        shutil.copytree(src, target)
        if name == "motion-atlas":
            (target / ".workbench.json").write_text(json.dumps({"root": str(root)}), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="仅检查，默认行为")
    modes.add_argument("--install", action="store_true", help="先检查，按需下载浏览器和 Motion Atlas，再复查")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        print("请先安装 Python 3.10 或更新版本。")
        return 2
    results, pw = inspect()
    if args.install and not all(ok for ok, _ in results.values()):
        if results["node"][0]:
            for pending, job in [
                (not results["Playwright"][0], lambda: install_browser(pw)),
                (not results["Motion Atlas"][0] or not results["Grill Me"][0], install_atlas)
            ]:
                if pending:
                    try:
                        job()
                    except (RuntimeError, OSError, ValueError, shutil.Error) as error:
                        print("[保留现状] " + str(error))
            print("复查环境", flush=True)
            results, _ = inspect()
    missing = [name for name, (ok, _) in results.items() if not ok]
    if missing:
        print("完整制作环境尚缺 " + "、".join(missing) + "。按 references/install.md 处理后再查。")
    else:
        print("标准制作环境通过。扩展插件需在当前会话单独确认。")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
