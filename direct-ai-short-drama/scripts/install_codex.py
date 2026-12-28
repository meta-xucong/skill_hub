"""Install Codex skills. --full prepares the local runtime, followed by host checks in references/install.md."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from project import codex_skills, compiler_dir

ROOT = Path(__file__).resolve().parent.parent
NAME = "direct-ai-short-drama"


def install(parent, reuse=False):
    front = (ROOT/"SKILL.md").read_text(encoding="utf-8-sig")
    start, fields, body = front.split("---\n", 2)
    if start or f"name: {NAME}\n" not in fields:
        raise ValueError("Unexpected skill identity")
    basic, meta = [], []
    for line in fields.splitlines():
        if line.startswith(("display_name:", "version:", "author:", "agent_created:")):
            key, value = line.split(":", 1)
            meta.append(f"  {key}: " + (value.strip() if key=="display_name" else '"'+value.strip()+'"'))
        else:
            basic.append(line)
    if len(meta)!=4:
        raise ValueError("Missing skill_hub metadata")
    content="\n".join(["---",*basic,"metadata:",*meta,"---",body])
    target=parent.expanduser().resolve()/NAME
    if target.is_relative_to(ROOT) or target.is_symlink() or (target.exists() and not reuse):
        raise ValueError("请选择源目录以外、没有同名技能的安装位置。不会覆盖现有版本。")
    # Only ship the runtime, never project data or local environments.
    allowed={"assets":{".jsx",".json",".html"},"references":{".json",".md"},"agents":{".yaml"},"scripts":{".py",".js"}}
    parts=[]
    for folder,suffixes in allowed.items():
        for item in (ROOT/folder).iterdir():
            if (item.is_file() and not item.is_symlink() and item.suffix in suffixes
                    and not item.name.startswith(".") and item.name!=Path(__file__).name):
                parts.append(item)
    if target.exists():
        if ((target/"SKILL.md").is_file() and (target/"SKILL.md").read_text(encoding="utf-8")==content
                and all((target/item.relative_to(ROOT)).is_file() and
                        (target/item.relative_to(ROOT)).read_bytes()==item.read_bytes() for item in parts)):
            return target
        raise ValueError("已有技能与本次内容不同。保留原件，先按 references/install.md 备份并另目录验证。")
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent,prefix=".drama-") as tmp:
        stage=Path(tmp)/NAME
        for item in parts:
            dst=stage/item.relative_to(ROOT)
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(item,dst)
        (stage/"SKILL.md").write_text(content,encoding="utf-8",newline="\n")
        stage.rename(target)
    return target


def companion(parent, selected):
    if selected or os.environ.get("DRAMA_COMPILER"):
        return (selected or compiler_dir(parent)).expanduser().resolve()
    name="grok-video-prompt-compiler"
    dst=parent/name
    if dst.exists() or dst.is_symlink():
        return dst
    available=compiler_dir(parent)
    if parent==codex_skills().resolve() and (available/"scripts/compile_prompt.py").is_file():
        return available
    installer=ROOT.parent/name/"scripts/install_codex.py"
    if installer.is_file():
        subprocess.run([sys.executable,"-B",str(installer),"--skills-dir",str(parent)],check=True)
    return dst


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--skills-dir",type=Path,default=codex_skills())
    cli.add_argument("--full",action="store_true",help="安装配套编译器及本地依赖，实测渲染。宿主仍须单独联查")
    cli.add_argument("--asr",action="store_true",help="准备本地听写，含约 239 MB 模型")
    for flag in ("--compiler","--motion","--model"):
        cli.add_argument(flag,type=Path)
    args=cli.parse_args()
    if not args.full and (args.asr or args.motion or args.model or args.compiler):
        cli.error("运行环境参数需配合 --full")
    if sys.version_info < (3,10):
        cli.error("请先安装 Python 3.10+")
    try:
        target=install(args.skills_dir,reuse=args.full)
        print("技能文件已就位",target,flush=True)
        print("完整制作须配齐 Remotion 技能和运行环境、OpenMontage Studio 和 MCP、Grok 编译器、"
              "媒体工具与生成入口。接手 AI 请继续执行",target/"references/install.md",flush=True)
        if not args.full:
            print("仅复制文件。可从仓库重跑 --full，按需加 --asr。尚未验收。")
            return 0
        compiler=companion(target.parent,args.compiler)
        cmd=[sys.executable,"-B",str(target/"scripts/setup_drama.py"),"--apply","--compiler",str(compiler)]
        if args.asr:
            cmd.append("--asr")
        for field in ("motion","model"):
            if getattr(args,field):
                cmd.extend(["--"+field,str(getattr(args,field))])
        return subprocess.run(cmd).returncode
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
