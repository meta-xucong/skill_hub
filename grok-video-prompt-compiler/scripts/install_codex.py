"""Install a fresh copy for Codex. The repository frontmatter stays unchanged."""
import argparse
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
NAME = "grok-video-prompt-compiler"


def install(parent):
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
    if target.is_relative_to(ROOT) or target.exists():
        raise ValueError("请选择源目录以外、没有同名技能的安装位置。不会覆盖现有版本。")
    # Only ship the runtime, never project data or local environments.
    allowed={"references":{".json",".md"},"agents":{".yaml"},"scripts":{".py",".js"}}
    parts=[]
    for folder,suffixes in allowed.items():
        for item in (ROOT/folder).iterdir():
            if (item.is_file() and not item.is_symlink() and item.suffix in suffixes
                    and not item.name.startswith(".") and item.name!=Path(__file__).name):
                parts.append(item)
    target.mkdir(parents=True,exist_ok=False)
    for item in parts:
        dst=target/item.relative_to(ROOT)
        dst.parent.mkdir(exist_ok=True)
        shutil.copyfile(item,dst)
    (target/"SKILL.md").write_text(content,encoding="utf-8",newline="\n")
    return target


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--skills-dir",type=Path,default=Path.home()/".agents"/"skills")
    try:
        print(install(cli.parse_args().skills_dir))
    except (ValueError,OSError) as exc:
        cli.error(str(exc))
