"""Offline rehearsal, comparison and decisions. No inference of acting quality or order creation."""
from pathlib import Path
from secrets import SystemRandom
import dialogue
import voice_context
import visual
from project import fingerprint, insist, load, local, lock, media, rev, safeid, save, sha, state, text1


def scope(root, plan, shot):
    """Alternatives change a reading, not the text, actor, identity or stage."""
    omit = {"performance_note", "change", "use_attempt", "checked", "approved_sha256",
            "image_provenance", "image", "visual_review", "input_record", "from_take_sha256", "handoff"}
    fields = ("look","continuity","performance","ratio","sound","language","visual_note","locked_to",
              "route","model","resolution","provider","locked_copy","references")
    names = set(shot.get("people", [])) | {line["who"] for line in shot.get("lines", [])}
    voices = voice_context.effective(root, plan)
    cast = {name:[plan.get("cast",{}).get(name),voices.get(name)] for name in names}
    scene=plan.get("scenes",{}).get(shot.get("scene_id"))
    return fingerprint([state(root)["localId"],{k:plan.get(k) for k in fields},cast,scene,
                        {k:v for k,v in shot.items() if k not in omit}])


def contract(root, plan, shot):
    note = dialogue.acting(shot)
    if note:
        return dict(direction=note,script=scope(root,plan,shot))


def project_order(plan, attempt):
    rows = [o for o in plan.get("orders",[]) if o["attempt"]==safeid(attempt)]
    insist(len(rows)==1, "找不到唯一的回片记录")
    return rows[0]


def rehearsal_state(root, plan, key):
    shot = visual.find(plan,key)
    insist(shot["mode"]!="reuse" and not any(o["shot"]==key and o["state"] in
           ("pending","unknown","retrieved","accepted") for o in plan.get("orders",[])),
           "先处理在途、未验或已采用的版本，不能覆盖成片选择")
    return shot


def rehearse(root, version, key, plays, study=None):
    """Use the actual text compiler; never call the provider even for prices."""
    import slate
    plan = load(root/"plan.json")
    shot = rehearsal_state(root,plan,key)
    original = scope(root,plan,shot)
    insist(isinstance(plays,(list,tuple)) and plays,"至少写一种想试的演法")
    context = None
    if study:
        _,decision = read_decision(root,study)
        context = dict(version=study,observation=decision["observation"],digest=fingerprint(decision))
    choices = []
    for i,note in enumerate(plays,1):
        insist(isinstance(note,str) and note.strip(),"演法不能为空")
        shot["performance_note"] = note
        note = dialogue.acting(shot)
        shot["change"] = note
        result = slate.audit(root/"plan.json",plan)
        row = next(s for s in result["shots"] if s["id"]==key)
        insist(row.get("send_prompt") and not row["prompt_issues"],"表演稿和实际台词冲突，请检查正文")
        insist(not any(c["sha256"]==row["prompt_sha256"] for c in choices),"演法产生了相同的实际请求")
        choices.append(dict(index=i,direction=note,text=row["send_prompt"],sha256=row["prompt_sha256"],
                            seconds=row["seconds"],hold=row["hold"]+row["warnings"]))
    folder=rev(root,"reviews",version)
    doc=dict(shot=key,script=original,choices=choices,study=context,version=version)
    save(folder/"rehearsal.json",doc)
    for choice in choices:
        save(folder/("play-%02d.txt"%choice["index"]),choice["text"])
    return dict(local_only=True,orders=0,folder=str(folder),choices=choices,
                next="先审实际正文。用 use-play 选本次演法，核对分镜、画面和预算后再按原流程送拍。")


def use_play(root, version, index):
    with lock(root):
        folder=local(root,"reviews/"+safeid(version))
        data=load(media(root,folder/"rehearsal.json"))
        insist(data["version"]==version and 1<=index<=len(data["choices"]),"演法序号无效")
        plan=load(root/"plan.json")
        shot=rehearsal_state(root,plan,data["shot"])
        insist(scope(root,plan,shot)==data["script"],"原词、声线或场景有变，重新排练")
        if data["study"]:
            _,review=read_decision(root,data["study"]["version"])
            insist(fingerprint(review)==data["study"]["digest"],"参考复盘已改变")
        choice=data["choices"][index-1]
        previous=shot.get("performance_note")
        shot["performance_note"]=choice["direction"]
        shot["change"]=dialogue.acting(shot)
        import slate
        audit=slate.audit(root/"plan.json",plan)
        row=next(s for s in audit["shots"] if s["id"]==shot["id"])
        insist(row["prompt_sha256"]==choice["sha256"]==sha(media(root,folder/("play-%02d.txt"%index)))
               and row["send_prompt"]==choice["text"],"排练正文已变，请重审")
        save(root/"plan.json",plan,True)
        return dict(shot=shot["id"],previous=previous,direction=choice["direction"],hold=row["hold"],
                    prompt_sha256=row["prompt_sha256"],orders=0,
                    next="重出受影响的分镜和编译稿，实际请求仍须单独核价和核对授权。")


def take_key(root, plan, order):
    shot=visual.find(plan,order["shot"])
    performance=order.get("performance")
    if performance:
        insist(performance["script"]==scope(root,plan,shot),"演出对应的剧本或人物已改变")
    if order.get("image_sha256"):
        insist(shot.get("image") and sha(media(root,shot["image"]))==order["image_sha256"],
               "试镜对应的图片已改变")
    source=media(root,order["file"])
    insist(sha(source)==order["sha256"],"试镜素材已改变")
    return dict(attempt=order["attempt"],shot=order["shot"],request=order.get("request"),
                source=order["sha256"],prompt=order.get("prompt_sha256"),performance=performance)


def edit_key(root, plan, edit, video):
    f=media(root,"edits/"+safeid(edit)+"/timeline.json")
    timeline=load(f)
    insist(timeline.get("cuts"),"成片缺实际剪辑表")
    subjects=[]
    for key in dict.fromkeys(c["id"] for c in timeline["cuts"]):
        shot=visual.find(plan,key)
        chosen=visual.selected(plan,shot)
        insist(all(c["source_sha256"]==chosen["sha256"] for c in timeline["cuts"] if c["id"]==key),
               "成片与选用原片不符")
        subjects.append([key,chosen.get("attempt"),chosen.get("sha256"),contract(root,plan,shot),
                         fingerprint(chosen.get("screening"))])
    return dict(edit=edit,video=sha(media(root,video)),timeline=sha(f),subjects=subjects)


def playback_notes(root, plan, key):
    """Reveal local observations after the blind pass. Captions are not speech onsets."""
    if not key:
        return {}
    if key.get("attempt"):
        order=project_order(plan,key["attempt"])
        beats=(order.get("listening") or {}).get("beats",[])
        cues=[]
        for i,b in enumerate(beats):
            if "start" not in b:
                continue
            label="实听 · "+b["speaker"]+"　"+b.get("heard","")
            if i and b.get("gap_s") is not None:
                gap=b["gap_s"]
                label+="　"+("交叠 " if gap<0 else "间隔 ")+f"{abs(gap):g} 秒"
            cues.append(dict(at=b["start"],label=label))
        return dict(direction=(order.get("performance") or {}).get("direction",""),cues=cues)
    timeline=load(media(root,"edits/"+safeid(key["edit"])+"/timeline.json"))
    fps=timeline["rate"]
    cues=[dict(at=c["start"]/fps,label="切入 · "+c["id"]) for c in timeline["cuts"][1:]]
    cues.extend(dict(at=row[0]/fps,label="字幕 · "+str(row[2])) for row in timeline.get("dialogue",[]))
    return dict(direction="剪点和字幕按剪辑表定位，实际起声请听原片。",cues=sorted(cues,key=lambda c:c["at"]))


def entire(root, name, picture=True):
    from compare_takes import tracks
    src,_,v,_,_=tracks(root,name)
    insist(v or not picture,"需要包含画面的视频")
    return [src.relative_to(root.resolve()).as_posix()]


def screen(root, version, parts=(), attempts=(), edit=None, video=None):
    """Unlabelled screenings of the actual takes or cut, including pauses and reactions."""
    import compare_takes
    plan=load(root/"plan.json")
    insist(not (attempts and edit) and bool(edit)==bool(video),"成片同时给 --edit 和 --video，试镜用 --take")
    entries=[(entire(root,p[0],False) if len(p)==1 else list(p),None,"参考") for p in parts]
    targets=[]
    for name in attempts:
        order=project_order(plan,name)
        insist(order["state"] in {"retrieved","shortlisted","accepted","rejected"},"尚无可看回片")
        key=take_key(root,plan,order)
        targets.append(key)
        entries.append((entire(root,order["file"]),key,"回片 "+name))
    if attempts:
        insist(len(set(attempts))==len(attempts) and len({x["shot"] for x in targets})==1,
               "只比较同镜各条演法，跨镜诊断请用 --part")
    if edit:
        targets=[edit_key(root,plan,edit,video)]
        entries.append((entire(root,video),targets[0],"成片 "+edit))
    insist(entries,"提供 --part、--take 或成片")
    SystemRandom().shuffle(entries)
    result=compare_takes.make(root,version,[e[0] for e in entries],
                              labels=[dict(role=e[2],**playback_notes(root,plan,e[1])) for e in entries],
                               screening=True)
    folder=local(root,"reviews/"+safeid(version))
    clips=load(folder/"measurements.json")
    sources={}
    mapping=[]
    for index,((part,key,label),clip) in enumerate(zip(entries,clips),1):
        path=media(root,part[0]).relative_to(root.resolve()).as_posix()
        if key:
            insist(clip["source_sha256"]==key.get("source",key.get("video")),"对照期间源片有变")
        sources[path]=clip["source_sha256"]
        mapping.append(dict(index=index,label=label,source=path,from_s=clip["start"],to_s=clip["end"]))
    assets={file.name:sha(file) for file in folder.iterdir() if file.is_file()}
    doc=dict(localId=state(root)["localId"],version=version,targets=targets,clips=mapping,sources=sources,assets=assets)
    save(folder/"screen.json",doc)
    result.update(next="先独立听声、静音看动作，再合看并揭晓来源。核对原件，screen-mark 记录判断。")
    return result


def checked(root, version):
    insist(version,"缺整场表演复核，请先 screen、screen-mark，传 --screen 版本号")
    folder=local(root,"reviews/"+safeid(version))
    doc=load(media(root,folder/"screen.json"))
    insist(doc["localId"]==state(root)["localId"] and doc["version"]==version,"试映项目或版本不符")
    for k,v in doc["sources"].items():
        insist(sha(media(root,k))==v,"试映原件已经变化")
    for k,v in doc["assets"].items():
        insist(Path(k).name==k and sha(media(root,folder/k))==v,"试映副本已经变化")
    return folder,doc


def mark(root, version, verdict, observation, attempt=None):
    with lock(root):
        return _mark(root,version,verdict,observation,attempt)


def _mark(root, version, verdict, observation, attempt):
    folder,doc=checked(root,version)
    note=text1(observation)
    insist(isinstance(observation,str) and note.casefold() not in {"ok","通过","是","可用","无","良好","正常","同上","keep","合格"},
           "记下具体看见或听见的表演和取舍")
    insist(verdict in ("study","revise","keep"),"使用 study、revise 或 keep")
    targets=doc["targets"]
    key=None
    if verdict!="study":
        eligible=[t for t in targets if not attempt or t.get("attempt")==attempt]
        insist(len(eligible)==1,"选择一个真实回片编号；只看参考片时用 study")
        key=eligible[0]
        if key.get("attempt"):
            current_plan=load(root/"plan.json")
            order=project_order(current_plan,key["attempt"])
            insist(take_key(root,current_plan,order)==key,"选择的试镜已变化")
            insist(order["state"]!="rejected" or verdict!="keep","已淘汰素材只能作比较")
    else:
        insist(not attempt,"参考分析无需选择订单")
    record=dict(version=version,sheet=fingerprint(doc),target=key,verdict=verdict,observation=note)
    save(folder/"performance.json",record)
    if key:
        save(local(root,"reviews/.acting/"+fingerprint(key)+".json"),
             dict(version=version,verdict=verdict),True)
    return record


def read_decision(root, version):
    folder,doc=checked(root,version)
    choice=load(media(root,folder/"performance.json"))
    insist(choice["sheet"]==fingerprint(doc) and choice["version"]==version,"试映记录不符")
    return doc,choice


def current(root, key, review):
    marker=local(root,"reviews/.acting/"+fingerprint(key)+".json")
    insist(review.get("target")==key and review.get("verdict")=="keep" and review.get("observation"),
           "整场表演未通过或与选用版本不符")
    latest=load(media(root,marker))
    insist(latest["verdict"]=="keep","后续复核要求修改，不能沿用旧结论")


def confirm(root, version, key):
    doc,choice=read_decision(root,version)
    insist(key in doc["targets"],"此次试映未涵盖当前回片或导出版本")
    current(root,key,choice)
    insist(load(media(root,"reviews/.acting/"+fingerprint(key)+".json"))["version"]==version,
           "已有更新的试映结论，选用时关联最新版本")
    return choice


def accepted(root,plan,order):
    proof=order.get("screening") or {}
    key=take_key(root,plan,order)
    shot=visual.find(plan,order["shot"])
    insist(order.get("performance")==contract(root,plan,shot),"选用演法与计划不一致")
    current(root,key,proof)
    folder=local(root,"reviews/"+safeid(proof["version"]))
    doc=load(media(root,folder/"screen.json"))
    insist(doc["localId"]==state(root)["localId"] and key in doc["targets"]
           and fingerprint(doc)==proof["sheet"] and load(media(root,folder/"performance.json"))==proof,
           "整场表演证据已改变")


def options(action):
    q=action("rehearse","version shot")
    q.add_argument("--play",action="append",required=True,help="本镜的一种演法。可重复，离线预排")
    q.add_argument("--from-screen",help="本地参考复盘，观察记录不进入送拍提示")
    action("use-play","version index")
    q=action("screen","version")
    q.add_argument("--part",nargs="+",action="append",default=[],help="参考或上下文文件及起止秒数，可重复")
    q.add_argument("--take",action="append",default=[],help="实际同镜回片号，可重复")
    q.add_argument("--edit")
    q.add_argument("--video")
    q=action("screen-mark","version verdict note")
    q.add_argument("--take",help="多条试镜时指定实际回片号")
