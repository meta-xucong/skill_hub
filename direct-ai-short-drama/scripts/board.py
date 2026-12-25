"""Write authored Studio sources locally and reconcile against read-only Studio snapshots."""
import re, subprocess, sys
from decimal import Decimal as D
from itertools import groupby
from pathlib import Path
from project import rev, load, save, sha, media, text1, safeid, insist, state, fingerprint, file,read
from slate import audit, record, money

def task_digest(p,k):
    s=next(i for i in p["shots"] if i["id"]==k)
    return fingerprint([p["ratio"],p.get("look"),p.get("cast"),p.get("references"),p.get("continuity"),s])

def fmt(t):
    return format(t.normalize(),"f")

def inspect_board(snapshot, source=None):
    obj=load(snapshot)
    board=obj.get("storyboard",obj)
    panels=[]
    groups=[]
    missing=[]
    prior=0
    for scene in board["scenes"]:
        groups.append(scene["id"])
        insist(scene["shots"],"分场无分镜")
        for sh in scene["shots"]:
            k=sh["id"]
            insist(k not in panels and sh["end"]>sh["start"],"镜号重复或时间异常")
            insist(abs(sh["start"]-prior)<.002,k+" 存在空隙或重叠，查时间线")
            prior=sh["end"]
            panels.append(k)
            if not (sh.get("currentArtifactId") or sh.get("assigned")): missing.append(k)
    insist(panels and len(groups)==len(set(groups)),"空白或重复分场")
    if source:
        lines=read(source)
        for pref,kind,ids in (("###","SC",groups),("####","SH",panels)):
            got=re.findall(r"^"+pref+r" ("+kind+r"-\d+) — ",lines,re.M)
            insist(got==ids,"本地和 Studio 镜号/顺序不符")
        local=re.findall(r"^#### SH-\d+ — .+ — ([\d.]+)–([\d.]+)$",lines,re.M)
        flat=[i for s in board["scenes"] for i in s["shots"]]
        insist(len(local)==len(flat) and all(abs(float(t)-float(s[k]))<.002
             for s,pair in zip(flat,local) for t,k in zip(pair,("start","end"))),"本地和 Studio 分镜时间不符")
    return dict(scenes=len(groups),panels=len(panels),unassigned=missing,seconds=prior,timing_compared=bool(source))

def build(root,version):
    p=load(root/"plan.json")
    check=audit(root/"plan.json")
    insist(p["ratio"]==state(root)["ratio"],"项目画幅和拍摄计划不符")
    title=text1(p["title"])
    through=text1(p["throughline"])
    story=load(root/"analysis"/safeid(p["analysis"])/"evidence.json") if p.get("analysis") else None
    refs=[dict(role=text1(r["role"]),image=r["image"],sha256=sha(media(root,r["image"]))) for r in p.get("references",[])]
    results={r["id"]:r for r in check["shots"]}
    script=["# "+title,"",through,""]
    cursor=D(0)
    ids=set()
    cards=[]
    batches=[]
    for s in p["shots"]:
        k=safeid(s["id"])
        scene=s["scene_id"]
        insist(re.fullmatch(r"SC-\d{2,}",scene),"固定场号，例如 SC-01")
        lines=[text1(l["who"])+"「"+text1(l["say"])+"」" for l in s.get("lines",[])]
        parts=s.get("panels") or [dict(id=s["panel_id"],label=s["label"],seconds=s.get("edit_seconds",s["seconds"]))]
        spoken=[]
        script+=["## "+k+" "+text1(s["label"]),text1(s["start"])+" → "+text1(s["action"])+" → "+text1(s["end"])]
        script += [f"{line}　{l.get('cue','')} {l.get('reaction','')}" for l,line in zip(s.get("lines",[]),lines)]
        script+=[""]
        begin=cursor
        for sub in parts:
            sid=sub["id"]
            insist(re.fullmatch(r"SH-\d{2,}",sid) and sid not in ids,"每个编辑镜头须有唯一 SH-01 式编号")
            ids.add(sid)
            secs=money(sub["seconds"])
            insist(secs>0,"分镜时间须大于零")
            indexes=sub.get("line_ids",list(range(len(lines))) if len(parts)==1 else [])
            spoken.extend(indexes)
            picture=text1(sub.get("picture") or " → ".join((s["start"],s["action"],s["end"])))
            method=sub.get("source",s.get("medium","supplied" if s["mode"]=="reuse" else "generated"))
            insist(method in ("authored","mixed","generated","supplied","stock"),"未识别素材类型")
            cards.append(dict(scene=scene,id=sid,k=k,label=text1(sub["label"]),start=fmt(cursor),end=fmt(cursor+secs),
                line=" ".join(lines[i] for i in indexes),picture=picture,source=method,
                camera=text1(sub.get("camera",s["camera"])),sound=text1(s.get("sound") or p.get("sound") or "同期环境声")))
            cursor+=secs
        insist(spoken==list(range(len(lines))),k+" 对白必须按顺序且只归属一次")
        if s["mode"]!="reuse":
            insist(cursor-begin<=money(s["seconds"]) or s.get("extension_reason"),k+" 预计剪辑时长大于回片，注明定格等原因")
        send=results[k]
        still=None
        if s["mode"]=="first_frame" and not s.get("after") and send["result"]!="reuse" and not s.get("image"):
            desc=[text1(p.get("look","自然光写实")),"单张 "+p["ratio"]+" 场景开场画面。",text1(s["camera"])]
            desc+=[text1(n)+"，"+text1(p["cast"][n]) for n in s.get("people",[])]
            desc += [text1(s.get("still") or s["start"]),"保留自然比例、空间、道具和动作余量。每个角色只出现一次。无字幕、水印、多格或三视图排版。"]
            still=dict(prompt="\n".join(desc),refs=refs,destination="stills/"+k+"-"+version+".png")
        batches.append(dict(id=k,panels=[m["id"] for m in parts],image_task=still,after=s.get("after"),
                            task_sha256=task_digest(p,k),result=send["result"]))
    head=["# Scene plan — "+title,"","## Film","- throughline: "+through,
        "- timing: "+("locked" if p.get("locked_to") else "estimated"),
        "- deliverable: "+text1(p.get("deliverable","MP4，原声与同版中文字幕")),
        "- duration: "+fmt(cursor),"- frame: "+p["ratio"],""]
    if p.get("treatment"): head+=["## Treatment","- primary: "+text1(p["treatment"]),""]
    if p.get("capability"):head+=["## Capability selections","- "+text1(p["capability"]),""]
    head+=["## Coverage map","| Requirement or beat | Scene IDs |","|---|---|"]
    body=["","## Scenes",""]
    seen=set()
    for scene,group in groupby(cards,key=lambda z:z["scene"]):
        insist(scene not in seen,"同一场在非连续时间出现，请分场")
        seen.add(scene)
        c=list(group)
        spec=p["scenes"][scene]
        purpose=text1(spec["purpose"])
        head.append("| "+purpose.replace("|","／")+" | "+scene+" |")
        medium=spec["medium"]
        insist(medium in ("supplied","authored","generated","mixed"),"分场媒介类型有误")
        body.extend([f"### {scene} — {text1(spec['label'])} — {c[0]['start']}–{c[-1]['end']}",
            "Purpose: "+purpose,"Viewer takeaway: "+text1(spec.get("takeaway",purpose)),"Medium: "+medium,
            "Rationale: "+text1(spec["why"]),"Evidence boundary: "+text1(spec.get("evidence","原创剧情")),
            "Visual:","- Setting: "+text1(spec.get("setting") or p["look"]),
            "- Subject motion: "+" / ".join(row["picture"] for row in c),
            "- Camera: "+c[0]["camera"]])
        for key,label in (("assets","Assets"),("overlays","Overlays"),("basis","Generation basis"),("placement","Placement and motion")):
            if spec.get(key): body.append(label+": "+text1(spec[key]))
        body.extend(["Sound: "+c[0]["sound"],"Transition out: "+text1(spec["transition"]),
                     "Completion evidence: "+text1(spec["check"]),""])
        for row in c:
            body.extend([f"#### {row['id']} — {row['label']} — {row['start']}–{row['end']}",
                "Picture: "+row["picture"],"Source: "+row["source"],"Frame: "+row["camera"]])
            if row["line"]:body.append("Line: "+row["line"])
            body+=["Sound: "+row["sound"],""]
    body.extend(["## Continuity","- "+text1(p["continuity"]),"","## Risks, assumptions, and blockers",
                 "- "+text1(p["risk"])])
    folder=rev(root,"boards",version)
    save(folder/"SCRIPT.md","\n".join(script))
    board=save(folder/"SCENE_PLAN.md","\n".join(head+body)+"\n")
    save(folder/"BRIEF.md","# "+title+"\n\n"+through+"\n\n"+text1(p["continuity"])+"\n")
    save(folder/"tasks.json",dict(plan_sha256=sha(root/"plan.json"),board_sha256=sha(board),
        evidence=story and story["sha256"],work=batches))
    save(folder/"review.json",check)
    return dict(local_only=True,version=version,scenes=len(seen),panels=len(cards),batches=len(batches),
        images=sum(bool(i["image_task"]) for i in batches),duration_s=fmt(cursor),freeze=check["freeze"])

def compiler(root,k,out,plugin):
    p=load(root/"plan.json")
    row=next((s for s in audit(root/"plan.json")["shots"] if s["id"]==k),{})
    insist(row.get("result")=="candidate","先解决镜头待审项")
    s=next(s for s in p["shots"] if s["id"]==k)
    insist(s["mode"]=="first_frame","本适配器用于单张首帧")
    names=s.get("people",[])
    subject=" ".join([n+" "+p["cast"][n] for n in names]) or s["label"]
    guard=p["continuity"]
    lines=[]
    for i,l in enumerate(s.get("lines",[])):
        lines.append(dict(id="L"+str(i+1),speaker=l["who"],priority="critical",line=l["say"],language="native Mandarin Chinese",
            source_evidence=s["label"],precondition=l.get("timing","按对白顺序"),subtext=l.get("subtext",l["cue"]),
            vocal_delivery=l["cue"],facial_cues=[l.get("face","自然微表情")],listener_response=l.get("reaction","听者闭口"),
            forbidden_readings=["串线或添加台词"]))
    sec=int(s["seconds"])
    arc=dict(id="action",subject=subject,priority="critical",source_evidence=s["label"],start_state=s["start"],
        turning_point=s["action"],end_state=s["end"],forbidden_readings=["slow motion"])
    spec=dict(version=1,model=p["model"],duration_seconds=sec,ratio=p["ratio"],resolution=p["resolution"],
        actor_count=len(names),scene_count=1,subject=subject,scene=p["look"]+" "+s["label"],
        reference=dict(kind="multi_person" if len(names)>1 else "single_person",usage="i2v_first_frame",role_aware_channel="unknown",
            source_ratio=p["ratio"],framing=s.get("framing","medium"),has_stickers=False,has_transparency=False,scene_matches_final=True,
            input_ledger={"assets":[dict(id=s["image"],route="direct_input",role="first_frame",verdict="approved",reason=s["checked"],sha256=row["image_sha256"])]}),
        camera=dict(locked=s.get("locked",True),full_body=None,lens=s["camera"]),identity=dict(body_locked=True),outfit_changes=[],
        audio=dict(music=False,native_audio_required=True,native_dialogue=bool(lines),language="zh-CN",beat_sync=False),
        continuity=dict(mode="strict",anchors=[
            dict(id="action",subject="blocking",priority="critical",visibility="visible",start_state=s["start"],end_state=s["end"],change_policy="declared",change=s["action"]),
            dict(id="guard",subject="continuity",visibility="offscreen_allowed",priority="critical",start_state=guard,change_policy="fixed")]),
        pacing=dict(mode="real_time",max_idle_seconds=2.5,allow_slow_motion=False,
            beats=[dict(time_seconds=t,event=e) for t,e in s.get("beats",[[0,s["start"]],[sec*.45,s["action"]],[sec-.15,s["end"]]])],
            turning_point=s["action"]),narrative=dict(objective=s["label"],required_events=[s["action"],s["end"]]),
        performance=dict(arcs=[arc],dialogue_beats=lines),hard_constraints=[guard,s.get("sound",p.get("sound","普通话原声"))],
        negative_constraints=["mirror flip","music","text","logo"],post_note=s.get("post",""),planned_first_frame=s["image"],
        handoff_requirement=s["end"],target_provider="Grok video",dependency=s.get("after"))
    if p.get("provider"):spec["provider"]=p["provider"]
    inp=save(out/(k+".spec.json"),spec)
    dst=out/(k+".audit.json")
    tool=file(plugin/"scripts/compile_prompt.py")
    proc=subprocess.run([sys.executable,"-B",str(tool),"--input",str(inp),"--output",str(dst)],capture_output=True)
    insist(proc.returncode==0,"单镜编译器未通过，查看 spec 和编译器输出。"+proc.stderr.decode("utf8","replace")[-400:])
    result=load(dst)
    save(out/(k+".txt"),row["draft"]+"\n")
    return dict(risk=result.get("risk"),downgrades=result.get("downgrades"),fingerprint=row["fingerprint"])
