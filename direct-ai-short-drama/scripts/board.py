"""Write authored Studio sources locally and reconcile against read-only Studio snapshots."""
import re, subprocess, sys
from decimal import Decimal as D
from itertools import groupby
from pathlib import Path
from project import rev, load, save, sha, media, text1, safeid, insist, state, fingerprint, file,read
from slate import audit, record, money
import dialogue, voice_context, visual

def task_digest(p,k):
    s=next(i for i in p["shots"] if i["id"]==k)
    parts=[p["ratio"],p.get("look"),p.get("cast"),p.get("references"),p.get("continuity"),s]
    if "visual_note" in p:parts.append(p["visual_note"])
    for name in ("appearance_notes","portraits","material_notes"):
        if name in p:parts.append(p[name])
    return fingerprint(parts)

def authorship(p):
    # Billing and first-frame approvals are not revisions to Studio's script.
    skip={"visual_review","input_record","image","image_provenance","checked","approved_sha256","from_take_sha256","handoff","use_attempt","change"}
    keys=("title","ratio","treatment","locked_to","locked_copy","throughline","performance","sound","look",
          "deliverable","capability","scenes","risk","continuity","cast")
    if "visual_note" in p:keys+=("visual_note",)
    if "voice_notes" in p:keys+=("voice_notes",)
    keys+=tuple(k for k in ("appearance_notes","portraits","material_notes") if k in p)
    return fingerprint([{k:p.get(k) for k in keys},[{k:v for k,v in s.items() if k not in skip} for s in p["shots"]]])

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

def opening(root,p,s,version):
    refs=[]
    for r in visual.inputs(root,p,s):
        ref=dict(role=r["label"],image=r["file"],sha256=r["sha256"])
        if "purpose" in r:
            ref["purpose"]=r["purpose"]
        refs.append(ref)
    desc=[]
    form=visual.appearance(p,s)
    pinned=form or any(r.get("purpose")=="character" for r in refs)
    if pinned:
        desc.append(visual.source_priority())
    if form:
        desc.append(form)
    desc.extend([text1(visual.setting(p,s) or "自然光写实"),"单张 "+p["ratio"]+" 场景开场画面。",text1(s["camera"])])
    if visual.fresh(p,s) and p.get("continuity"):
        desc.append("空间和道具关系。"+text1(p["continuity"]))
    note=visual.local_direction(p,s)
    if note:
        desc.append(note)
    desc+=[text1(n)+"，"+text1(p["cast"][n]) for n in visual.actors(s)]
    tail="保留原图比例、空间、道具和动作余量。" if pinned else "保留自然比例、空间、道具和动作余量。"
    desc+=[text1(s.get("still") or s["start"]),tail+"每个角色只出现一次。无字幕、水印、多格或三视图排版。"]
    return dict(prompt="\n".join(desc),refs=refs,destination="stills/"+s["id"]+"-"+version+".png")


def build(root,version):
    p=voice_context.resolved(root,load(root/"plan.json"))
    check=audit(root/"plan.json",p)
    insist(p["ratio"]==state(root)["ratio"],"项目画幅和拍摄计划不符")
    title=text1(p["title"])
    through=text1(p["throughline"])
    story=load(root/"analysis"/safeid(p["analysis"])/"evidence.json") if p.get("analysis") else None
    results={r["id"]:r for r in check["shots"]}
    script=[]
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
        voice=results[k].get("dialogue")
        if not voice and lines:
            voice=dialogue.plan(dict(s,seconds=s.get("seconds",sum(float(u["seconds"]) for u in parts))),p.get("voice_notes"))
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
            look=visual.direction(p,s)
            if "look" in s:
                local_view=visual.setting(p,s)+" "+text1(sub.get("camera",s["camera"]))
                look=" · ".join(v for v in (local_view,look) if v)
            if look:picture+=" · "+look
            method=sub.get("source",s.get("medium","supplied" if s["mode"]=="reuse" else "generated"))
            insist(method in ("authored","mixed","generated","supplied","stock"),"未识别素材类型")
            # Studio keeps the audience words in Dialogue and the acting notes in Delivery.
            intent=text1(sub.get("purpose") or s.get("purpose") or p["scenes"][scene]["purpose"])
            script.extend([f"### B{len(cards)+1} — {text1(sub['label'])} — {fmt(cursor)}–{fmt(cursor+secs)}",
                           "Purpose: "+intent])
            sound=text1(s.get("sound") or p.get("sound") or "同期环境声")
            acting=dialogue.acting(s)
            if indexes:
                script.append("Dialogue: "+" ".join(lines[i] for i in indexes))
                cues=[acting] if acting else []
                for b in voice["beats"]:
                    if b["line_index"] in indexes:
                        when=(f"{float(begin)+b['start']:.2f}–{float(begin)+b['end']:.2f} 秒 "
                              if "spoken_s" in b else "")
                        cue="，".join(x.rstrip("。，") for x in [b.get("timing"),b["subtext"],dialogue.delivery(b),b["reaction"]] if x)
                        if cue:cues.append(when+b["speaker"]+" "+text1(cue))
                if cues:
                    script.append("Delivery: "+"。".join(cues)+"。")
            if acting:
                picture+=" · "+acting
            intent=text1(sub.get("screen_intent") or s.get("screen_intent") or s["action"])
            if acting and not indexes:
                intent+=" · "+acting
            script.extend(["Screen intent: "+intent+(" · "+look if look else ""),""])
            cards.append(dict(scene=scene,id=sid,k=k,label=text1(sub["label"]),start=fmt(cursor),end=fmt(cursor+secs),
                setting=visual.setting(p,s),
                line=" ".join(lines[i] for i in indexes),picture=picture,source=method,
                camera=text1(sub.get("camera",s["camera"])),sound=sound))
            cursor+=secs
        insist(spoken==list(range(len(lines))),k+" 对白必须按顺序且只归属一次")
        if s["mode"]!="reuse":
            insist(cursor-begin<=money(s["seconds"]) or s.get("extension_reason"),k+" 预计剪辑时长大于回片，注明定格等原因")
        send=results[k]
        still=None
        if s["mode"]=="first_frame" and not s.get("after") and send["result"]!="reuse" and not s.get("image"):
            insist(not any(visual.superseded(p,s,s.get(k)) for k in ("still","start","final_prompt")),
                   "首帧或送拍稿仍含旧环境整行，先统一取景")
            still=opening(root,p,s,version)
        batches.append(dict(id=k,panels=[m["id"] for m in parts],image_task=still,after=s.get("after"),
                            task_sha256=task_digest(p,k),result=send["result"]))
        if s["mode"]=="first_frame" and s.get("after") and send["result"]!="reuse":
            batches[-1]["continuation"]=dict(command="anchor", parent=s["after"],
                layout=s.get("still") or s["start"], pose_guide=False,
                next="保留现场的相对位置与状态。换景别先统一环境和机位，必要时用 --window、--mark 推算取景。只用原始外观依据生图。")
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
            "Visual:","- Setting: "+text1(spec.get("setting") or c[0]["setting"]),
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
    lead=["# Script — "+title,""]
    if p.get("treatment"):lead+=["## Treatment","- primary: "+text1(p["treatment"]),""]
    lead+=["## Runtime","- target: "+fmt(cursor)+" s"]
    if any(s.get("lines") for s in p["shots"]):
        lead.append("- mode: "+("locked" if p.get("locked_copy") else "dialogue"))
        if p.get("performance") or p.get("sound"):
            lead+=["","## Performance",text1(p.get("performance") or p.get("sound"))]
    lead+=["","## Beats",""]
    problems=[r["id"]+" "+x for r in check["shots"] if r.get("dialogue") for x in r["dialogue"]["timing"]["holds"]]
    problems.extend(r["id"]+" "+x for r in check["shots"] for x in r.get("prompt_issues",[]))
    if problems:script+=["## Notes"]+["- "+text1(x) for x in problems]
    script_path=save(folder/"SCRIPT.md","\n".join(lead+script))
    board=save(folder/"SCENE_PLAN.md","\n".join(head+body)+"\n")
    save(folder/"BRIEF.md","# "+title+"\n\n"+through+"\n\n"+text1(p["continuity"])+"\n")
    save(folder/"tasks.json",dict(plan_sha256=sha(root/"plan.json"),board_sha256=sha(board),
        script_sha256=sha(script_path),author_sha256=authorship(p),dialogue_holds=problems,evidence=story and story["sha256"],work=batches))
    save(folder/"review.json",check)
    return dict(local_only=True,version=version,scenes=len(seen),panels=len(cards),batches=len(batches),
        images=sum(bool(i["image_task"]) for i in batches),duration_s=fmt(cursor),freeze=check["freeze"],dialogue_holds=problems,
        dialogue_timing={s["id"]:s["dialogue"]["timing"] for s in check["shots"] if s.get("dialogue")})

def compiler(root,k,out,plugin):
    p=voice_context.resolved(root,load(root/"plan.json"))
    row=next((s for s in audit(root/"plan.json",p)["shots"] if s["id"]==k),{})
    insist(row.get("result")=="candidate","先解决镜头待审项。"+"，".join(row.get("hold",[])+row.get("warnings",[])))
    s=next(s for s in p["shots"] if s["id"]==k)
    insist(s["mode"]=="first_frame","本适配器用于单张首帧")
    names=visual.actors(s)
    subject=" ".join([n+" "+p["cast"][n] for n in names]) or s["label"]
    guard=p["continuity"]
    look=visual.local_direction(p,s)
    if look:guard+=" "+look
    lines=[]
    language=s.get("language") or p.get("language")
    for b in row.get("dialogue",{}).get("beats",[]):
        lines.append(dict(id=b["id"],speaker=b["speaker"],priority="critical" if b["key"] else "important",
            line=b["line"],language=language or "the language of the original line",source_evidence=s["label"],
            precondition=b["timing"],subtext=b["subtext"],
            vocal_delivery=b["delivery"],facial_cues=[b["face"]] if b["face"] else (["画外声，画内人物不代说这句"] if b["off"] else []),
            listener_response=b["reaction"],forbidden_readings=b["avoid"],
            **{fld:b[fld] for fld in ("cps","pause_before_s","spoken_s","voice_note","reading") if fld in b}))
    sec=int(s["seconds"])
    insist(sec==float(s["seconds"]),"此适配器的请求时长需为整秒，剪辑时间另计")
    span=min(sec,dialogue.clock(s))
    beats=s.get("beats") or []
    insist(all(0<=float(t)<=span for t,_ in beats),"剧情动作超出入片窗口")
    pacing=dict(mode="real_time",beats=[dict(time_seconds=t,event=e) for t,e in beats]) if beats else {}
    spec=dict(version=1,model=p["model"],duration_seconds=sec,edit_seconds=span,ratio=p["ratio"],resolution=p["resolution"],
        actor_count=len(names),scene_count=1,subject=subject,scene=visual.setting(p,s)+" "+s["label"],
        reference=dict(kind="multi_person" if len(names)>1 else "single_person",usage="i2v_first_frame",role_aware_channel="unknown",
            source_ratio=p["ratio"],framing=s.get("framing","unknown"),has_stickers=False,has_transparency=False,scene_matches_final=True,
            input_ledger={"assets":[dict(id=s["image"],route="direct_input",role="first_frame",verdict="approved",reason=s["checked"],sha256=row["image_sha256"])]}),
        camera=dict(locked=s.get("locked"),full_body=None,lens=s["camera"]),identity=dict(body_locked=True),outfit_changes=[],
        audio=dict(native_audio_required=True,native_dialogue=bool(lines),language=language),
        continuity=dict(mode="strict",anchors=[
            dict(id="action",subject="blocking",priority="critical",visibility="visible",start_state=(s["start"]+" "+row.get("opening","")).strip(),end_state=s["end"],change_policy="declared",change=s["action"]),
            dict(id="guard",subject="continuity",visibility="offscreen_allowed",priority="critical",start_state=guard,change_policy="fixed")]),
        pacing=pacing,narrative=dict(objective=s["label"],required_events=[s["action"],s["end"]]),
        performance=dict(dialogue_beats=lines,**{x:s[x] for x in ("lead_s","tail_s","rehearsal_s") if x in s}),
        hard_constraints=[guard,s.get("sound",p.get("sound","同期原声"))],
        negative_constraints=s.get("negative_constraints",[]),post_note=s.get("post",""),planned_first_frame=s["image"],
        handoff_requirement=s["end"],target_provider="Grok video",dependency=s.get("after"))
    form=visual.appearance(p,s)
    if form:
        spec["identity"]["appearance"]=form
    if dialogue.acting(s):
        spec["performance"]["direction"]=dialogue.acting(s)
    if p.get("provider"):spec["provider"]=p["provider"]
    inp=save(out/(k+".spec.json"),spec)
    dst=out/(k+".audit.json")
    tool=file(plugin/"scripts/compile_prompt.py")
    proc=subprocess.run([sys.executable,"-B",str(tool),"--input",str(inp),"--output",str(dst)],capture_output=True)
    insist(proc.returncode==0,"单镜编译器未通过，查看 spec 和编译器输出。"+proc.stderr.decode("utf8","replace")[-400:])
    result=load(dst)
    if form:
        insist(form in result["prompt_for_mcp"] and form in row["send_prompt"],
               "核对编译器版本和送拍稿，原图外观没有完整传入")
    if dialogue.acting(s):
        insist(result.get("performance_plan",{}).get("direction")==dialogue.acting(s)
               and dialogue.acting(s) in result["prompt_for_mcp"] and dialogue.acting(s) in row["send_prompt"],
               "编译器或实际送拍稿未保留表演提示，先核对编译器版本和正文")
    sent=save(out/(k+".txt"),row["send_prompt"])
    insist(sha(sent)==row["prompt_sha256"],"送审正文不一致")
    result["actual_prompt"]=dict(text=row["send_prompt"],sha256=sha(sent),bytes=sent.stat().st_size,
                                 dialogue=row.get("dialogue"),source="final_prompt" if "final_prompt" in s else "draft")
    save(dst,result,True)
    return dict(risk=result.get("risk"),downgrades=result.get("downgrades"),fingerprint=row["fingerprint"],
                creation_policy=result.get("creation_policy"),prompt_sha256=sha(sent),prompt_file=str(sent))
