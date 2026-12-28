"""Build a reference-first still request before any continuation is priced.

The returned arguments are local, not an API call. The record describes the
input contract; it cannot attest that a provider followed an instruction.
"""
from functools import lru_cache
from pathlib import Path

from dialogue import stage_note
from local_media import run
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


def _recipe(plan, shot, pose, layout, guide, correction):
    intent = stage_note(text1(layout), "开场动作")
    refs = pose["refs"]
    insist(refs, "先指定原始外观依据或场景首图")
    notes = [f"生成一张 {plan['ratio']} 的连续场景首帧，保持原始参考中的形体、比例、色块和表面细节。"]
    for i, ref in enumerate(refs, 1):
        notes.append(f"图{i}是外观依据，{ref['label']}。")
    if guide:
        notes.append(f"最后的图{len(refs)+1}仅用于衔接动作、机位和空间位置。材质、纹理与颜色取自前面的原始参考。")
    notes += [plan.get("look"), plan.get("continuity"), shot.get("camera")]
    notes += [n+"，"+plan["cast"][n] for n in shot.get("people",[])]
    notes += [pose["note"], "按原图保留可辨识的细节尺度、柔硬边缘与明暗过渡。只改变开场姿势、表情和已说明的场景状态。", "这一刻的动作和道具位置。"+intent, correction,
              "保留下一动作所需的空间。单一画面，无参考板、标注或字幕。"]
    return "\n".join(stage_note(text1(v), "首帧说明") for v in notes if v)


def prepare(root, key, frame, output, *, layout=None, guide=False, join=None, correction=None):
    """Use the verified frame for blocking only. No inherited pixels by default."""
    import source, visual
    plan = load(root/"plan.json")
    shot = visual.find(plan, key)
    insist(active(shot), "只对依赖上游动作的图生视频镜头准备接戏首帧")
    insist(not any(o["shot"] == key and o["state"] in
                   ("pending", "unknown", "retrieved", "shortlisted", "accepted")
                   for o in plan.get("orders", [])), "本镜已有未决或保留回片，先处理原单")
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
    layout = layout or shot.get("still") or shot["start"]
    prompt = _recipe(plan, shot, pose, layout, guide, correction)
    record = dict(schema=1, shot=key, output=dest, source=_context(plan,shot,pose),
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
        return None  # archive reads and diagnostics only, see require()
    a = load(path)
    insist(isinstance(a,dict) and a.get("schema")==1 and a.get("shot")==shot["id"]
           and a.get("output")==target["file"] and a.get("pose")==data["origin"]["file"]
           and a.get("frame")==data["frame"] and a.get("source")==_context(plan,shot,data),
           "接戏任务与动作、场景或原始外观依据不匹配")
    refs = a.get("references")
    insist(isinstance(refs,list) and refs and len(refs)==len(data["refs"])
           and type(a.get("guide")) is bool, "缺少原始外观依据")
    insist(a.get("prompt")==_recipe(plan,shot,data,a.get("layout"),a["guide"],a.get("correction")),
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
    return fingerprint(a)


def require(shot, data):
    if active(shot):
        insist(data.get("rebuilt") and data.get("anchor"),
               "续拍不能直接沿用回片。先执行 anchor，用原始参考生成独立首帧，visual 时以 --join 指定动作帧")


def options(action):
    p=action("anchor","shot frame output")
    p.add_argument("--layout",help="从上游实帧提取的动作、景别和道具位置")
    p.add_argument("--join",help="已有带来源的动作图，缺省从上游取帧")
    p.add_argument("--pose-guide",action="store_true",help="仅在需要精确对位时，追加动作图到生图输入")
