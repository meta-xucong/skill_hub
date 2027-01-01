"""Build a reference-first still request before any continuation is priced.

The returned arguments are local, not an API call. The record describes the
input contract; it cannot attest that a provider followed an instruction.
"""
from functools import lru_cache
from pathlib import Path

from dialogue import stage_note
from local_media import run, ratio, streams, main_stream
from project import fingerprint, insist, load, local, media, safeid, save, sha, text1


def in_motion(prompt):
    note = "连续画面要求，不念出。随动作保留首帧的轮廓层次、材质与表面细节，接触变化限于接触处，遮挡解除后恢复原有质感。剧情指定的变化照常发生。"
    return prompt if note in prompt else note + "\n" + prompt


def active(shot):
    return shot["mode"] == "first_frame" and bool(shot.get("after"))


def manifest(root, image):
    return local(root, Path(image).with_suffix(".anchor.json"))


def _context(plan, shot, pose):
    return fingerprint([plan["ratio"], shot.get("camera"), shot.get("still"),
                        pose["shot"], pose["design"], pose["note"], pose["refs"],
                        pose["parent"], pose["parent_sha256"], pose["frame"], pose["origin"]])


def _box(values, width, height):
    insist(isinstance(values,(list,tuple)) and len(values)==4 and
           all(type(i) is int or (isinstance(i,str) and i.isascii() and i.isdecimal()) for i in values),
           "左、上、宽、高须为整数像素")
    x,y,w,h = map(int,values)
    insist(x>=0 and y>=0 and w>0 and h>0 and x+w<=width and y+h<=height,
           f"矩形超出动作图 {width}×{height} 或没有面积")
    return [x,y,w,h]


def compose(root, pose, aspect, window=None, marks=None):
    """Project a few supplied rectangles. Only valid for same-axis crops."""
    if marks is None:
        marks=[]
    insist(isinstance(marks,(list,tuple)), "请逐个给出空间参照")
    if window is None and not marks:
        return {}
    track=main_stream(streams(media(root,pose["origin"]["file"])),"video")
    insist(track and track.get("sample_aspect_ratio") in (None,"N/A","1:1"),"请用方形像素的动作图")
    w,h=track["width"],track["height"]
    x,y,cw,ch=rect=_box(window if window is not None else [0,0,w,h],w,h)
    insist(abs(cw/ch/float(ratio(aspect))-1)<=.01,"取景与输出画幅不符，请在动作图上按本片比例选框")
    def pct(a,b):
        return f"{100*a/b:.1f}%"
    names=set()
    boxes=[]
    positions=[]
    for mark in marks:
        insist(isinstance(mark,(list,tuple)) and len(mark)==5,"给出名称和该物体在动作图上的左、上、宽、高")
        label=stage_note(mark[0],"位置名称")
        insist(label not in names,"请区分同名位置")
        names.add(label)
        ax,ay,aw,ah=box=_box(mark[1:],w,h)
        boxes.append([label,*box])
        left,right=max(x,ax)-x,min(x+cw,ax+aw)-x
        top,bottom=max(y,ay)-y,min(y+ch,ay+ah)-y
        if left>=right or top>=bottom:
            positions.append(f"{label}在画外，留在原位")
        else:
            part="仅露出部分" if (right-left,bottom-top)!=(aw,ah) else ""
            positions.append(f"{label}{part}横向{pct(left,cw)}至{pct(right,cw)}、纵向{pct(top,ch)}至{pct(bottom,ch)}")
    opening="开场画面以左上为原点。" + "。".join(positions)+"。" if positions else "开场沿用已构好的首帧范围。"
    if rect != [0,0,w,h]:
        view=f"沿原视轴收紧取景，取原画横向{pct(x,w)}至{pct(x+cw,w)}、纵向{pct(y,h)}至{pct(y+ch,h)}。"
    else:
        view="延续原画范围。"
    return dict(size=[w,h],window=rect,marks=boxes,view=view,opening=opening)


def _recipe(plan, shot, pose, layout, guide, correction, framing=None):
    from visual import setting, actors, reference_note, source_priority
    intent = stage_note(text1(layout), "开场动作")
    refs = pose["refs"]
    insist(refs, "先指定原始外观依据或场景首图")
    notes = [f"生成一张 {plan['ratio']} 的连续场景首帧，保持原始参考中的形体、比例、色块和表面细节。"]
    for i, ref in enumerate(refs, 1):
        notes.append(reference_note(i,ref))
    if any(r.get("purpose")=="character" for r in refs):
        notes.extend([source_priority(),pose["note"]])
    if guide:
        notes.append(f"最后的图{len(refs)+1}仅用于衔接动作、机位和空间位置。材质、纹理与颜色取自前面的原始参考。")
    notes += [setting(plan,shot), plan.get("continuity"), shot.get("camera")]
    # None retains the exact prompt for existing v1 receipts.
    if framing is not None:
        notes.append("按本镜机位取景，场景参考提供环境与光线。沿用动作发生时的相对位置、遮挡和使用痕迹。按新视角处理遮挡，不为展示道具而把画外物件搬回画内。")
        if framing:
            # The original pose is local by default. Its coordinates would refer to
            # a different picture (e.g. a character sheet) without a pose guide.
            if guide:
                notes.append(framing["view"])
            elif framing["window"][2:] != framing["size"]:
                w=framing["size"][0]
                cw=framing["window"][2]
                notes.append(f"沿原视轴直接切到更紧的景别，主体相对上镜约放大{w/cw:.2f}倍，按本镜画框构图。")
            notes += [framing["opening"],"位置只用于构图，画面上不印数字或框线。"]
    notes += [n+"，"+plan["cast"][n] for n in actors(shot)]
    notes += [pose["note"] if pose["note"] not in notes else None, "按原图保留可辨识的细节尺度、柔硬边缘与明暗过渡。只改变开场姿势、表情和已说明的场景状态。", "这一刻的动作和道具位置。"+intent, correction,
              "保留下一动作所需的空间。单一画面，无参考板、标注或字幕。"]
    return "\n".join(stage_note(text1(v), "首帧说明") for v in notes if v)


def prepare(root, key, frame, output, *, layout=None, guide=False, join=None, correction=None, window=None, marks=None):
    """Use the verified frame for blocking only. No inherited pixels by default."""
    import source, visual, series
    plan = series.visual_plan(root,load(root/"plan.json"))
    shot = visual.find(plan, key)
    insist(active(shot), "只对依赖上游动作的图生视频镜头准备接戏首帧")
    insist(not any(o["shot"] == key and o["state"] in
                   ("pending", "unknown", "retrieved", "shortlisted", "accepted")
                   for o in plan.get("orders", [])), "本镜已有未决或保留回片，先处理原单")
    layout = layout or shot.get("still") or shot["start"]
    insist(not any(visual.superseded(plan,shot,v) for v in (layout,shot.get("final_prompt"),shot.get("start"))),
           "开场或送拍稿仍含旧环境整行，先统一取景")
    name = safeid(output)
    dest = f"stills/{name}.png"
    path = local(root, dest)
    meta = manifest(root, dest)
    insist(not any(f.exists() for f in (path, meta, path.with_suffix(".origin.json"))),
           "请给新的首帧文件名，保留旧素材")
    parent = visual.selected(plan, visual.find(plan, shot["after"]))
    insist(type(frame) is int and frame >= 0, "指定有效的上游帧")
    visual.interval(parent, frame, frame+1)
    if not join:
        join = f"stills/{name}-pose.png"
        source.take_frame(media(root, parent["file"]), frame, local(root, join))
    pose = visual.candidate(root, plan, shot, join, frame)
    framing = compose(root,pose,plan["ratio"],window,marks)
    refs = []
    pose_key = _pixels(media(root, join), pose["origin"]["sha256"])
    for ref in pose["refs"]:
        f = media(root, ref["file"])
        if "frame" in ref:
            # A chain beginning with an approved clip may only have a video as anchor.
            output_frame = local(root, f"stills/{name}-start.png")
            source.take_frame(f, ref["frame"], output_frame)
            f = output_frame
        else:
            insist(not f.with_suffix(".origin.json").exists(), "请提供独立外观依据，不要把动作帧当作原图")
        insist(_pixels(f,sha(f)) != pose_key, "请提供独立外观依据，不要把动作帧当作原图")
        refs.append(dict(file=f.relative_to(root.resolve()).as_posix(), sha256=sha(f)))
    # Do not suggest a paid still for a stale or unapproved upstream take.
    from slate import audit
    parent_row = next(row for row in audit(root/"plan.json")["shots"] if row["id"] == shot["after"])
    insist(parent_row["result"] == "reuse" and parent_row.get("take_sha256") == pose["parent_sha256"],
           "先处理上游回片或原始依据的变更")
    prompt = _recipe(plan, shot, pose, layout, guide, correction, framing)
    record = dict(schema=2, framing=framing, shot=key, output=dest, source=_context(plan,shot,pose),
                  references=refs, pose=pose["origin"]["file"], frame=frame,
                  layout=layout, guide=guide, correction=correction, prompt=prompt)
    save(meta, record)
    files = [str(media(root,r["file"])) for r in refs]
    if guide:
        files.append(str(media(root,record["pose"])))
    return dict(input=dict(prompt=prompt, referenced_image_paths=files, transparent_background=False),
                destination=str(path), verify=dict(shot=key, image=dest, frame=frame, join=record["pose"]),
                pending_or_kept=False, record=meta.relative_to(root.resolve()).as_posix(),
                next="用原始依据生图，输出到新路径。核对单幅首帧后送拍，不得把动作帧直接提交给视频接口。")


@lru_cache(maxsize=128)
def _pixels(path, digest):
    # Ignore container metadata and compression differences. No aesthetic threshold.
    raw,_ = run("ffmpeg", "-v", "error", "-nostdin", "-protocol_whitelist", "file,pipe",
                "-i", path, "-map", "0:V:0", "-frames:v", 1, "-pix_fmt", "rgb24",
                "-f", "hash", "-hash", "sha256", "pipe:1")
    insist(raw.strip(), "未取得画面像素")
    return raw.strip()


def binding(root, plan, shot, data):
    """Check the planned inputs and the actual candidate together on every send."""
    target = data["image"]
    path = manifest(root, target["file"])
    if not path.exists():
        return None, ""  # archive reads and diagnostics only, see require()
    a = load(path)
    insist(isinstance(a,dict) and type(a.get("schema")) is int and a["schema"] in (1,2) and a.get("shot")==shot["id"]
           and a.get("output")==target["file"] and a.get("pose")==data["origin"]["file"]
           and a.get("frame")==data["frame"] and a.get("source")==_context(plan,shot,data),
           "接戏任务与动作、场景或原始外观依据不匹配")
    refs = a.get("references")
    insist(isinstance(refs,list) and refs and len(refs)==len(data["refs"])
           and type(a.get("guide")) is bool, "缺少原始外观依据")
    framing=a.get("framing")
    if a["schema"]==2:
        insist(isinstance(framing,dict) and framing==compose(root,data,plan["ratio"],framing.get("window"),framing.get("marks")),
               "接戏取景或物件位置已变")
    else:
        insist("framing" not in a,"旧版记录不支持取景字段")
    insist(a.get("prompt")==_recipe(plan,shot,data,a.get("layout"),a["guide"],a.get("correction"),framing),
           "接戏首帧的生成要求已变")
    for ref, expected in zip(refs,data["refs"]):
        insist(isinstance(ref,dict) and isinstance(ref.get("file"),str), "参考记录损坏")
        actual = media(root,ref["file"])
        insist(sha(actual)==ref.get("sha256"), "首帧任务参考已变")
        if "frame" in expected:
            origin = load(media(root, actual.with_suffix(".origin.json")))
            insist(origin["image_sha256"]==ref["sha256"] and origin["frame"]==expected["frame"]
                   and origin["from_take_sha256"]==expected["sha256"], "起始参考抽帧不一致")
        else:
            insist(not actual.with_suffix(".origin.json").exists()
                   and all(ref.get(k)==expected[k] for k in ("sha256","file")), "角色或场景参考被替换")
    def pixels(entry):
        return _pixels(media(root,entry["file"]),entry["sha256"])
    out = pixels(target)
    pose_key = pixels(data["origin"])
    insist(all(pixels(x) != pose_key for x in refs), "动作帧混入原始依据")
    insist(out != pose_key, "重新编码的上游实帧不能代替重建首帧")
    insist(all(out != pixels(x) for x in refs), "不能直接提交未经构图的外观参考")
    return fingerprint(a), (framing or {}).get("opening","")


def require(shot, data):
    if active(shot):
        insist(data.get("rebuilt") and data.get("anchor"),
               "续拍不能直接沿用回片。先执行 anchor，用原始参考生成独立首帧，visual 时以 --join 指定动作帧")


def options(action):
    p=action("anchor","shot frame output")
    p.add_argument("--layout",help="写清动作、朝向和物件状态。机位写在本镜 camera")
    p.add_argument("--window",type=int,nargs=4,metavar=("X","Y","W","H"),help="同轴取景，动作图左上起算的像素框")
    p.add_argument("--mark",action="append",nargs=5,metavar=("NAME","X","Y","W","H"),help="动作图上的参照物像素框，可多次提供")
    p.add_argument("--join",help="已有带来源的动作图，缺省从上游取帧")
    p.add_argument("--pose-guide",action="store_true",help="仅在需要精确对位时，追加动作图到生图输入")
