"""Create a disposable two-shot Studio handoff. No media, credentials, network or paid service."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def demo(project):
    def stage(*args):
        cmd=[sys.executable,"-B",str(ROOT/"scripts/drama.py"),str(project),*args]
        p=subprocess.run(cmd,capture_output=True,encoding="utf-8",errors="replace")
        if p.returncode:
            raise RuntimeError(p.stderr.strip())
        return json.loads(p.stdout)

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    template=ROOT/"references/sample-plan.json"
    plan=read(template)
    stage("init",plan["title"],"--ratio",plan["ratio"])
    (project/"plan.json").write_bytes(template.read_bytes())
    result=stage("board","board01")
    staged=stage("studio","board01")
    folder=project/"boards/board01"
    names=["BRIEF.md","SCRIPT.md","SCENE_PLAN.md","tasks.json","review.json","write-source.json","publish.json"]
    assert all((folder/n).is_file() for n in names)
    assert result["panels"]==2 and result["images"]==2 and result["scenes"]==1
    assert not staged["published"]
    assert read(folder/"write-source.json")["operation"]["text"]==(folder/"SCENE_PLAN.md").read_text(encoding="utf-8")
    for shot in plan["shots"]:
        draft=stage("image","board01",shot["id"])
        assert "prompt" in draft["input"]
    status=stage("status")
    assert not status["open_orders"] and status["reported_usd"]=="0"
    assert all(s["status"]=="resolve" for s in status["shots"])
    print("PASS | 1 scene | 2 shots | 2 image drafts | 0 orders | Studio not published")
    return folder


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,help="New project directory to keep. Default uses a temporary directory.")
    args=cli.parse_args()
    if args.out:
        print(demo(args.out.resolve()))
    else:
        with TemporaryDirectory() as work:
            demo(Path(work)/"offline-demo")
