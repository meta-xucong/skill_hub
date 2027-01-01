"""Bind only explicitly chosen local series assets. All I/O here is offline."""
from pathlib import Path
import hashlib
from project import insist, load, local, save, sha, fingerprint
from local_media import probe, run, main_stream
from dialogue import stage_note
import tts_bailian as api
import voice_context


def _path(parent, name):
    insist(isinstance(name,str) and name and not name.startswith(("//","\\", "file:", "http:", "https:")),
           "系列素材只接受本地文件")
    p = (parent / name).resolve()
    insist(p.is_file() and not str(p).startswith(("//","\\")), "找不到本地系列素材")
    return p


def _voice(entry):
    if "voice" in entry:
        return entry["voice"]
    # Never copy an enrolled voice ID or its creation payload to a project.
    try:
        ref = entry["voice_from"]
        data = load(_path(Path("."),ref["file"]))
        model = entry["model"]
        target = data.get("target_model") or data["payload"]["input"]["target_model"]
        declared_model = data.get("payload",{}).get("input",{}).get("target_model",target)
        insist(data["state"] == "ready" and target == declared_model == model
               and data["sha256"] == ref["preview_sha256"] and ref["preview_sha256"]
               and isinstance(data["voice_id"],str) and data["voice_id"].startswith(model+"-"),
               "音色记录未通过")
        return data["voice_id"]
    except (KeyError,TypeError,AttributeError,OSError,ValueError):
        raise ValueError("定声音色回执缺失或与已确认的版本不符，请恢复原回执") from None


def _pin(entry,voice):
    if "reference" in entry:
        f = _path(Path("."),entry["reference"])
        insist(sha(f)==entry["reference_sha256"],"定声样本有变化，请核实原件")
    api.build("check",voice,"",model=entry["model"],seed=entry.get("seed"))
    return dict(model=entry["model"], binding=fingerprint([entry,voice]))


def _entry(parent, src):
    insist(isinstance(src,dict) and src.get("model") and src.get("provider")=="bailian"
           and (("voice" in src) != ("voice_from" in src)), "每个角色须明确绑定一个百炼音源")
    e = dict(model=src["model"])
    if "voice_from" in src:
        v=src["voice_from"]
        insist(isinstance(v,dict) and v.get("file") and v.get("preview_sha256") and v.get("field","voice_id")=="voice_id", "仅可从已核定回执读取 voice_id")
        e["voice_from"]=dict(file=str(_path(parent,v["file"])),preview_sha256=v["preview_sha256"])
    else:
        insist(isinstance(src["voice"],str) and not src["voice"].startswith("cosyvoice-"),
               "私人音源请用 voice_from 指向本机回执")
        e["voice"]=src["voice"]
    if "seed" in src:
        e["seed"]=src["seed"]
    if "reference" in src or "reference_sha256" in src:
        insist(src.get("reference") and src.get("reference_sha256"),"定声样本和摘要需要配套提供")
        e.update(reference=str(_path(parent,src["reference"])),reference_sha256=src["reference_sha256"])
    return e


def portrait(parent, item):
    """Select one supplied view without resampling, relighting or re-generating it."""
    insist(isinstance(item,dict) and item.get("file") and item.get("sha256"),"参考原图需要本地位置和 SHA-256")
    f=_path(parent,item["file"])
    insist(f.suffix.lower() in (".png",".jpg",".jpeg",".webp") and sha(f)==item["sha256"],
           "角色原始参考格式或校验值有变化")
    stream=main_stream(probe(f,"-count_frames","-show_streams")["streams"],"video")
    insist(stream and stream.get("nb_read_frames")=="1","请指定单帧角色原图")
    box=item.get("crop")
    if box is not None:
        insist(isinstance(box,list) and len(box)==4 and all(type(i) is int for i in box),"原图范围为 x,y,w,h 整数")
        x,y,w,h=box
        insist(0<=x<x+w<=stream["width"] and 0<=y<y+h<=stream["height"],"参考单视图范围越界")
        raw,_=run("ffmpeg","-v","error","-protocol_whitelist","file,pipe","-noautorotate","-i",f,
                  "-vf",f"crop={w}:{h}:{x}:{y}:exact=1","-frames:v","1","-c:v","png","-f","image2pipe","-")
        suffix=".png"
    else:
        raw,suffix=f.read_bytes(),f.suffix.lower()
    insist(raw and sha(f)==item["sha256"],"参考在读取时发生了变化")
    key=hashlib.sha256(raw).hexdigest()
    return dict(image="inputs/series/"+key+suffix,sha256=key,source_sha256=item["sha256"],
                view=stage_note(item.get("view","原图"),"视图"),crop=box),raw


def prepare(path, images=False):
    path=Path(path).expanduser().resolve(strict=True)
    if path.is_dir():
        insist(not images,"整套系列请指定用户确认的本地 JSON，旧工程只继承声音描述")
        return dict(voice_defaults=voice_context.inherit(path)),{},{}
    insist(path.suffix.lower()==".json","请指定本地系列 JSON")
    doc=load(path)
    insist(isinstance(doc,dict),"系列资料需要 JSON 对象")
    notes=voice_context.validate(doc.get("voice_notes",{}))
    private,files,meta={},{},{}
    if notes:
        meta["voice_defaults"]=notes
    sources=doc.get("tts_sources",{})
    insist(isinstance(sources,dict),"tts_sources 按角色名填写")
    for role,src in sources.items():
        insist(role in notes,"定声音源需要同名 voice_notes，请补全该角色的声线说明")
        private[role]=_entry(path.parent,src)
        meta.setdefault("tts_bindings",{})[role]=_pin(private[role],_voice(private[role]))
    if images:
        looks=voice_context.validate(doc.get("appearance_notes",{}))
        if looks:
            meta["appearance_notes"]=looks
        portraits=doc.get("portraits",{})
        insist(isinstance(portraits,dict),"portraits 按角色名列出原始参考")
        for role,views in portraits.items():
            insist(stage_note(role,"角色名")==role and isinstance(views,list) and views,"请指定有效的角色和视图")
            entries=meta.setdefault("portraits",{}).setdefault(role,[])
            for item in views:
                record,raw=portrait(path.parent,item)
                insist(record["image"] not in files,"角色参考有重复，请为每位角色选单独的原图视图")
                files[record["image"]]=raw
                entries.append(record)
    insist(meta,"系列未包含可用角色资料")
    return meta,private,files


def attach(root, prepared):
    meta,private,files=prepared
    for filename,data in files.items():
        dest=local(root,filename)
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("xb") as f:
            f.write(data)
    if private:
        save(local(root,"private/series.json"),private)
    save(root/"project.json",dict(load(root/"project.json"),**meta),True)
    return dict(voice_defaults=meta.get("voice_defaults",{}),models=models(meta),
                portrait_counts={k:len(v) for k,v in meta.get("portraits",{}).items()})


def models(meta):
    return {k:v["model"] for k,v in meta.get("tts_bindings",{}).items()}


def casting(root,cast,override=None):
    meta=load(root/"project.json") if (root/"project.json").is_file() else {}
    result={}
    for name,spec in cast.items():
        insist(isinstance(spec,dict) and type(spec.get("recast",False)) is bool, "按角色填写配音参数")
        using = override and name in override[0].get("tts_bindings",{})
        pin=(override[0] if using else meta).get("tts_bindings",{}).get(name)
        if pin and not spec.get("recast"):
            try:
                entry=override[1][name] if using else load(local(root,"private/series.json"))[name]
                voice=_voice(entry)
                insist(_pin(entry,voice)==pin,"绑定有变化")
            except (OSError,KeyError,TypeError,ValueError):
                raise ValueError(name+" 的定声绑定已变化或缺少本地原件，已停止，未自动换声") from None
            fixed=dict(model=entry["model"],voice=voice)
            insist(all(spec.get(k,v)==v for k,v in fixed.items()),name+" 已定声，另做试音请明确 recast 并指定新音源")
            result[name]={**{"seed":entry.get("seed")},**spec,**fixed,"private_source":"voice_from" in entry}
        else:
            insist(spec.get("voice") and (not spec.get("recast") or spec.get("model")),
                   name+" 缺少音源，先指定音色或引入已确认的系列")
            result[name]={"model":api.MODEL,**spec,"private_source":False}
    return result


def visual_plan(root, plan):
    path=Path(root)/"project.json"
    if not path.is_file():
        return plan
    data=load(path)
    if not (data.get("portraits") or data.get("appearance_notes")):
        return plan
    result=plan.copy()
    for k in ("appearance_notes","portraits"):
        if data.get(k):
            result[k]={**plan.get(k,{}),**data[k]}
    return result
