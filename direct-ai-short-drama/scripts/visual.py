"""Local visual continuity checks. Only the viewer can judge creative intent."""
from pathlib import Path
import html
from urllib.parse import quote

from local_media import main_stream, probe, run, streams
from project import fingerprint, insist, load, local, media, rev, safeid, save, sha, state, text1
from dialogue import stage_note


def setting(plan, shot):
    """A complete local setting can replace an incompatible scene-wide default."""
    if "look" in shot:
        return stage_note(shot["look"],"本镜环境")
    return plan.get("look")


def superseded(plan, shot, text):
    """Match a whole stale direction, not substrings in dialogue or new prose."""
    prior = plan.get("look")
    if "look" not in shot or not isinstance(prior,str) or not prior.strip():
        return False
    prior = prior.strip()
    return prior not in setting(plan,shot) and any(line.strip()==prior for line in (text or "").splitlines())


def actors(shot):
    names=shot.get("people",[])
    shown=shot.get("visible",names)
    insist(isinstance(shown,list) and all(n in names for n in shown) and len(set(shown))==len(shown),
           "visible 只列本镜能看到的 people，画外声仍保留在对白里")
    return shown


def material(plan, shot):
    notes=plan.get("material_notes",{})
    insist(isinstance(notes,dict),"material_notes 按角色填写")
    details=[]
    for name in actors(shot):
        if name in notes:
            insist(plan.get("portraits",{}).get(name) and name in plan.get("appearance_notes",{}),
                   "材质说明需配套同一角色的外观和原图")
            details.append(stage_note(name,"角色名")+"，"+stage_note(notes[name],"material_notes"))
    return " ".join(details)


def fresh(plan, shot):
    """Independent opening or anchor with a character material study or a native detail shot."""
    return bool(material(plan,shot) or "detail_frame" in shot)


def appearance(plan, shot):
    notes=plan.get("appearance_notes",{})
    form=" ".join(stage_note(n,"角色名")+"，"+stage_note(notes[n],"原图外观") for n in actors(shot) if n in notes)
    details=material(plan,shot)
    if details:
        return form+" 角色的体积、边缘与表面层次以原图为准，场景风格仅用于环境和光线。"+details+" 动作中保留这些层次，轮廓与背景分开，亮部保留细节。"
    return form


def inputs(root, plan, shot):
    """Choose trusted originals first. Never silently import earlier generated faces."""
    portraits=plan.get("portraits",{})
    refs=[]
    originals=set()
    choices=shot.get("portrait_views",{})
    insist(isinstance(choices,dict),"portrait_views 按出镜者指定已登记的原图视角")
    for name,view in choices.items():
        insist(name in actors(shot) and isinstance(view,str) and
               sum(r["view"]==view for r in portraits.get(name,[]))==1,
               "从出镜者的原图中选择一个名称唯一的 view")
    for name,views in portraits.items():
        for r in views:
            originals.update((r.get("source_sha256"),r["sha256"]))
            if name in actors(shot) and (name not in choices or choices[name]==r["view"]):
                item=picture(root,r["image"],name+"，"+r["view"])
                insist(item["sha256"]==r["sha256"],"单视图与系列原件不一致，请恢复原图")
                refs.append(dict(item,purpose="character"))
    protect=fresh(plan,shot)
    scenes=[]
    if protect:
        from anchors import _pixels
        for ref in plan.get("references",[]):
            if ref.get("purpose")=="scene":
                path=media(root,ref["image"])
                digest=sha(path)
                insist(ref.get("sha256",digest)==digest,"场景参考已变，请更新环境描述和分镜")
                scenes.append(_pixels(path,digest))
    rendered={s.get("approved_sha256") for s in plan.get("shots",[])}
    for r in plan.get("references",[]):
        kind=r.get("purpose")
        insist(kind in (None,"character","scene","prop"),"核对参考图用途")
        if protect:
            insist(kind,"独立首帧请标明每张参考图的用途")
            if kind=="scene":
                continue  # Carry the environment as text only, even when a past cast is visible.
        if kind=="character" and r["role"] not in actors(shot):
            continue
        item=picture(root,r["image"],r["role"])
        if "sha256" in r:
            insist(item["sha256"]==r["sha256"],"参考图在指定后发生了变化")
        if item["sha256"] in originals:
            continue
        if protect:
            insist(item["sha256"] not in rendered and
                   (not scenes or _pixels(media(root,item["file"]),item["sha256"]) not in scenes),
                   "已有镜头只用于描述环境和动作，另备独立角色或道具原图")
        if portraits:
            insist(kind, "有系列原图时，请说明额外图片用于场景、道具或其他角色")
            if kind=="character":
                insist(r["role"] not in portraits and item["sha256"] not in rendered,
                       "系列角色的外观由原图确定，其他镜头只能参考场景或动作")
        if kind:
            item["purpose"]=kind
        refs.append(item)
    return refs


def reference_note(i, ref):
    title=ref.get("label") or ref.get("role")
    if ref.get("purpose")=="scene":
        return f"图{i}仅供环境、机位与光线参考，{title}。忽略其中的角色外观。"
    if ref.get("purpose")=="prop":
        return f"图{i}只参考道具，{title}。"
    if ref.get("purpose")=="character":
        return f"图{i}是角色原图，{title}。同名各图是同一个角色。"
    return f"图{i}是外观依据，{title}。"


def source_priority():
    return "按角色原图保留年龄感、轮廓比例和材质的细节尺度。环境风格只作用于场景与光线，姿态、表情和服装随剧情变化，保留可辨识的外形。"


def local_direction(plan, shot):
    note = shot.get("visual_note", plan.get("visual_note", ""))
    extra=""
    if "detail_frame" in shot:
        extra="按本镜机位直接构成原生近景，预留动作空间。"+stage_note(shot["detail_frame"],"detail_frame")
    if note == "":
        return extra
    try:
        return " ".join(filter(None,[stage_note(note, "visual_note"),extra]))
    except ValueError:
        raise ValueError("visual_note 只写一行画面意图，参考文件和凭据留在本地") from None


def direction(plan, shot):
    return " ".join(filter(None,[appearance(plan,shot),local_direction(plan,shot)]))


def needed(plan, shot):
    return bool("look" in shot or shot.get("after") or any(s.get("after")==shot["id"] for s in plan["shots"])
                or plan.get("references") or any(n in plan.get("portraits",{}) for n in actors(shot)) or direction(plan, shot)
                or shot.get("input_record") or shot.get("visual_review"))


def find(plan, key):
    shots = [s for s in plan["shots"] if s["id"] == key]
    insist(len(shots) == 1, "找不到唯一的镜头 " + str(key))
    return shots[0]


def selected(plan, shot):
    chosen = shot.get("use_attempt")
    entries = [o for o in plan.get("orders", []) if o["shot"] == shot["id"]
               and o["state"] == "accepted" and (not chosen or o["attempt"] == chosen)]
    if not entries and shot["mode"] == "reuse" and not chosen:
        return shot
    insist(len(entries) == 1, "先确定已验收的原片版本 " + shot["id"])
    return entries[0]


def interval(take, start, stop):
    span = (take.get("visual_review") or {}).get("use")
    if span:
        insist(span[0] <= start < stop <= span[1], "超出看画通过区间，请换帧、改剪点或重新建立首帧")


def asset(root, path, title):
    f = media(root, path)
    return dict(file=f.relative_to(root.resolve()).as_posix(), sha256=sha(f), label=text1(title))


def picture(root, path, title):
    f = media(root, path)
    insist(f.suffix.lower() in {".png",".jpg",".jpeg",".webp",".avif",".bmp"}, "参考须为本地静帧图片")
    return asset(root, f, title)


def context(root, plan, shot):
    # The preceding image carries the pose. It cannot replace the original visual reference.
    from series import visual_plan
    plan=visual_plan(root,plan)
    refs=inputs(root,plan,shot)
    protect=fresh(plan,shot)
    pinned=bool(protect or plan.get("portraits") or any("purpose" in r for r in refs))
    insist(type(shot.get("scene_anchor",False)) is bool,"scene_anchor 请用布尔值")
    head, seen = shot, set()
    while head.get("after"):
        insist(head["id"] not in seen, "镜头依赖循环")
        seen.add(head["id"])
        head = find(plan, head["after"])
    if not protect and head is not shot and head.get("image") and (not pinned or shot.get("scene_anchor")):
        anchor = picture(root, head["image"], "本段最初首帧 " + head["id"])
        insist(anchor["sha256"] == head.get("approved_sha256", anchor["sha256"]), "原始首帧已改变")
        if pinned or shot.get("scene_anchor"):
            anchor["purpose"]="scene"
        if not any(r["sha256"]==anchor["sha256"] for r in refs):
            refs.append(anchor)
    if head is not shot and not refs and not pinned:
        original = selected(plan, head)
        anchor = asset(root, original["file"], "本段最初素材 " + head["id"])
        insist(anchor["sha256"] == original["sha256"], "本段最初素材已改变")
        anchor["frame"] = ((original.get("visual_review") or {}).get("use") or [0])[0]
        refs.append(anchor)
    design=[setting(plan,shot), plan.get("continuity"), shot.get("start"),
            shot.get("action"), shot.get("end"),
            [plan.get("cast", {}).get(p) for p in shot.get("people", [])]]
    if "look" in shot or pinned:
        design.append(shot.get("camera"))
    if pinned:
        design.extend([actors(shot),shot.get("still")])
    return dict(shot=shot["id"], refs=refs, note=direction(plan, shot),design=fingerprint(design))


def candidate(root, plan, shot, image, frame=None, join=None):
    data = context(root, plan, shot)
    target = picture(root, image, "本镜候选首帧")
    data.update(kind="still", image=target)
    if shot.get("after"):
        insist(type(frame) is int and frame >= 0, "续拍请给实际 --frame")
        parent = selected(plan, find(plan, shot["after"]))
        interval(parent, frame, frame+1)
        src = picture(root, join or image, "上游动作依据")
        origin = load(media(root, Path(src["file"]).with_suffix(".origin.json")))
        insist(origin["frame"] == frame and origin["from_take_sha256"] == parent["sha256"]
               and origin["image_sha256"] == src["sha256"]
               and sha(media(root, parent["file"])) == parent["sha256"], "上游实帧、帧号或来源已改变")
        if join:
            insist(src["sha256"] != target["sha256"] and not media(root, image).with_suffix(".origin.json").exists(),
                   "重建图须与动作依据分开，原始抽帧只供对照")
        data.update(parent=shot["after"], parent_sha256=parent["sha256"], frame=frame,
                    origin=src, rebuilt=bool(join))
        if join:
            import anchors
            evidence, opening = anchors.binding(root, plan, shot, data)
            if evidence:
                data["anchor"] = evidence
            if opening:
                data["opening"] = opening
    else:
        insist(frame is None and not join, "只有衔接镜头使用 --frame 或 --join")
    return data


def input_id(root, plan, shot, *, new_order=False):
    return fingerprint(checked_input(root,plan,shot,new_order=new_order))


def checked_input(root, plan, shot, *, new_order=False):
    if shot["mode"] != "first_frame":
        return context(root, plan, shot)
    proof = shot.get("visual_review")
    record = proof or shot.get("input_record") or {}
    frame, join = record.get("frame"), record.get("join")
    data = candidate(root, plan, shot, shot["image"], frame, join)
    if new_order:
        import anchors
        anchors.require(shot, data)
        import still
        still.require_fresh(root,plan,shot,data)
    insist(record.get("binding") == fingerprint(data), "首帧或原始依据有变，重新核实并 approve")
    if proof:
        insist(proof.get("verdict") == "keep" and proof.get("observation"), "核对实际画面记录")
        check_record(root, proof, data)
    else:
        check_drift(root, record)
    return data


def take_data(root, plan, order):
    shot = find(plan, order["shot"])
    take = asset(root, order["file"], "回片 " + order["attempt"])
    insist(take["sha256"] == order["sha256"], "回片内容已改变")
    data = context(root, plan, shot)
    if shot.get("image"):
        image = picture(root, shot["image"], "实际输入首帧")
        insist(image["sha256"] == order.get("image_sha256", image["sha256"]), "回片对应的首帧已改变")
        data.update(image=image)
    if order.get("visual_input"):
        insist(order["visual_input"] == input_id(root, plan, shot), "送拍后外观依据已改变，请复核原订单")
    return dict(data, kind="take", take=take, attempt=order["attempt"], request=order.get("request"))


def valid_take(root, plan, order):
    proof = order.get("visual_review") or {}
    data = take_data(root, plan, order)
    if not proof:
        insist(order.get("take_binding")==fingerprint(data), "回片与输入不匹配，请复核")
        check_drift(root, {"binding":order["take_binding"]})
        return
    insist(proof.get("verdict") == "keep" and proof.get("binding") == fingerprint(data),
           "回片缺少匹配的画面验收记录")
    check_record(root, proof, data)


def check_record(root, proof, data):
    version = safeid(proof["version"])
    folder = local(root, "reviews/" + version)
    doc = load(media(root, folder/"visual.json"))
    insist(doc["localId"] == state(root)["localId"] and doc["version"] == version
           and doc["data"] == data and fingerprint(doc) == proof["sheet"]
           and load(media(root, folder/"decision.json")) == proof, "看画记录或采用区间已改变，请复核")
    check_drift(root, proof)


def check_drift(root, proof):
    status = local(root,"reviews/.visual/"+proof["binding"]+".json")
    if status.exists():
        latest = load(status)
        insist(latest["verdict"]=="keep" and latest["use"]==proof.get("use"),
               "该画面复看后已标为偏离或变更采用区间，请复核最新版本")


def edit_data(root, plan, edit, video):
    name = "edits/" + safeid(edit) + "/timeline.json"
    timeline = load(media(root, name))
    cuts = []
    for row in timeline["cuts"]:
        s = find(plan, row["id"])
        src = selected(plan, s)
        interval(src, row["source_in"], row["source_out"])
        take = asset(root, src["file"], "入剪原片 " + s["id"])
        insist(take["sha256"] == row["source_sha256"] == src["sha256"], "时间线与选用回片不符")
        if src.get("visual_input") or src.get("visual_review"):
            valid_take(root, plan, src)
        item = dict(context(root, plan, s), take=take, cut=row)
        if s.get("image"):
            item["image"] = picture(root, s["image"], "本镜首帧")
        cuts.append(item)
    insist(cuts and timeline["frames"]>0, "没有入剪画面")
    cursor=0
    for item in cuts:
        c=item["cut"]
        insist(cursor==c["start"]<c["stop"] and 0<=c["source_in"]<c["source_out"], "时间线区间有误")
        cursor=c["stop"]
    insist(cursor==timeline["frames"], "时间线帧数有误")
    return dict(kind="edit", edit=edit, timeline=fingerprint(timeline), cuts=cuts,
                video=asset(root, video, "实际导出"), frames=timeline["frames"])


def count(path):
    track = main_stream(streams(path), "video")
    insist(track, "回片无画面")
    frames = track.get("nb_frames")
    if not str(frames).isdigit():
        frames = probe(path, "-count_frames", "-select_streams", "v:0",
                       "-show_entries", "stream=nb_read_frames")["streams"][0]["nb_read_frames"]
    insist(str(frames).isdigit() and int(frames)>0, "无法确认帧数")
    return int(frames)

def panels(data, frames):
    def group(c):
        links = list(c["refs"])
        if c.get("rebuilt"):
            links.append(c["origin"])
        if c.get("image"):
            links.append(c["image"])
        return links

    if data["kind"] != "edit":
        links = group(data)
        if data.get("take"):
            links += [dict(data["take"], frame=i) for i in frames]
        return [(data["shot"], data["note"], links)]
    rows = []
    for c in data["cuts"]:
        r = c["cut"]
        n, m = r["stop"] - r["start"], r["source_out"] - r["source_in"]
        links = group(c)
        for i in frames:
            if r["start"] <= i < r["stop"]:
                src = r["source_in"] + ((i-r["start"])*m // n)
                links.extend([dict(c["take"], frame=src, approx=m!=n and m!=1),
                              dict(data["video"], frame=i)])
        rows.append((c["shot"], c["note"], links))
    return rows


def sample_frames(data, root, extra):
    if data["kind"] == "still":
        insist(not extra, "抽查帧号只用于回片或成片")
        return [], 1
    if data["kind"] == "take":
        total = count(media(root, data["take"]["file"]))
        ranges = [(0,total)]
    else:
        total = data["frames"]
        insist(count(media(root,data["video"]["file"])) == total, "导出帧数与时间线不符")
        ranges = [(c["cut"]["start"],c["cut"]["stop"]) for c in data["cuts"]]
    frames = set(extra)
    for a,b in ranges:
        frames.update([a, (a+b)//2, b-1])
    insist(frames and min(frames)>=0 and max(frames)<total, "抽帧范围有误")
    return sorted(frames), total


def extract(root, folder, rows):
    # Decode once per file. All samples are native-size, unretouched PNGs.
    jobs, sources = {}, {}
    for _,_,links in rows:
        for a in links:
            sources[a["file"]] = a["sha256"]
            if "frame" in a:
                jobs.setdefault(a["file"],set()).add(a["frame"])
    files = {}
    for index,(name,ns) in enumerate(jobs.items()):
        path = media(root, name)
        pattern = "v%d-"%index
        select = "+".join("eq(n\\,%d)"%i for i in sorted(ns))
        run("ffmpeg","-v","error","-nostdin","-xerror","-protocol_whitelist","file,pipe",
            "-i",path,"-map","0:V:0","-vf","select="+select,"-fps_mode","passthrough",
            "-frames:v",len(ns),"-threads",1,"-n",folder/(pattern+"%05d.png"))
        for j,i in enumerate(sorted(ns),1):
            f = folder/(pattern+"%05d.png"%j)
            files[(name,i)] = f.relative_to(root.resolve()).as_posix()
            sources[files[(name,i)]]=sha(f)
    for name,digest in sources.items():
        insist(sha(media(root,name)) == digest, "抽帧过程中素材有变")
    return files, sources


def make(root, args):
    root = root.resolve()
    plan = load(root/"plan.json")
    if args.shot:
        insist(args.image and not args.video, "请给 --image 候选图")
        data = candidate(root,plan,find(plan,args.shot),args.image,args.frame,args.join)
    else:
        insist(not args.image and not args.join and args.frame is None,"当前对象无需首帧参数")
        if args.take:
            order = next((o for o in plan["orders"] if o["attempt"] == args.take),None)
            insist(order and order["state"] in ("retrieved","shortlisted","accepted","rejected") and not args.video,
                   "先取回对应订单，或核对回片编号")
            data = take_data(root,plan,order)
        else:
            insist(args.video,"成片需指定 --video")
            data = edit_data(root,plan,args.edit,args.video)
    frames,total = sample_frames(data,root,args.at or [])
    pairs = panels(data,frames)
    folder = rev(root,"reviews",args.version)
    files, sources = extract(root,folder,pairs)
    page = ["""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>画面对照</title><style>
body{background:#151a1c;color:#f7f2e9;font:16px/1.6 system-ui;margin:3vw}p{max-width:60em}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr));gap:15px}
a{color:#f6cf8b;text-decoration:none;background:#21292b;padding:12px;overflow-wrap:anywhere}
img{display:block;width:100%;height:clamp(200px,30vw,400px);object-fit:contain;background:#0d1113}
a:hover{outline:1px solid}h2{margin-bottom:0}small{color:#bee6d3}
</style><h1>画面对照</h1><p>点击原图放大，按相近主体大小比较。以原始参考为准，区分预期变化和偏差。抽帧仅作定位，运动和遮挡处回看相邻帧。帧号从零起，≈ 表示变帧率或重采样的近似位置。</p>"""]
    for shot,note,links in pairs:
        page.append("<h2>"+html.escape(shot)+"</h2><p>"+html.escape(note)+"</p><main>")
        for a in links:
            name = files.get((a["file"],a.get("frame")),a["file"])
            src = "../../"+quote(name,safe="/")
            mark = (" · "+("≈" if a.get("approx") else "")+"f"+str(a["frame"])) if "frame" in a else ""
            label = html.escape(a["label"]+mark)
            page.append(f'<a href="{src}" target="_blank" rel="noopener"><img alt="{label}" src="{src}">{label}<br><small>{html.escape(name)}</small></a>')
        page.append("</main>")
    path=save(folder/"index.html","\n".join(page)+"</html>")
    sources[path.relative_to(root).as_posix()]=sha(path)
    doc=dict(version=args.version,localId=state(root)["localId"],data=data,frames=frames,
             total=total,sources=sources)
    save(folder/"visual.json",doc)
    return dict(page=str(path),kind=data["kind"],frames=frames,
                next="看图并回看动作，执行 visual-mark 记录本次观察。抽样不代表自动通过。")


def read_sheet(root, version):
    insist(version, "缺画面对照，请先 visual 和 visual-mark，传 --visual 版本号")
    folder = local(root,"reviews/"+safeid(version))
    doc=load(media(root,folder/"visual.json"))
    insist(doc["localId"]==state(root)["localId"] and doc["version"]==version,"画面对照项目或版本不符")
    for path,digest in doc["sources"].items():
        insist(sha(media(root,path))==digest, "画面对照素材已改变，请重看")
    return folder,doc


def mark(root, version, verdict, note, use=None):
    folder,doc=read_sheet(root,version)
    data=doc["data"]
    insist(verdict in ("keep","drift"),"请说明保留或偏离")
    observation=text1(note)
    insist(observation.casefold() not in {"ok","通过","正常","一致","无","同上","可用","已看","yes","pass"},
           "写具体看到的差异或相符之处")
    if use is not None:
        insist(data["kind"]=="take" and verdict=="keep" and len(use)==2 and
               0<=use[0]<use[1]<=doc["total"] and use[0] in doc["frames"] and use[1]-1 in doc["frames"],
               "部分采用只限回片，请用 --at 补看实际采用区间的首帧及末帧，出帧不含")
    record=dict(version=version,binding=fingerprint(data),sheet=fingerprint(doc),verdict=verdict,observation=observation)
    if use:record["use"]=list(use)
    if data.get("parent"):
        record["frame"]=data["frame"]
        if data["rebuilt"]:record["join"]=data["origin"]["file"]
    save(folder/"decision.json",record)
    # A later negative review must also stop reuse of an earlier approval of the same content.
    status=local(root,"reviews/.visual/"+record["binding"]+".json")
    save(status,dict(version=version,verdict=verdict,use=record.get("use")),True)
    return record


def confirm(root, version, expected):
    folder,doc=read_sheet(root,version)
    decision=load(media(root,folder/"decision.json"))
    insist(doc["data"]==expected and decision["sheet"]==fingerprint(doc)
           and decision["binding"]==fingerprint(expected) and decision["version"]==version,
           "画面对照对象已改变，请重新检查对应版本")
    insist(decision["verdict"]=="keep" and text1(decision["observation"]),
           "画面已判偏离，选另一帧、重建或改剪后复核")
    check_drift(root, decision)
    return decision


def rebuild(root, version, output):
    """Prepare a local image task for a rejected candidate. Never submit it."""
    folder, doc=read_sheet(root, version)
    decision=load(media(root,folder/"decision.json"))
    data=doc["data"]
    insist(data["kind"]=="still" and decision["verdict"]=="drift"
           and decision["sheet"]==fingerprint(doc) and decision["binding"]==fingerprint(data)
           and decision["version"]==version, "仅为已判偏离的首帧整理重建依据")
    status=load(media(root,"reviews/.visual/"+decision["binding"]+".json"))
    insist(status["version"]==version, "先看该画面的最新复核")
    plan=load(root/"plan.json")
    shot=find(plan,data["shot"])
    origin=data.get("origin")
    join=origin["file"] if data.get("rebuilt") else None
    current=candidate(root,plan,shot,data["image"]["file"],data.get("frame"),join)
    insist(current==data, "重建依据已变，请重新核图")
    if origin:
        import anchors
        previous = load(anchors.manifest(root,data["image"]["file"])) if data.get("anchor") else {}
        framing = previous.get("framing") or {}
        task = anchors.prepare(root, shot["id"], data["frame"], output, join=origin["file"],
                               layout=previous.get("layout"), guide=previous.get("guide",False),
                               window=framing.get("window"), marks=framing.get("marks"),
                               correction="需要纠正的偏差。"+decision["observation"])
        return dict(task, source_review=version)
    dst=local(root,"stills/"+safeid(output)+".png")
    insist(not dst.exists() and not dst.with_suffix(".origin.json").exists(), "请用新的首帧文件名")
    refs=[]
    notes=[]
    for ref in data["refs"]:
        if "frame" in ref:
            # For a chain beginning in footage, use the sampled still, never the video as image input.
            ref=dict(ref,file=next(k for k in doc["sources"] if k.startswith("reviews/"+version+"/v0-")))
        refs.append(str(media(root,ref["file"])))
        notes.append(f'第{len(refs)}张是外观依据，{ref["label"]}。以原始参考决定主体特征，以场景原图核对环境。')
    roles=[text1(name)+"，"+text1(plan["cast"][name]) for name in shot.get("people",[])]
    notes.extend(["重建一张 "+plan["ratio"]+" 的开场画面，保留必要的动作余量，输出单一场景。",
                  *roles,setting(plan,shot),plan.get("continuity"),shot.get("camera"),
                  shot.get("still") or shot.get("start"),data["note"],
                  "需要纠正的偏差。"+decision["observation"]])
    prompt="\n".join(stage_note(text1(v),"重建说明") for v in notes if v)
    params=dict(prompt=prompt,transparent_background=False)
    if refs:
        params["referenced_image_paths"]=refs
    return dict(input=params,destination=str(dst),source_review=version,
                verify=dict(shot=shot["id"],image=dst.relative_to(root.resolve()).as_posix(),
                            frame=data.get("frame"),join=origin and origin["file"]),
                pending_or_kept=any(o["shot"]==shot["id"] and o["state"] in
                     ("accepted","retrieved","shortlisted","pending","unknown") for o in plan.get("orders",[])),
                next="只整理了本机重建草稿。核对原单、参考图权限和实际要求，生成后另做画面对照。")


def options(action):
    action("visual-rebuild","version output")
    check=action("visual","version")
    mode=check.add_mutually_exclusive_group(required=True)
    for name in ("shot","take","edit"):
        mode.add_argument("--"+name)
    for name in ("image","join","video"):
        check.add_argument("--"+name)
    check.add_argument("--frame",type=int)
    check.add_argument("--at",type=int,nargs="+",help="附加原片或导出帧号，从零起")
    mark_cmd=action("visual-mark","version verdict note")
    mark_cmd.add_argument("--use",nargs=2,type=int,metavar=("IN","OUT"),help="可采用原片区间，出帧不含")
