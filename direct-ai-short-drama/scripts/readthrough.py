"""Read an adaptation in film order, before ordering video. Never score emotion."""
import dialogue
import voice_context
from project import fingerprint, insist, load, local, safeid, save

RECEIPT = "reviews/story/readthrough.json"


def material(plan):
    """Include editing intent and acting across cuts, but not mutable job/approval fields."""
    keys = ("throughline", "sound", "cast", "scenes", "voice_notes", "story_links", "continuity")
    shots = ("id", "label", "scene_id", "people", "visible", "seconds", "action", "start",
             "end", "lines", "performance_note", "final_prompt", "camera", "post", "mode")
    return fingerprint([{k: plan.get(k) for k in keys},
                        [{k:s.get(k) for k in shots} for s in plan["shots"]]])


def outline(plan):
    ids = [safeid(s["id"]) for s in plan["shots"]]
    insist(ids and len(ids)==len(set(ids)), "连排需要不同镜号")
    links = plan.get("story_links", [])
    insist(isinstance(links,list) and (links or "story_links" not in plan),
           "story_links 需要写明本片要保留或有意调整的内容")
    coverage = {k:[] for k in ids}
    changes = []
    for item in links:
        insist(isinstance(item,dict),"逐项说明参考与改编")
        source = dialogue.stage_note(item.get("source"),"参考或意图")
        via = item.get("via",[])
        insist(isinstance(via,list) and all(isinstance(i,str) and i in ids for i in via)
               and len(set(via))==len(via),source+" 对应的镜号缺失或重复")
        insist(bool(via) != ("omit" in item),"请指定承接镜头 via 或主动舍弃的原因 omit")
        if via:
            purpose = dialogue.stage_note(item.get("purpose"),"本片如何承接")
            for key in via:
                coverage[key].append([source,purpose])
        else:
            changes.append([source,dialogue.stage_note(item["omit"],"取舍")])
    return coverage,changes


def read(root, confirm=None, note=None):
    plan = voice_context.resolved(root,load(root/"plan.json"))
    coverage,changes = outline(plan)
    stamp = material(plan)
    sequence = []
    prior = ""
    for s in plan["shots"]:
        lines = []
        for line in s.get("lines",[]):
            lines.append([line["who"],line["say"],line.get("cue",""),line.get("reaction","")])
        sequence.append(dict(id=s["id"],from_previous=prior,start=s.get("start",""),
            action=s.get("action",""),performance=dialogue.acting(s),lines=lines,
            end=s.get("end",""),reference=coverage[s["id"]]))
        prior=s.get("end","")
    data=dict(digest=stamp,throughline=plan.get("throughline",""),omissions=changes,
              voices=plan.get("voice_notes",{}),sequence=sequence,
              guidance="原速通读，核对因果、人物反应与取舍。声音只作身份参考。工具只核版本和镜号。")
    if confirm is not None or note is not None:
        insist(confirm==stamp,"剧本已变，请重新连排")
        comment=dialogue.stage_note(note,"整场排练结论")
        save(local(root,RECEIPT),dict(digest=stamp,note=comment),True)
        data["reviewed"]=True
    return data


def pending(root,plan):
    """Opt in with story_links. Altering or removing reviewed intent needs a new reading."""
    path=local(root,RECEIPT)
    if "story_links" not in plan and not path.exists():
        return []
    try:
        outline(plan)
        if path.is_file():
            rec=load(path)
            if isinstance(rec,dict) and rec.get("digest")==material(plan):
                dialogue.stage_note(rec.get("note"),"整场排练结论")
                return []
    except (ValueError,KeyError,OSError,TypeError) as e:
        return ["复查整场连排。"+str(e)]
    return ["先用 readthrough 核对全场与改编取舍，确认当前版本后再送拍"]
