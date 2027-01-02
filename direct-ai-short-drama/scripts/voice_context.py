"""Local series defaults. Share descriptions only, never recordings, files or orders."""
import json
from pathlib import Path

from dialogue import stage_note


def validate(voices):
    if not isinstance(voices, dict):
        raise ValueError("voice_notes 按角色名写简短的声音说明")
    result = {}
    for name, direction in voices.items():
        if stage_note(name, "角色名") != name:
            raise ValueError("角色名两端有多余空白")
        result[name] = stage_note(direction, "voice_notes")
    return result


def effective(root, plan):
    """Local series can opt in to preserve confirmed voices across imported plans."""
    meta = Path(root)/"project.json"
    defaults, settings = {}, {}
    if meta.is_file():
        settings = json.loads(meta.read_text(encoding="utf-8-sig"))
        defaults = validate(settings.get("voice_defaults", {}))
    result = {**defaults, **validate(plan.get("voice_notes", {}))}
    if settings.get("fixed_roles"):
        from series import check_fixed
        check_fixed(settings)
        for name in settings["fixed_roles"]:
            result[name]=defaults[name]
    result.update(validate(settings.get("timbre_notes",{})))
    return result


def resolved(root, plan):
    from series import visual_plan
    plan = visual_plan(root,plan)
    notes = effective(root, plan)
    return dict(plan, voice_notes=notes) if notes else plan


def inherit(path):
    """An explicit JSON file contributes only voice_notes. A project may inherit defaults."""
    p = Path(path).expanduser().resolve(strict=True)
    src = p/"plan.json" if p.is_dir() else p
    if not src.is_file() or src.suffix.lower() != ".json":
        raise ValueError("请指定系列声线 JSON 或上一集的工程目录")
    obj = json.loads(src.read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError("声线文件需要 voice_notes 对象")
    notes = effective(p, obj) if p.is_dir() else validate(obj.get("voice_notes", {}))
    if not notes:
        raise ValueError("没有单独的声线记录。先按用户最新要求整理 voice_notes，不将旧角色文案或试音当作定声")
    return notes


def summary(root, plan):
    notes = effective(root, plan)
    speakers = list(dict.fromkeys(l["who"] for s in plan.get("shots", []) for l in s.get("lines", [])))
    ignored=[name for name,note in plan.get("voice_notes",{}).items() if notes.get(name)!=note.strip()]
    return dict(voices=notes, ignored_voice_overrides=ignored, unassigned=[who for who in speakers if who not in notes],
                unused=[name for name in notes if name not in speakers],
                note="按名字精确沿用，核对角色描述、台词演法与用户最新要求。未指定者不自动配声。")
